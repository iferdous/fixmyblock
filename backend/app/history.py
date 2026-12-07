"""Read closure-time cohorts and nearby public reports from a completed import."""

import logging
import math
import re
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from threading import Lock
from time import monotonic, perf_counter
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row

from pipeline import INGEST_LOCK

from .routing import RELATED_SUBTYPES

LOGGER = logging.getLogger(__name__)
CITY_TIMEZONE = ZoneInfo("America/New_York")
MINIMUM_CLOSED = 10
DEFAULT_HISTORY_DAYS = 730
DEFAULT_RADIUS_M = 200
DEFAULT_NEARBY_DAYS = 90

COHORT_FROM = """
    FROM service_requests AS s
    JOIN routing AS r USING (service_name, service_type)
    WHERE r.in_scope AND s.requested_datetime BETWEEN %(start)s AND %(end)s
"""
# Restricting the median to observed administrative closures can favor shorter waits.
# Same-day closures are valid; negative elapsed times are data errors.
ELIGIBLE = """
    s.status = 'Closed'
    AND s.closed_datetime >= s.requested_datetime
    AND s.closed_datetime <= %(updated_through)s
"""
MEASURES = f"""
    count(*) AS total,
    count(*) FILTER (WHERE s.status = 'Open') AS open_count,
    count(*) FILTER (WHERE s.status = 'Closed') AS closed_count,
    count(*) FILTER (
        WHERE s.status = 'Closed' AND s.closed_datetime < s.requested_datetime
    ) AS excluded_negative,
    count(*) FILTER (WHERE {ELIGIBLE}) AS n,
    percentile_cont(0.5) WITHIN GROUP (
        ORDER BY extract(epoch FROM (s.closed_datetime - s.requested_datetime)) / 86400.0
    ) FILTER (WHERE {ELIGIBLE}) AS median_days
"""

NEARBY_SQL = """
    WITH point AS (
        SELECT ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography AS geom
    ), related AS (
        SELECT * FROM unnest(%(related_names)s::text[], %(related_types)s::text[])
        AS route(service_name, service_type)
    ), matches AS (
        SELECT
            s.service_request_id, s.service_name, s.service_type, s.status, s.zip_code,
            s.requested_datetime, s.closed_datetime,
            round(ST_Y(s.geom::geometry)::numeric, 3)::float8 AS approx_lat,
            round(ST_X(s.geom::geometry)::numeric, 3)::float8 AS approx_lon,
            ST_Distance(s.geom, point.geom) AS exact_distance_m,
            coalesce(r.category_id = %(category)s, false) AS is_same
        FROM service_requests AS s CROSS JOIN point
        LEFT JOIN routing AS r USING (service_name, service_type)
        LEFT JOIN related USING (service_name, service_type)
        WHERE s.geom IS NOT NULL AND ST_DWithin(s.geom, point.geom, %(radius)s)
          AND s.requested_datetime BETWEEN %(start)s AND %(end)s
          AND (r.in_scope AND r.category_id = %(category)s OR related.service_name IS NOT NULL)
    )
    SELECT *, count(*) OVER () AS total_count,
        count(*) FILTER (WHERE is_same) OVER () AS same_category_count
    FROM matches
    ORDER BY is_same DESC, exact_distance_m, service_request_id
    LIMIT 20
"""

COMPLETED_RUN = """
    SELECT id, plan, finished_at FROM ingest_runs WHERE finished_at IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM ingest_runs WHERE finished_at IS NULL)
    ORDER BY finished_at DESC, id DESC LIMIT 1
"""


class HistoryUnavailable(RuntimeError):
    """The database cannot serve a coherent result for this snapshot."""


@contextmanager
def completed_read(conn: psycopg.Connection, *, run_id: int | None = None):
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cursor:
        available = cursor.execute(
            "SELECT pg_try_advisory_xact_lock_shared(%s) AS locked", (INGEST_LOCK,)
        ).fetchone()["locked"]
        if not available:
            raise HistoryUnavailable("A 311 ingest is in progress.")
        current = cursor.execute(COMPLETED_RUN).fetchone()
        if current is None:
            raise HistoryUnavailable("Complete or resume the 311 ingest before querying history.")
        if run_id is not None and current["id"] != run_id:
            raise HistoryUnavailable("Load the current 311 snapshot before querying history.")
        yield cursor, current


@dataclass(frozen=True)
class HistorySnapshot:
    """Bound queries to the dates actually covered by a completed ingest run."""

    run_id: int
    ingested_at: datetime
    coverage_start: datetime
    as_of: datetime
    updated_through: datetime

    @classmethod
    def load(cls, conn: psycopg.Connection):
        with completed_read(conn) as (_, row):
            plan = row["plan"]
            start = datetime.combine(
                date.fromisoformat(plan["scope_start"]), time.min, CITY_TIMEZONE
            )
            end = datetime.combine(date.fromisoformat(plan["created_end"]), time.min, CITY_TIMEZONE)
            source = plan["source"]
            latest_created = datetime.fromisoformat(source["latest_created"])
            return cls(
                row["id"],
                row["finished_at"],
                start,
                min(latest_created, end - timedelta(microseconds=1)),
                datetime.fromisoformat(source["latest_updated"]),
            )

    def window(self, days: int, *, reference_at: datetime) -> dict:
        if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 3660:
            raise ValueError("The history window must be between 1 and 3660 whole days.")
        if reference_at.tzinfo is None or reference_at.utcoffset() is None:
            raise ValueError("A reference time must have a timezone.")
        desired_start = reference_at.astimezone(UTC) - timedelta(days=days)
        return {
            "window_days": days,
            "window_start": max(desired_start, self.coverage_start),
            "window_end": min(reference_at, self.as_of),
            "as_of": self.as_of,
            "source_updated_through": min(reference_at, self.updated_through)
            if reference_at < self.as_of
            else self.updated_through,
            "ingested_at": self.ingested_at,
            "coverage_complete": desired_start >= self.coverage_start
            and reference_at <= self.as_of,
        }


def visible_summary(row: dict) -> dict:
    enough = row["n"] >= MINIMUM_CLOSED
    return {
        **row,
        "median_days": round(row["median_days"], 2) if enough else None,
        "status": "ok" if enough else "not_enough_data",
    }


class History:
    """A small cache and read-only queries for one database and completed snapshot."""

    def __init__(self, snapshot: HistorySnapshot, *, cache_ttl: float = 3600):
        self.snapshot = snapshot
        self.cache_ttl = cache_ttl
        self._lock = Lock()
        self._medians: dict[tuple, tuple[float, dict]] = {}

    def _closure_window(self, days: int) -> dict:
        return self.snapshot.window(days, reference_at=self.snapshot.as_of)

    def _summary(self, conn: psycopg.Connection, category: str, zip_code: str | None, days: int):
        window = self._closure_window(days)
        key = (category, zip_code, days)
        with self._lock:
            cached = self._medians.get(key)
            if cached and cached[0] > monotonic():
                return cached[1].copy()

        # The only optional SQL fragment is fixed; category and ZIP are bound parameters.
        zip_filter = " AND s.zip_code = %(zip)s" if zip_code is not None else ""
        start = perf_counter()
        with completed_read(conn, run_id=self.snapshot.run_id) as (cursor, _):
            row = cursor.execute(
                "SELECT "
                + MEASURES
                + COHORT_FROM
                + " AND r.category_id = %(category)s"
                + zip_filter,
                {
                    "start": window["window_start"],
                    "end": window["window_end"],
                    "updated_through": self.snapshot.updated_through,
                    "category": category,
                    "zip": zip_code,
                },
            ).fetchone()
        LOGGER.debug("311 closure query completed in %.2f ms", (perf_counter() - start) * 1000)
        result = visible_summary(row) | window | {"category_id": category, "zip_code": zip_code}
        if self.cache_ttl > 0:
            with self._lock:
                if len(self._medians) >= 2048:
                    self._medians.clear()
                self._medians[key] = (monotonic() + self.cache_ttl, result)
        return result.copy()

    def citywide_median(self, conn, category: str, window_days: int = DEFAULT_HISTORY_DAYS):
        return self._summary(conn, category, None, window_days)

    def median_wait_time(
        self, conn, category: str, zip_code: str, window_days: int = DEFAULT_HISTORY_DAYS
    ):
        if not re.fullmatch(r"[0-9]{5}", zip_code):
            raise ValueError("ZIP must contain five digits.")
        result = self._summary(conn, category, zip_code, window_days)
        if result["status"] == "not_enough_data":
            result["citywide_fallback"] = self.citywide_median(conn, category, window_days)
        return result

    def median_table(self, conn, window_days: int = DEFAULT_HISTORY_DAYS) -> dict:
        window = self._closure_window(window_days)
        # A single grouped query includes ZIP coverage, citywide fallback and the overall cohort.
        with completed_read(conn, run_id=self.snapshot.run_id) as (cursor, _):
            rows = cursor.execute(
                """
                SELECT r.category_id, s.zip_code, GROUPING(s.zip_code) AS all_zips,
                """
                + MEASURES
                + COHORT_FROM
                + """
                GROUP BY GROUPING SETS ((r.category_id, s.zip_code), (r.category_id), ())
                ORDER BY r.category_id, all_zips, s.zip_code
                """,
                {
                    "start": window["window_start"],
                    "end": window["window_end"],
                    "updated_through": self.snapshot.updated_through,
                },
            ).fetchall()
        groups = []
        sparse = []
        citywide = {}
        overall = {}
        for row in rows:
            all_zips = row.pop("all_zips")
            summary = visible_summary(row)
            if row["category_id"] is None:
                overall = summary
            elif all_zips:
                citywide[row["category_id"]] = summary
            elif row["zip_code"] is not None:
                (groups if summary["status"] == "ok" else sparse).append(summary)
        return {
            **window,
            "groups": groups,
            "sparse_groups": sparse,
            "citywide": citywide,
            "overall": overall,
        }

    def nearby_reports(
        self,
        conn,
        lat: float | None,
        lon: float | None,
        category: str,
        radius_m: int = DEFAULT_RADIUS_M,
        days: int = DEFAULT_NEARBY_DAYS,
        *,
        reference_at: datetime | None = None,
    ) -> dict:
        if lat is None or lon is None:
            return {"available": False, "reason": "no_location"}
        if not (
            math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180
        ):
            raise ValueError("Coordinates must be finite and within WGS84 bounds.")
        if not 1 <= radius_m <= 5000:
            raise ValueError("Radius must be between 1 and 5000 metres.")
        reference_at = reference_at if reference_at is not None else datetime.now(UTC)
        window = self.snapshot.window(days, reference_at=reference_at)
        result = {**window, "radius_m": radius_m}
        if window["window_start"] > window["window_end"]:
            return result | {"available": False, "reason": "outside_data_coverage"}

        related = RELATED_SUBTYPES.get(category, ())
        with completed_read(conn, run_id=self.snapshot.run_id) as (cursor, _):
            rows = cursor.execute(
                NEARBY_SQL,
                {
                    "lat": lat,
                    "lon": lon,
                    "radius": radius_m,
                    "category": category,
                    "related_names": [name for name, _ in related],
                    "related_types": [subtype for _, subtype in related],
                    "start": window["window_start"],
                    "end": window["window_end"],
                },
            ).fetchall()

        total = rows[0]["total_count"] if rows else 0
        same_count = rows[0]["same_category_count"] if rows else 0
        same = []
        related = []
        for row in rows:
            exact_distance = row.pop("exact_distance_m")
            row["distance_m"] = round(exact_distance / 10) * 10
            row["days_ago"] = (reference_at - row["requested_datetime"]).days
            (same if row.pop("is_same") else related).append(row)
            del row["total_count"], row["same_category_count"]
        return result | {
            "available": True,
            "total_count": total,
            "same_category_count": same_count,
            "related_category_count": total - same_count,
            "same_category": same,
            "related_category": related,
        }
