"""Typed API contracts for resident suggestions and public historical context."""

import math
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

Count = Annotated[int, Field(ge=0)]
Days = Annotated[float, Field(ge=0)]
ZipCode = Annotated[str, Field(pattern=r"^[0-9]{5}$")]


class ErrorResponse(BaseModel):
    detail: str
    code: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    model: str
    model_version: str
    db: Literal["ok", "unavailable"]
    model_ready: bool


class Prediction(BaseModel):
    category: str
    service_name: str
    portal_category: str = ""
    agency: str
    match_score: float = Field(
        ge=0, le=1, description="Relative match score across supported labels."
    )
    rank: int = Field(ge=1, le=3)


class TextClassifyRequest(BaseModel):
    description: str = Field(min_length=3, max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("description")
    @classmethod
    def require_meaningful_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Describe the issue in at least 3 characters.")
        return cleaned

    @field_validator("lat", "lon")
    @classmethod
    def require_finite_coordinate(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("Coordinates must be finite numbers.")
        return value


class ClassifyResponse(BaseModel):
    predictions: list[Prediction] = Field(min_length=3, max_length=3)
    top_category: str
    service_name: str
    portal_category: str = ""
    agency: str
    what_happens_next: str
    report_url: str
    model_version: str
    eval_note: str
    eval_n: Count | None
    photo_id: str | None
    match_mode: Literal["photo", "text"] = "photo"
    requires_confirmation: Literal[True] = True


class NearbyReport(BaseModel):
    service_request_id: str
    service_name: str
    service_type: str
    status: str
    requested_datetime: datetime
    closed_datetime: datetime | None
    address: str | None = None
    zip_code: str | None
    approx_lat: float
    approx_lon: float
    distance_m: Days
    days_ago: Count


class NearbyResponse(BaseModel):
    available: bool
    reason: Literal["no_location", "outside_data_coverage"] | None = None
    same_category: list[NearbyReport] = Field(default_factory=list)
    related_category: list[NearbyReport] = Field(default_factory=list)
    total_count: Count = 0
    same_category_count: Count = 0
    related_category_count: Count = 0
    radius_m: int
    days: int
    as_of: datetime | None = None
    ingested_at: datetime | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    coverage_complete: bool | None = None


class HistoryWindow(BaseModel):
    window_days: int
    as_of: datetime = Field(description="Coverage date of the public 311 feed.")
    ingested_at: datetime = Field(description="When the covering snapshot finished ingesting.")
    window_start: datetime
    window_end: datetime
    coverage_complete: bool


class WaitTimeResponse(HistoryWindow):
    category: str
    service_name: str
    zip_code: ZipCode | None
    median_days: Days | None
    n: Count
    status: Literal["ok", "not_enough_data"]
    citywide_median_days: Days | None
    citywide_n: Count


class HistoryTableRow(BaseModel):
    category: str
    service_name: str
    zip_code: ZipCode
    median_days: Days
    n: Count


class HistoryTableResponse(HistoryWindow):
    rows: list[HistoryTableRow]
    total_count: Count
    limit: int
    offset: Count


class PilotFeedbackRequest(BaseModel):
    participant_id: str | None = Field(default=None, pattern=r"^P(0[1-9]|1[0-9]|20)$")
    source_mode: Literal["demo", "upload", "text"]
    top_category: str
    selected_category: str
    verdict: Literal["yes", "no", "not_sure"]
    clicked_311: bool = False
    note: str | None = Field(default=None, max_length=240)

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None


class PilotFeedbackResponse(BaseModel):
    recorded: Literal[True] = True
    feedback_id: str
    persisted: bool
    top3_saved: bool
