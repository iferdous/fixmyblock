"""FastAPI entry point for photo routing and measured Philly311 history."""

from asyncio import Semaphore
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import Headers

from .classify import (
    MODEL_VERSION,
    Classifier,
    build_suggestions,
    build_text_suggestions,
    load_classifier,
)
from .config import Settings
from .database import CACHE_SECONDS, Database
from .errors import ApiError, error_response, install_error_handlers
from .limits import SlidingWindow
from .pilot import PilotLog
from .routing import resident_routes
from .schemas import (
    ClassifyResponse,
    ErrorResponse,
    HealthResponse,
    HistoryTableResponse,
    NearbyResponse,
    PilotFeedbackRequest,
    PilotFeedbackResponse,
    TextClassifyRequest,
    WaitTimeResponse,
    ZipCode,
)
from .uploads import clean_image, read_upload

CATEGORY = Query(description="FixMyBlock category ID.", examples=["pothole"])
HISTORY_CACHE = f"public, max-age={CACHE_SECONDS}"
UPLOAD_REQUEST = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["photo"],
                    "properties": {
                        "photo": {
                            "type": "string",
                            "format": "binary",
                            "description": "A still JPEG or PNG, at most 10 MiB and 4000×4000.",
                        },
                        "lat": {"type": "number", "minimum": -90, "maximum": 90, "example": 39.945},
                        "lon": {
                            "type": "number",
                            "minimum": -180,
                            "maximum": 180,
                            "example": -75.229,
                        },
                    },
                }
            }
        },
    }
}


def get_classifier(request: Request) -> Classifier | None:
    return request.app.state.classifier


def get_database(request: Request) -> Database:
    return request.app.state.database


def get_routes(request: Request):
    return request.app.state.routes


def category_route(request: Request, category: str):
    routes = get_routes(request)
    if category not in routes:
        valid = ", ".join(sorted(routes))
        raise ApiError(422, "INVALID_CATEGORY", f"Use one of these category IDs: {valid}.")
    return routes[category]


class ApiCORSMiddleware(CORSMiddleware):
    def preflight_response(self, request_headers: Headers) -> Response:
        response = super().preflight_response(request_headers)
        if response.status_code == 200:
            return response
        headers = {
            name: value
            for name, value in response.headers.items()
            if name not in {"content-length", "content-type"}
        }
        return error_response(
            400, "CORS_NOT_ALLOWED", "This browser request is not allowed.", headers
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()
    classify_limit = SlidingWindow(30)
    history_limit = SlidingWindow(120)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.routes = resident_routes()
        app.state.database = Database(settings.database_url)
        app.state.pilot_log = PilotLog(settings.pilot_log_path)
        app.state.inference_slots = Semaphore(2)
        app.state.classifier = await run_in_threadpool(load_classifier, settings)
        yield

    app = FastAPI(
        title="FixMyBlock Philly",
        description=(
            "Rank Philly311 report categories from a photo, check historical closure times by "
            "ZIP, and look up nearby public reports. Residents confirm the category and file "
            "through Philly311."
        ),
        version="0.7.0",
        lifespan=lifespan,
        responses={
            422: {"model": ErrorResponse, "description": "Invalid request fields."},
            429: {"model": ErrorResponse, "description": "Rate limit exceeded."},
            500: {"model": ErrorResponse, "description": "Internal error."},
            503: {"model": ErrorResponse, "description": "A required service is unavailable."},
        },
    )
    install_error_handlers(app)
    app.add_middleware(
        ApiCORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get(
        "/health",
        summary="Check classifier and database readiness",
        responses={
            200: {
                "content": {
                    "application/json": {
                        "example": {
                            "status": "ok",
                            "model": settings.clip_model,
                            "model_version": MODEL_VERSION,
                            "db": "ok",
                            "model_ready": True,
                        }
                    }
                }
            }
        },
    )
    def health(
        response: Response,
        database: Annotated[Database, Depends(get_database)],
        classifier: Annotated[Classifier | None, Depends(get_classifier)],
    ) -> HealthResponse:
        """Report startup status and a live PostGIS connection check."""
        response.headers["Cache-Control"] = "no-store"
        database_ready = database.ready()
        return HealthResponse(
            status="ok" if classifier is not None and database_ready else "degraded",
            model=settings.clip_model,
            model_version=MODEL_VERSION,
            model_ready=classifier is not None,
            db="ok" if database_ready else "unavailable",
        )

    @app.post(
        "/classify",
        summary="Rank the supported Philly311 categories from a photo",
        openapi_extra=UPLOAD_REQUEST,
        responses={
            400: {"model": ErrorResponse, "description": "Malformed multipart upload."},
            413: {"model": ErrorResponse, "description": "Photo or request exceeds a size limit."},
            415: {"model": ErrorResponse, "description": "Unsupported file or request type."},
        },
    )
    async def classify(
        request: Request,
        response: Response,
        classifier: Annotated[Classifier | None, Depends(get_classifier)],
    ) -> ClassifyResponse:
        """Return three ranked suggestions with their routes and the locked-test sample size."""
        classify_limit.check(request)
        if classifier is None:
            raise ApiError(503, "MODEL_UNAVAILABLE", "The photo model is unavailable.")
        start = perf_counter()
        async with request.app.state.inference_slots:
            async with read_upload(request, settings.upload_limit) as photo:
                # Decode and run CPU inference in workers to keep the event loop responsive.
                clean = await run_in_threadpool(clean_image, photo.file, photo.content_type)
            with clean:
                result = await run_in_threadpool(
                    build_suggestions,
                    classifier,
                    clean,
                    get_routes(request),
                    start,
                    settings.official_311_form_url,
                )
        response.headers["Cache-Control"] = "no-store"
        return result

    @app.post(
        "/classify/text",
        summary="Match a written issue description to the supported Philly311 categories",
    )
    async def classify_text_route(
        request: Request,
        response: Response,
        body: TextClassifyRequest,
        classifier: Annotated[Classifier | None, Depends(get_classifier)],
    ) -> ClassifyResponse:
        """Return three text-matched suggestions without logging the resident's description."""
        classify_limit.check(request)
        if classifier is None or classifier.rank_text is None:
            raise ApiError(503, "MODEL_UNAVAILABLE", "The text matcher is unavailable.")
        start = perf_counter()
        async with request.app.state.inference_slots:
            result = await run_in_threadpool(
                build_text_suggestions,
                classifier,
                body.description,
                get_routes(request),
                start,
                settings.official_311_form_url,
            )
        response.headers["Cache-Control"] = "no-store"
        return result

    @app.get("/nearby", summary="Find recent, nearby public reports")
    def nearby(
        request: Request,
        response: Response,
        database: Annotated[Database, Depends(get_database)],
        category: Annotated[str, CATEGORY],
        lat: Annotated[float | None, Query(ge=-90, le=90, examples=[39.945])] = None,
        lon: Annotated[float | None, Query(ge=-180, le=180, examples=[-75.229])] = None,
    ) -> NearbyResponse:
        """Search 200 m and 90 days, with counts for exact and related public records."""
        history_limit.check(request)
        category_route(request, category)
        response.headers["Cache-Control"] = "no-store"
        return database.nearby(lat, lon, category)

    @app.get("/history", summary="Read historical time to close by ZIP")
    def history(
        request: Request,
        response: Response,
        database: Annotated[Database, Depends(get_database)],
        category: Annotated[str, CATEGORY],
        zip_code: Annotated[ZipCode, Query(examples=["19143"])],
    ) -> WaitTimeResponse:
        """Return a 730-day ZIP median where supported, with ZIP and citywide sample sizes."""
        history_limit.check(request)
        route = category_route(request, category)
        result = database.wait_time(category, zip_code, route.service_name)
        response.headers["Cache-Control"] = HISTORY_CACHE
        return result

    @app.get("/history/table", summary="Page through the eligible ZIP medians")
    def history_table(
        request: Request,
        response: Response,
        database: Annotated[Database, Depends(get_database)],
        limit: Annotated[int, Query(ge=1, le=500, examples=[100])] = 100,
        offset: Annotated[int, Query(ge=0, examples=[0])] = 0,
    ) -> HistoryTableResponse:
        """Return rows with at least ten eligible closures and the full matching row count."""
        history_limit.check(request)
        result = database.history_table(get_routes(request), limit, offset)
        response.headers["Cache-Control"] = HISTORY_CACHE
        return result

    @app.post(
        "/pilot/feedback",
        summary="Record anonymous Stage 11 pilot routing feedback",
    )
    def pilot_feedback(
        request: Request,
        response: Response,
        body: PilotFeedbackRequest,
    ) -> PilotFeedbackResponse:
        """Record anonymous category-agreement verdicts without storing location or photos."""
        history_limit.check(request)
        category_route(request, body.top_category)
        category_route(request, body.selected_category)
        response.headers["Cache-Control"] = "no-store"
        return request.app.state.pilot_log.record(body)

    return app


app = create_app()
