"""Turn the verified CARTO projection into private PostGIS rows."""

import hashlib
import json
import math
import re
from dataclasses import astuple, dataclass
from datetime import UTC, datetime

# Buffered bounds around the official City Limits extent in the CARTO source receipt.
LATITUDE_RANGE = (39.80, 40.20)
LONGITUDE_RANGE = (-75.35, -74.90)
ID_PATTERN = re.compile(r"[0-9]+")
ZIP_PATTERN = re.compile(r"[0-9]{5}")


@dataclass(frozen=True)
class Ticket:
    service_request_id: str
    service_name: str
    service_type: str | None
    service_code: str | None
    agency_responsible: str | None
    status: str
    requested_datetime: datetime
    updated_datetime: datetime | None
    closed_datetime: datetime | None
    zip_code: str | None
    lat: float | None
    lon: float | None

    def db_values(self) -> tuple:
        fields = astuple(self)
        digest = hashlib.sha256(json.dumps(fields, default=str).encode()).hexdigest()
        return (*fields, digest)


def source_text(row: dict, field: str) -> str:
    value = row.get(field)
    return "" if value is None else str(value).strip()


def information_request(row: dict) -> bool:
    # CARTO's code/name agree. Directory Assistance and a few subtype-only records
    # also carry an explicit information-request label in the source audit.
    return (
        source_text(row, "service_code") == "SR-IR01"
        or source_text(row, "service_name") in {"Information Request", "Directory Assistance"}
        or source_text(row, "service_type") in {"Information Request", "Directory Assistance - IR"}
    )


def timestamp(value: str, field: str) -> datetime | None:
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value)
        if result.tzinfo is not None:
            return result.astimezone(UTC)
    except ValueError:
        pass
    raise ValueError(f"invalid_{field}")


def coordinate(value: str, bounds: tuple[float, float], field: str) -> float | None:
    if not value:
        return None
    try:
        number = float(value)
        if math.isfinite(number) and bounds[0] <= number <= bounds[1]:
            return number
    except ValueError:
        pass
    raise ValueError(f"invalid_{field}")


def ticket_from_row(row: dict) -> Ticket:
    request_id = source_text(row, "service_request_id")
    if not ID_PATTERN.fullmatch(request_id):
        raise ValueError("invalid_service_request_id")
    service_name = source_text(row, "service_name")
    status = source_text(row, "status")
    if not service_name or not status:
        raise ValueError("missing_service_name_or_status")
    requested = timestamp(source_text(row, "requested_datetime"), "requested_datetime")
    if requested is None:
        raise ValueError("missing_requested_datetime")
    zip_code = source_text(row, "zipcode")
    lat = coordinate(source_text(row, "lat"), LATITUDE_RANGE, "lat")
    lon = coordinate(source_text(row, "lon"), LONGITUDE_RANGE, "lon")
    if lat is None or lon is None:
        lat = lon = None

    return Ticket(
        request_id,
        service_name,
        source_text(row, "service_type") or None,
        source_text(row, "service_code") or None,
        source_text(row, "agency_responsible") or None,
        status,
        requested,
        timestamp(source_text(row, "updated_datetime"), "updated_datetime"),
        timestamp(source_text(row, "closed_datetime"), "closed_datetime"),
        zip_code if ZIP_PATTERN.fullmatch(zip_code) else None,
        lat,
        lon,
    )
