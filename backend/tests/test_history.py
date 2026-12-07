"""Check closure statistics, freshness, and radius searches against PostGIS."""

import math
import os
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg.types.json import Jsonb

from app.history import History, HistorySnapshot, HistoryUnavailable
from pipeline import INGEST_LOCK
from pipeline.seed_routing import seed_routes
from scripts.build_median_table import index_names

AS_OF = datetime(2026, 11, 3, 8, tzinfo=UTC)
NOW = datetime(2026, 12, 4, 19, tzinfo=UTC)
CITY_HALL = (39.952257, -75.163341)
SNAPSHOT = HistorySnapshot(1, NOW, AS_OF - timedelta(days=731), AS_OF, AS_OF)
PLAN = {
    "scope_start": "2024-11-01",
    "created_end": "2026-11-04",
    "source": {"latest_created": AS_OF.isoformat(), "latest_updated": AS_OF.isoformat()},
}


@pytest.fixture
def history(postgis_conn):
    seed_routes(postgis_conn)
    insert_run(postgis_conn, NOW)
    return History(HistorySnapshot.load(postgis_conn))


def insert_run(db, finished_at, *, plan=PLAN):
    db.execute(
        "INSERT INTO ingest_runs (mode, source_url, plan, finished_at) VALUES (%s,%s,%s,%s)",
        ("backfill", "fixture", Jsonb(plan), finished_at),
    )


def insert_case(
    db,
    identifier,
    *,
    zip_code="19143",
    status="Closed",
    duration=1,
    age_days=550,
    subtype="Pothole Repair",
    name="Street Defect",
    lat=None,
    lon=None,
):
    requested = AS_OF - timedelta(days=age_days)
    closed = requested + timedelta(days=duration) if duration is not None else None
    db.execute(
        """
        INSERT INTO service_requests (
            service_request_id, service_name, service_type, status, requested_datetime,
            closed_datetime, zip_code, lat, lon, source_row_hash
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'synthetic')
        """,
        (identifier, name, subtype, status, requested, closed, zip_code, lat, lon),
    )


def test_missing_location_and_empty_coverage_are_distinct_from_zero_matches():
    history = History(SNAPSHOT)
    assert history.nearby_reports(None, None, CITY_HALL[1], "pothole") == {
        "available": False,
        "reason": "no_location",
    }
    distant_future = NOW + timedelta(days=365)
    result = history.nearby_reports(None, *CITY_HALL, "pothole", reference_at=distant_future)
    assert result["available"] is False
    assert result["reason"] == "outside_data_coverage"
    assert "total_count" not in result
    with pytest.raises(ValueError, match="WGS84"):
        history.nearby_reports(None, math.nan, CITY_HALL[1], "pothole")


@pytest.mark.integration
def test_snapshot_uses_latest_complete_run_and_loaded_scope(postgis_conn):
    insert_run(postgis_conn, NOW)
    snapshot = HistorySnapshot.load(postgis_conn)
    assert snapshot.run_id == 1
    assert snapshot.as_of == AS_OF
    assert snapshot.ingested_at == NOW
    assert snapshot.coverage_start.isoformat() == "2024-11-01T00:00:00-04:00"

    insert_run(postgis_conn, NOW + timedelta(seconds=1), plan=PLAN | {"created_end": "2026-10-01"})
    snapshot = HistorySnapshot.load(postgis_conn)
    assert snapshot.as_of.isoformat() == "2026-09-30T23:59:59.999999-04:00"


@pytest.mark.integration
def test_history_rejects_partial_refresh_and_stale_snapshot(postgis_conn, history):
    db = postgis_conn
    cached = history.citywide_median(db, "pothole")

    with psycopg.connect(os.environ["TEST_DATABASE_URL"], autocommit=True) as writer:
        writer.execute("SELECT pg_advisory_lock(%s)", (INGEST_LOCK,))
        with pytest.raises(HistoryUnavailable, match="in progress"):
            history.median_table(db)
    insert_run(db, None)
    insert_case(db, "partly-refreshed", lat=CITY_HALL[0], lon=CITY_HALL[1], age_days=2)
    with pytest.raises(HistoryUnavailable, match="resume"):
        HistorySnapshot.load(db)
    with pytest.raises(HistoryUnavailable, match="resume"):
        history.nearby_reports(db, *CITY_HALL, "pothole", reference_at=NOW)
    assert history.citywide_median(db, "pothole") == cached

    db.execute(
        "UPDATE ingest_runs SET finished_at = %s WHERE finished_at IS NULL",
        (NOW + timedelta(seconds=1),),
    )
    with pytest.raises(HistoryUnavailable, match="current 311 snapshot"):
        history.median_wait_time(db, "pothole", "19143")
    current = History(HistorySnapshot.load(db))
    assert current.nearby_reports(db, *CITY_HALL, "pothole", reference_at=NOW)["total_count"] == 1


@pytest.mark.integration
def test_closed_only_median_small_sample_and_cache(postgis_conn, history):
    db = postgis_conn
    for index, days in enumerate(range(10, 31, 2)):
        insert_case(db, f"regular-{index}", duration=days)
    for index in range(9):
        insert_case(db, f"sparse-{index}", zip_code="19104", duration=40)
    for index in range(3):
        insert_case(db, f"open-{index}", status="Open", duration=None)
    insert_case(db, "negative", duration=-1)
    insert_case(db, "invalid-close", duration=None)
    insert_case(db, "cave-in", subtype="Cave-In Repair", duration=250)
    insert_case(db, "old", age_days=732)

    zip_result = history.median_wait_time(db, "pothole", "19143")
    assert (zip_result["median_days"], zip_result["n"], zip_result["total"]) == (20, 11, 16)
    assert zip_result["open_count"] == 3
    assert zip_result["excluded_negative"] == 1
    assert zip_result["as_of"] == AS_OF
    assert zip_result["coverage_complete"] is True

    # Passing no database proves this exact repeated call is served by the instance cache.
    assert history.median_wait_time(None, "pothole", "19143") == zip_result
    sparse = history.median_wait_time(db, "pothole", "19104")
    assert (sparse["median_days"], sparse["n"], sparse["status"]) == (None, 9, "not_enough_data")
    fallback = sparse["citywide_fallback"]
    assert (fallback["median_days"], fallback["n"]) == (29, 20)

    no_data = history.median_wait_time(db, "pothole", "19105")
    assert no_data["n"] == 0 and no_data["citywide_fallback"] == fallback
    table = history.median_table(db)
    assert len(table["groups"]) == 1
    assert table["groups"][0]["median_days"] == zip_result["median_days"]
    assert table["sparse_groups"][0]["median_days"] is None
    assert table["overall"]["excluded_negative"] == 1


@pytest.mark.integration
def test_grouped_history_uses_both_dumping_subtypes_and_accepts_zero_days(postgis_conn, history):
    for index, subtype in enumerate(["Illegal Dumping", "Short Dumping"] * 5):
        insert_case(postgis_conn, str(index), subtype=subtype, name="Illegal Dumping", duration=0)
    result = history.median_wait_time(postgis_conn, "illegal_dumping", "19143")
    assert (result["median_days"], result["n"]) == (0, 10)


def longitude_at(metres):
    lat, lon = CITY_HALL
    half_arc = math.sin(metres / (2 * 6_371_000))
    return lon + math.degrees(2 * math.asin(half_arc / math.cos(math.radians(lat))))


@pytest.mark.integration
def test_nearby_distance_related_and_coverage(postgis_conn, history):
    db = postgis_conn
    for metres in (50, 150, 250, 500):
        insert_case(db, f"at-{metres}", lat=CITY_HALL[0], lon=longitude_at(metres), age_days=25)
    insert_case(
        db, "related", subtype="Cave-In Repair", lat=CITY_HALL[0], lon=longitude_at(45), age_days=25
    )
    insert_case(db, "too-old", lat=CITY_HALL[0], lon=longitude_at(10), age_days=89)
    result = history.nearby_reports(db, *CITY_HALL, "pothole", reference_at=NOW)
    assert result["available"] is True and result["coverage_complete"] is False
    assert result["as_of"] == AS_OF
    assert result["total_count"] == 3
    assert [row["service_request_id"] for row in result["same_category"]] == ["at-50", "at-150"]
    assert [row["distance_m"] for row in result["same_category"]] == [50, 150]
    assert [row["service_request_id"] for row in result["related_category"]] == ["related"]
    assert all("address" not in row for row in result["same_category"])
    assert result["same_category"][0]["approx_lat"] == round(CITY_HALL[0], 3)
    empty = history.nearby_reports(db, *CITY_HALL, "graffiti", reference_at=NOW)
    assert empty["available"] is True and empty["total_count"] == 0


@pytest.mark.integration
def test_nearby_limit_and_index_eligibility(postgis_conn, history):
    db = postgis_conn
    for index in range(25):
        insert_case(db, f"row-{index}", lat=CITY_HALL[0], lon=longitude_at(index + 20), age_days=20)
    result = history.nearby_reports(db, *CITY_HALL, "pothole", reference_at=NOW)
    assert (len(result["same_category"]), result["total_count"]) == (20, 25)
    assert result["same_category"][0]["service_request_id"] == "row-0"

    # A tiny sample can prefer a date index. Prove the partial GiST index supports the
    # spatial predicate in isolation and check the full plan on the real restored snapshot.
    db.execute("SET enable_seqscan = off")
    plan = db.execute(
        """
        EXPLAIN (FORMAT JSON)
        SELECT service_request_id FROM service_requests
        WHERE geom IS NOT NULL
          AND ST_DWithin(geom, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, 200)
        """,
        (CITY_HALL[1], CITY_HALL[0]),
    ).fetchone()
    assert "idx_service_requests_geom" in index_names(next(iter(plan.values()))[0]["Plan"])
