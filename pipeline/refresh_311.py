"""Replay recent arrivals and source updates, including older cases with new activity."""

from datetime import date, timedelta

import httpx

from pipeline.carto import CartoSource
from pipeline.ingest_311 import (
    ONE_DAY,
    base_parser,
    cli_settings,
    run_ingest,
    source_timestamp,
    start_run,
)
from pipeline.store import ingest_connection

OVERLAP = timedelta(days=29)


def refresh_plan(last_plan: dict, source: dict) -> dict:
    scope_start = date.fromisoformat(last_plan["scope_start"])
    last_end = date.fromisoformat(last_plan["created_end"])
    newest_created = source_timestamp(source["latest_created"])
    newest_updated = source_timestamp(source["latest_updated"])
    last_created = source_timestamp(last_plan["source"]["latest_created"])
    last_updated = source_timestamp(last_plan["source"]["latest_updated"])
    newest_created_day = newest_created.date()
    created_end = newest_created_day + ONE_DAY
    if (
        created_end < last_end
        or newest_created.timestamp() < last_created.timestamp()
        or newest_updated.timestamp() < last_updated.timestamp()
    ):
        raise ValueError(
            "CARTO's freshness moved backwards. Verify the publisher before refreshing."
        )
    return {
        "scope_start": scope_start.isoformat(),
        "created_start": max(scope_start, min(last_end, newest_created_day - OVERLAP)).isoformat(),
        "created_end": created_end.isoformat(),
        # Re-read days around the last successful source watermark and advance it on success.
        "updated_start": max(scope_start, last_updated.date() - OVERLAP).isoformat(),
        "updated_end": (newest_updated.date() + ONE_DAY).isoformat(),
        "recheck_days": 0,
        "source": source,
    }


def main() -> None:
    parser = base_parser(__doc__)
    args = parser.parse_args()
    dsn, endpoint = cli_settings(parser)
    with ingest_connection(dsn) as conn, httpx.Client(timeout=60) as client:
        source = CartoSource(client, endpoint)
        run_id = args.resume
        if run_id is None:
            previous = conn.execute(
                """
                SELECT plan FROM ingest_runs WHERE finished_at IS NOT NULL AND source_url = %s
                ORDER BY finished_at DESC, id DESC LIMIT 1
                """,
                (endpoint,),
            ).fetchone()
            if previous is None:
                parser.error("Complete a backfill for this source before the first refresh.")
            plan = refresh_plan(previous["plan"], source.snapshot())
            run_id = start_run(conn, "refresh", source, plan)
        print(run_ingest(conn, source, run_id, "refresh", args.output_dir))


if __name__ == "__main__":
    main()
