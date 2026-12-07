"""Public errors with stable codes and messages that omit request contents."""

import logging
from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .schemas import ErrorResponse

LOGGER = logging.getLogger(__name__)


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, detail: str, headers=None):
        super().__init__(status, detail=detail, headers=headers)
        self.code = code


def error_response(status: int, code: str, detail: str, headers=None):
    headers = {"Cache-Control": "no-store"} | (headers or {})
    return JSONResponse(ErrorResponse(detail=detail, code=code).model_dump(), status, headers)


def handle_http_error(request: Request, exc: StarletteHTTPException):
    if isinstance(exc, ApiError):
        return error_response(exc.status_code, exc.code, exc.detail, exc.headers)
    if exc.status_code == 413:
        return error_response(
            413, "PAYLOAD_TOO_LARGE", "The upload exceeds the request size limit."
        )
    status = HTTPStatus._value2member_map_.get(exc.status_code)
    detail = status.phrase if status else "Request failed."
    code = status.name if status else "HTTP_ERROR"
    return error_response(exc.status_code, code, detail, exc.headers)


def handle_validation_error(request: Request, exc: RequestValidationError):
    location_fields = {("query", "lat"), ("query", "lon"), ("body", "lat"), ("body", "lon")}
    for issue in exc.errors():
        field = tuple(issue["loc"])
        if field == ("query", "zip_code"):
            detail = (
                "zip_code is required for a wait-time median."
                if issue["type"] == "missing"
                else "zip_code must contain five digits."
            )
            return error_response(422, "INVALID_ZIP_CODE", detail)
        if field in location_fields:
            return error_response(422, "INVALID_LOCATION", "Latitude or longitude is out of range.")
        if field == ("body", "description"):
            return error_response(
                422, "INVALID_DESCRIPTION", "Describe the issue in 3 to 500 characters."
            )
    return error_response(422, "INVALID_REQUEST", "Check the endpoint's required fields and types.")


def handle_internal_error(request: Request, exc: Exception):
    LOGGER.error("Unexpected API failure (%s)", type(exc).__name__)
    return error_response(500, "INTERNAL_ERROR", "The request could not be completed.")


def install_error_handlers(app: FastAPI):
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_internal_error)
