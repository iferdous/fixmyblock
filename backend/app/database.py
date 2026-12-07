"""Expose snapshot-aware Stage 2 history queries to the API."""

import logging
from contextlib import contextmanager
from threading import Lock
from time import monotonic

import psycopg
from pydantic import SecretStr

from .errors import ApiError
from .history import (
    DEFAULT_NEARBY_DAYS,
    DEFAULT_RADIUS_M,
    History,
    HistorySnapshot,
    HistoryUnavailable,
)
from .routing import ResidentRoute
from .schemas import HistoryTableResponse, NearbyResponse, WaitTimeResponse

LOGGER = logging.getLogger(__name__)
CACHE_SECONDS = 3600


class Database:
    def __init__(self, dsn: SecretStr | None):
        self.dsn = dsn
        self._history: History | None = None
        self._history_lock = Lock()
        self._table: dict | None = None
        self._table_expires_at = 0.0
        self._table_run_id: int | None = None
        self._table_lock = Lock()

    @contextmanager
    def connection(self):
        if self.dsn is None:
            raise ApiError(503, "DATABASE_UNAVAILABLE", "The 311 database is unavailable.")
        try:
            with psycopg.connect(
                self.dsn.get_secret_value(),
                autocommit=True,
                connect_timeout=2,
                options="-c statement_timeout=3000",
            ) as conn:
                yield conn
        except HistoryUnavailable:
            raise ApiError(
                503, "HISTORY_UNAVAILABLE", "The 311 history is being refreshed."
            ) from None
        except psycopg.Error as exc:
            LOGGER.warning("311 database request failed (%s)", type(exc).__name__)
            raise ApiError(
                503, "DATABASE_UNAVAILABLE", "The 311 database is unavailable."
            ) from None

    def ready(self) -> bool:
        try:
            with self.connection() as conn:
                return conn.execute("SELECT 1").fetchone() == (1,)
        except ApiError:
            return False

    def reader(self, conn) -> History:
        # Check the current completed snapshot before any cached read.
        snapshot = HistorySnapshot.load(conn)
        with self._history_lock:
            if self._history is None or self._history.snapshot != snapshot:
                self._history = History(snapshot, cache_ttl=CACHE_SECONDS)
            return self._history

    def nearby(self, lat: float | None, lon: float | None, category: str) -> NearbyResponse:
        if lat is None or lon is None:
            return NearbyResponse(
                available=False,
                reason="no_location",
                radius_m=DEFAULT_RADIUS_M,
                days=DEFAULT_NEARBY_DAYS,
            )
        with self.connection() as conn:
            result = self.reader(conn).nearby_reports(conn, lat, lon, category)
        return NearbyResponse(days=DEFAULT_NEARBY_DAYS, **result)

    def wait_time(self, category: str, zip_code: str, service_name: str) -> WaitTimeResponse:
        with self.connection() as conn:
            history = self.reader(conn)
            result = history.median_wait_time(conn, category, zip_code)
            city = result.get("citywide_fallback")
            if city is None:
                city = history.citywide_median(conn, category)
        return WaitTimeResponse(
            category=category,
            service_name=service_name,
            citywide_median_days=city["median_days"],
            citywide_n=city["n"],
            **result,
        )

    def history_table(
        self, routes: dict[str, ResidentRoute], limit: int, offset: int
    ) -> HistoryTableResponse:
        with self.connection() as conn:
            history = self.reader(conn)
            with self._table_lock:
                if (
                    self._table is None
                    or history.snapshot.run_id != self._table_run_id
                    or self._table_expires_at <= monotonic()
                ):
                    self._table = history.median_table(conn)
                    self._table_run_id = history.snapshot.run_id
                    self._table_expires_at = monotonic() + CACHE_SECONDS
                table = self._table
        groups = [group for group in table["groups"] if group["category_id"] in routes]
        rows = [
            group
            | {
                "category": group["category_id"],
                "service_name": routes[group["category_id"]].service_name,
            }
            for group in groups[offset : offset + limit]
        ]
        return HistoryTableResponse(
            rows=rows,
            total_count=len(groups),
            limit=limit,
            offset=offset,
            **table,
        )
