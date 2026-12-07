"""Publish aggregate closure-time, nearby, and latency receipts from PostGIS."""

import argparse
import json
import math
import os
import platform
from datetime import datetime
from pathlib import Path
from time import perf_counter

import psycopg
from dotenv import load_dotenv

from backend.app.history import NEARBY_SQL, History, HistorySnapshot
from backend.app.routing import RELATED_SUBTYPES

ROOT = Path(__file__).resolve().parents[1]
CATEGORY = "pothole"
ZIP = "19143"
SAMPLES = 20
LAT = 39.936370501200926
LON = -75.21898440902527
INTERSECTION_SOURCE = "https://api.phila.gov/ais/v1/search/WOODLAND%20AVE%20%26%20S%2054TH%20ST"


def record(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, default=lambda obj: obj.isoformat(), indent=2) + "\n")


def demo_cases(table: dict, history: History, conn: psycopg.Connection) -> dict:
    high = next(
        row for row in table["groups"] if row["category_id"] == CATEGORY and row["zip_code"] == ZIP
    )
    small = min(
        (
            row
            for row in table["groups"]
            if 10 <= row["n"] <= 20 and row["zip_code"].startswith("191")
        ),
        key=lambda row: (row["n"], row["category_id"], row["zip_code"]),
    )
    sparse = max(
        (
            row
            for row in table["sparse_groups"]
            if row["zip_code"].startswith("191")
            and table["citywide"][row["category_id"]]["n"] >= 10
        ),
        key=lambda row: (row["n"], row["category_id"], row["zip_code"]),
    )
    profiles = zip(("well_sampled", "small_sample", "citywide_fallback"), (high, small, sparse))
    return {
        "as_of": table["as_of"],
        "cases": [
            {"example": label} | history.median_wait_time(conn, row["category_id"], row["zip_code"])
            for label, row in profiles
        ],
    }


def timings(operation) -> dict:
    samples = []
    for _ in range(SAMPLES):
        start = perf_counter()
        operation()
        samples.append((perf_counter() - start) * 1000)
    ordered = sorted(samples)
    return {
        "n": SAMPLES,
        "min_ms": round(ordered[0], 4),
        "p95_ms": round(ordered[math.ceil(0.95 * SAMPLES) - 1], 4),
        "max_ms": round(ordered[-1], 4),
    }


def index_names(node: dict) -> list[str]:
    names = [node["Index Name"]] if "Index Name" in node else []
    for child in node.get("Plans", []):
        names.extend(index_names(child))
    return names


def publish(conn: psycopg.Connection, output: Path, reference_at: datetime, revision: str) -> None:
    snapshot = HistorySnapshot.load(conn)
    history = History(snapshot)
    start = perf_counter()
    table = history.median_table(conn)
    table["grouped_query_ms"] = round((perf_counter() - start) * 1000, 3)
    table["eligible_zip_groups"] = len(table["groups"])
    table["sparse_zip_groups"] = len(table["sparse_groups"])
    demos = demo_cases(table, history, conn)
    uncached = History(snapshot, cache_ttl=0)
    history.median_wait_time(conn, CATEGORY, ZIP)

    def nearby(radius: int = 200, days: int = 90) -> dict:
        return history.nearby_reports(
            conn, LAT, LON, CATEGORY, radius, days, reference_at=reference_at
        )

    examples = []
    nearby_fields = (
        "radius_m",
        "window_days",
        "as_of",
        "window_start",
        "window_end",
        "coverage_complete",
        "same_category_count",
        "related_category_count",
        "total_count",
    )
    for radius, days in ((200, 90), (500, 90), (500, 180)):
        result = nearby(radius, days)
        examples.append({key: result[key] for key in nearby_fields})

    window = snapshot.window(90, reference_at=reference_at)
    related = RELATED_SUBTYPES[CATEGORY]
    explain = conn.execute(
        "EXPLAIN (FORMAT JSON) " + NEARBY_SQL,
        {
            "lat": LAT,
            "lon": LON,
            "radius": 200,
            "category": CATEGORY,
            "related_names": [name for name, _ in related],
            "related_types": [subtype for _, subtype in related],
            "start": window["window_start"],
            "end": window["window_end"],
        },
    ).fetchone()[0][0]["Plan"]

    stored, closed, errors = conn.execute(
        """
        SELECT count(*), count(*) FILTER (WHERE status = 'Closed'),
               count(*) FILTER (WHERE status = 'Closed' AND closed_datetime < requested_datetime)
        FROM service_requests
        """
    ).fetchone()
    report = {
        "revision": revision,
        "environment": {
            "runner": platform.platform(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
            "postgres": conn.execute("SHOW server_version").fetchone()[0],
            "postgis": conn.execute("SELECT postgis_lib_version()").fetchone()[0],
        },
        "snapshot_run_id": snapshot.run_id,
        "source_as_of": snapshot.as_of,
        "benchmark_category_id": CATEGORY,
        "benchmark_zip": ZIP,
        "worked_median": {
            "zip": history.median_wait_time(conn, CATEGORY, ZIP),
            "citywide": history.citywide_median(conn, CATEGORY),
        },
        "nearby_examples": {
            "place": "Woodland Avenue and South 54th Street",
            "coordinates_source": INTERSECTION_SOURCE,
            "reference_at": reference_at,
            "radius_comparisons": examples,
            "query_indexes": sorted(set(index_names(explain))),
        },
        "timings": {
            "uncached_zip_query": timings(lambda: uncached.median_wait_time(conn, CATEGORY, ZIP)),
            "cached_zip_query": timings(lambda: history.median_wait_time(conn, CATEGORY, ZIP)),
            "nearby_query": timings(nearby),
        },
        "quality": {
            "stored_tickets": stored,
            "closed_tickets": closed,
            "excluded_negative_closures": errors,
            "negative_closure_percent": round(errors / closed * 100, 5) if closed else None,
        },
    }
    # Keep just eligible medians in the public ZIP table; the report has sparse coverage counts.
    del table["sparse_groups"]
    output.mkdir(parents=True, exist_ok=True)
    record(output / "median-table.json", table)
    record(output / "demo-cases.json", demos)
    record(output / "history-benchmark.json", report)
    print(f"Measured {stored:,} stored tickets and {table['eligible_zip_groups']} ZIP groups.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference-at", type=datetime.fromisoformat, required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        parser.error("Set DATABASE_URL for the measured PostGIS snapshot.")
    with psycopg.connect(dsn, autocommit=True) as conn:
        publish(conn, args.output_dir, args.reference_at, args.revision)


if __name__ == "__main__":
    main()
