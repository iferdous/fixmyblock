"""Bounded reads from Philadelphia's public CARTO SQL API."""

import csv
import io
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from datetime import time as midnight_time
from zoneinfo import ZoneInfo

import httpx

BASE_URL = "https://phl.carto.com/api/v2/sql"
CITY_TIMEZONE = ZoneInfo("America/New_York")
SOURCE_FIELDS = (
    "service_request_id",
    "service_name",
    "service_type",
    "service_code",
    "agency_responsible",
    "status",
    "requested_datetime",
    "updated_datetime",
    "closed_datetime",
    "zipcode",
    "lat",
    "lon",
)
WINDOW_COUNT = "window_count"


class SourceError(RuntimeError):
    """The source failed to return a complete, usable response."""


@dataclass(frozen=True)
class Window:
    kind: str
    day: date

    def where(self, scope_start: date, scope_end: date) -> str:
        source_field = "updated_datetime" if self.kind == "updated" else "requested_datetime"
        clause = time_range(source_field, self.day, self.day + timedelta(days=1))
        if self.kind == "updated":
            clause += " AND " + time_range("requested_datetime", scope_start, scope_end)
        return clause


def time_range(column: str, start: date, end: date) -> str:
    # Local midnight yields 23- and 25-hour windows on daylight-saving transitions.
    lower = datetime.combine(start, midnight_time.min, CITY_TIMEZONE).isoformat()
    upper = datetime.combine(end, midnight_time.min, CITY_TIMEZONE).isoformat()
    return f"{column} >= TIMESTAMPTZ '{lower}' AND {column} < TIMESTAMPTZ '{upper}'"


class CartoSource:
    def __init__(self, client: httpx.Client, url: str = BASE_URL):
        self.client = client
        self.url = url
        self.earliest_request = 0.0
        self.activity = {"http_retries": 0, "rate_limits": 0, "csv_fallbacks": 0}

    def get(self, query: str, response_format: str) -> httpx.Response:
        for delay in (1, 2, 4, 8, None):
            time.sleep(max(0.0, self.earliest_request - time.monotonic()))
            self.earliest_request = time.monotonic() + 1
            try:
                response = self.client.get(self.url, params={"q": query, "format": response_format})
            except httpx.TransportError as error:
                if delay is None:
                    raise SourceError("CARTO did not respond after retries.") from error
            else:
                status = response.status_code
                if status == 429:
                    self.activity["rate_limits"] += 1
                    retry_after = response.headers.get("Retry-After", "")
                    if delay is not None and retry_after.isdecimal():
                        delay = max(delay, int(retry_after))
                if response.is_success:
                    return response
                if delay is None or (status != 429 and not 500 <= status < 600):
                    raise SourceError(f"CARTO returned HTTP {status}.")
            self.activity["http_retries"] += 1
            time.sleep(delay)
        raise AssertionError("HTTP retry loop exhausted without a result.")

    def query(self, query: str) -> list[dict]:
        try:
            payload = self.get(query, "json").json()
            rows = payload["rows"]
            if not isinstance(rows, list) or payload["total_rows"] != len(rows):
                raise ValueError("Incomplete JSON response")
        except (KeyError, TypeError, ValueError) as error:
            raise SourceError("CARTO returned malformed JSON.") from error
        return rows

    def snapshot(self) -> dict:
        rows = self.query(
            "SELECT count(*) AS source_row_count, max(requested_datetime) AS latest_created, "
            "max(updated_datetime) AS latest_updated FROM public_cases_fc"
        )
        try:
            (row,) = rows
            if type(row["source_row_count"]) is not int or row["source_row_count"] <= 0:
                raise ValueError("Missing positive source row count")
            for field in ("latest_created", "latest_updated"):
                if datetime.fromisoformat(row[field]).utcoffset() is None:
                    raise ValueError("Missing watermark timezone")
        except (KeyError, TypeError, ValueError) as error:
            raise SourceError("CARTO returned unusable source counts or timestamps.") from error
        return row

    def fetch_window(self, window: Window, scope_start: date, scope_end: date) -> list[dict]:
        query = (
            f"SELECT {', '.join(SOURCE_FIELDS)}, count(*) OVER () AS {WINDOW_COUNT} "
            f"FROM public_cases_fc WHERE {window.where(scope_start, scope_end)} "
            "ORDER BY service_request_id"
        )
        response = self.get(query, "csv")
        try:
            reader = csv.DictReader(io.StringIO(response.text, newline=""), strict=True)
            if list(reader.fieldnames or ()) != [*SOURCE_FIELDS, WINDOW_COUNT]:
                raise ValueError("Unexpected CSV header")
            rows = checked_rows(list(reader))
            if rows:
                return rows
            # A header-only response cannot distinguish a zero-row day from truncation.
            raise ValueError("Unconfirmed empty CSV window")
        except (csv.Error, ValueError):
            self.activity["csv_fallbacks"] += 1
        try:
            return checked_rows(self.query(query))
        except ValueError as error:
            raise SourceError("CARTO returned incomplete or malformed daily records.") from error


def checked_rows(rows: list[dict]) -> list[dict]:
    expected_keys = {*SOURCE_FIELDS, WINDOW_COUNT}
    for row in rows:
        try:
            if (
                set(row) != expected_keys
                or isinstance(row[WINDOW_COUNT], bool)
                or str(row[WINDOW_COUNT]) != str(len(rows))
            ):
                raise ValueError("Window row count or columns differ from the source query")
        except TypeError as error:
            raise ValueError("Invalid row structure") from error
    return rows
