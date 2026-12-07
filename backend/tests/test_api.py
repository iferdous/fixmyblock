"""Check the public API contract without a model download or database connection."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.classify import MODEL_VERSION, Classifier
from app.config import Settings
from app.database import Database
from app.main import create_app, get_database
from app.schemas import HistoryTableResponse, NearbyResponse, WaitTimeResponse

COVERAGE_DATE = datetime(2026, 11, 3, tzinfo=UTC)
WINDOW = {
    "window_days": 730,
    "as_of": COVERAGE_DATE,
    "ingested_at": COVERAGE_DATE,
    "window_start": datetime(2024, 11, 3, tzinfo=UTC),
    "window_end": COVERAGE_DATE,
    "coverage_complete": True,
}


class StubDatabase(Database):
    def ready(self):
        return True

    def nearby(self, lat, lon, category):
        if lat is None or lon is None:
            return super().nearby(lat, lon, category)
        return NearbyResponse(
            available=True,
            same_category=[
                {
                    "service_request_id": "fixture",
                    "service_name": "Street Defect",
                    "service_type": "Pothole Repair",
                    "status": "Closed",
                    "requested_datetime": COVERAGE_DATE,
                    "closed_datetime": COVERAGE_DATE,
                    "zip_code": "19143",
                    "approx_lat": 39.9,
                    "approx_lon": -75.2,
                    "distance_m": 10,
                    "days_ago": 4,
                }
            ],
            total_count=22,
            same_category_count=20,
            related_category_count=2,
            radius_m=200,
            days=90,
            as_of=COVERAGE_DATE,
            coverage_complete=False,
        )

    def wait_time(self, category, zip_code, service_name):
        sparse = zip_code == "00000"
        return WaitTimeResponse(
            category=category,
            service_name=service_name,
            zip_code=zip_code,
            median_days=None if sparse else 24.14,
            n=1 if sparse else 328,
            status="not_enough_data" if sparse else "ok",
            citywide_median_days=12.04,
            citywide_n=8988,
            **WINDOW,
        )

    def history_table(self, routes, limit, offset):
        return HistoryTableResponse(
            rows=[],
            total_count=301,
            limit=limit,
            offset=offset,
            **WINDOW,
        )


@pytest.fixture
def client(monkeypatch):
    loaded = []

    def load(settings):
        loaded.append(settings)
        return Classifier(lambda image: [], "test note", 30)

    monkeypatch.setattr("app.main.load_classifier", load)
    application = create_app(Settings(database_url=None))
    application.dependency_overrides[get_database] = lambda: StubDatabase(None)
    with TestClient(application) as api:
        yield api
    assert len(loaded) == 1


def test_health_and_openapi(client):
    assert client.get("/health").json() == {
        "status": "ok",
        "model": "ViT-B-32",
        "model_version": MODEL_VERSION,
        "db": "ok",
        "model_ready": True,
    }
    assert client.get("/health").status_code == 200
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "SwaggerUIBundle" in docs.text and "/openapi.json" in docs.text
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "FixMyBlock Philly"
    assert set(schema["paths"]) == {
        "/health",
        "/classify",
        "/classify/text",
        "/nearby",
        "/history",
        "/history/table",
        "/pilot/feedback",
    }
    request = schema["paths"]["/classify"]["post"]["requestBody"]
    assert request["content"]["multipart/form-data"]["schema"]["properties"]["photo"]["format"] == (
        "binary"
    )
    components = schema["components"]["schemas"]
    assert "eval_n" in components["ClassifyResponse"]["required"]
    assert {"n", "citywide_n"} <= set(components["WaitTimeResponse"]["required"])


def test_unavailable_dependencies_are_visible_and_location_is_optional(monkeypatch):
    monkeypatch.setattr("app.main.load_classifier", lambda settings: None)
    with TestClient(create_app(Settings(database_url=None))) as api:
        status = api.get("/health").json()
        assert status["status"] == "degraded"
        assert status["db"] == "unavailable" and status["model_ready"] is False
        assert api.post("/classify").json()["code"] == "MODEL_UNAVAILABLE"
        result = api.get("/nearby", params={"category": "pothole", "lat": 39.9})
        assert result.status_code == 200 and result.json()["reason"] == "no_location"
        error = api.get("/history", params={"category": "pothole", "zip_code": "19143"})
        assert error.status_code == 503 and error.json()["code"] == "DATABASE_UNAVAILABLE"


def test_nearby_preserves_full_counts_and_never_caches_location(client):
    result = client.get("/nearby", params={"category": "pothole", "lat": 39.9, "lon": -75.2})
    assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
    data = result.json()
    assert data["available"] and data["coverage_complete"] is False
    assert data["total_count"] == data["same_category_count"] + data["related_category_count"] == 22
    assert len(data["same_category"]) == 1 and data["same_category"][0]["address"] is None
    assert (data["radius_m"], data["days"]) == (200, 90)


def test_history_preserves_sample_sizes_when_median_is_suppressed(client):
    populated = client.get("/history", params={"category": "pothole", "zip_code": "19143"})
    assert populated.status_code == 200
    assert populated.headers["Cache-Control"] == "public, max-age=3600"
    assert (populated.json()["median_days"], populated.json()["n"]) == (24.14, 328)
    sparse = client.get("/history", params={"category": "pothole", "zip_code": "00000"}).json()
    assert (sparse["median_days"], sparse["n"], sparse["status"]) == (None, 1, "not_enough_data")
    assert (sparse["citywide_median_days"], sparse["citywide_n"]) == (12.04, 8988)


@pytest.mark.parametrize(
    ("path", "params", "code"),
    [
        ("/history", {"category": "pothole"}, "INVALID_ZIP_CODE"),
        ("/history", {"category": "pothole", "zip_code": "x"}, "INVALID_ZIP_CODE"),
        ("/history", {"category": "junk", "zip_code": "19143"}, "INVALID_CATEGORY"),
        ("/nearby", {"category": "pothole", "lat": 90.1, "lon": -75}, "INVALID_LOCATION"),
        ("/nearby", {"category": "pothole", "lat": "nan", "lon": -75}, "INVALID_LOCATION"),
        ("/history/table", {"limit": 501}, "INVALID_REQUEST"),
    ],
)
def test_validation_uses_safe_and_consistent_errors(client, path, params, code):
    response = client.get(path, params=params)
    assert response.status_code == 422
    assert set(response.json()) == {"detail", "code"} and response.json()["code"] == code
    if code == "INVALID_CATEGORY":
        assert "pothole" in response.json()["detail"] and "vacant_lot" in response.json()["detail"]
        assert "junk" not in response.json()["detail"]


def test_history_table_pagination_and_shared_rate_limit(client):
    table = client.get("/history/table", params={"limit": 2, "offset": 300}).json()
    assert (table["total_count"], table["limit"], table["offset"]) == (301, 2, 300)
    for _ in range(119):
        assert client.get("/nearby", params={"category": "pothole"}).status_code == 200
    rejected = client.get("/history", params={"category": "pothole", "zip_code": "19143"})
    assert rejected.status_code == 429 and "Retry-After" in rejected.headers


def test_cors_only_allows_the_configured_frontend(client):
    headers = {"Access-Control-Request-Method": "POST", "Origin": "http://localhost:5173"}
    allowed = client.options("/classify", headers=headers)
    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    denied = client.options("/classify", headers=headers | {"Origin": "https://foreign.example"})
    assert denied.status_code == 400
    assert denied.json()["code"] == "CORS_NOT_ALLOWED"
    assert "Access-Control-Allow-Origin" not in denied.headers
