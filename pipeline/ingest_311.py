"""Load Philadelphia 311 cases into PostGIS one committed day at a time."""

import argparse
import os
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

from pipeline.carto import BASE_URL, CITY_TIMEZONE, CartoSource, SourceError, Window
from pipeline.records import (
    ID_PATTERN,
    Ticket,
    information_request,
    source_text,
    ticket_from_row,
    timestamp,
)
from pipeline.store import (
    COUNTERS,
    DIRECTORY,
    commit_window,
    finalize_run,
    ingest_connection,
    save_receipt,
    write_json,
)

ONE_DAY = timedelta(days=1)


def source_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("CARTO metadata timestamp is missing a timezone.")
    return parsed.astimezone(CITY_TIMEZONE)


def backfill_plan(source: dict, start: date, end: date | None, recheck_days: int) -> dict:
    source_end = source_timestamp(source["latest_created"]).date() + ONE_DAY
    end = end or source_end
    if not start < end <= source_end:
        raise ValueError(f"Choose a non-empty backfill range ending no later than {source_end}.")
    return {
        "scope_start": start.isoformat(),
        "created_start": start.isoformat(),
        "created_end": end.isoformat(),
        "recheck_days": recheck_days,
        "source": source,
    }


def day_windows(kind: str, start: date, end: date) -> Iterator[Window]:
    while start < end:
        yield Window(kind, start)
        start += ONE_DAY


def planned_windows(plan: dict) -> Iterator[Window]:
    created_start = date.fromisoformat(plan["created_start"])
    created_end = date.fromisoformat(plan["created_end"])
    yield from day_windows("created", created_start, created_end)
    recheck_start = created_end - timedelta(days=plan["recheck_days"])
    yield from day_windows("recheck", max(created_start, recheck_start), created_end)
    if "updated_start" in plan:
        yield from day_windows(
            "updated",
            date.fromisoformat(plan["updated_start"]),
            date.fromisoformat(plan["updated_end"]),
        )


def prepare_tickets(
    rows: list[dict],
) -> tuple[list[Ticket], dict, list[tuple[str, str]], list[tuple[str, datetime]]]:
    counts = dict.fromkeys(COUNTERS, 0)
    counts["rows_fetched"] = len(rows)
    tickets = []
    rejects = []
    information_updates = []
    seen = set()
    for row in rows:
        request_id = source_text(row, "service_request_id")
        valid_id = bool(ID_PATTERN.fullmatch(request_id))
        if valid_id and request_id in seen:
            raise SourceError("CARTO returned more than one row for a case ID in a single window.")
        if valid_id:
            seen.add(request_id)
        if information_request(row):
            counts["rows_skipped_info_requests"] += 1
            if valid_id:
                try:
                    changed_at = timestamp(source_text(row, "updated_datetime"), "updated_datetime")
                except ValueError:
                    changed_at = None
                if changed_at is not None:
                    information_updates.append((request_id, changed_at))
            continue
        try:
            ticket = ticket_from_row(row)
        except ValueError as error:
            counts["rows_failed"] += 1
            rejects.append((request_id if valid_id else "", str(error)))
            continue
        counts["rows_without_location"] += ticket.lat is None
        counts["rows_without_zip"] += ticket.zip_code is None
        tickets.append(ticket)
    return tickets, counts, rejects, information_updates


def start_run(conn: psycopg.Connection, mode: str, source: CartoSource, plan: dict) -> int:
    pending = conn.execute(
        "SELECT id, mode FROM ingest_runs WHERE finished_at IS NULL ORDER BY id LIMIT 1"
    ).fetchone()
    if pending:
        raise ValueError(
            f"Resume unfinished {pending['mode']} run {pending['id']} before starting a new run."
        )
    row = conn.execute(
        "INSERT INTO ingest_runs (mode, source_url, plan) VALUES (%s, %s, %s) RETURNING id",
        (mode, source.url, Jsonb(plan)),
    ).fetchone()
    return row["id"]


def run_ingest(
    conn: psycopg.Connection, source: CartoSource, run_id: int, mode: str, output: Path
) -> Path:
    run = conn.execute("SELECT * FROM ingest_runs WHERE id = %s", (run_id,)).fetchone()
    if run is None or run["mode"] != mode or run["source_url"] != source.url:
        raise ValueError("Resume requires a run ID from this database, command and CARTO endpoint.")
    output.mkdir(parents=True, exist_ok=True)
    print(f"{mode} run {run_id}", flush=True)
    if run["finished_at"]:
        return save_receipt(conn, run_id, output)

    plan = run["plan"]
    scope_start = date.fromisoformat(plan["scope_start"])
    scope_end = date.fromisoformat(plan["created_end"])
    completed = {
        (row["kind"], row["calendar_day"])
        for row in conn.execute(
            "SELECT kind, calendar_day FROM ingest_windows WHERE run_id = %s", (run_id,)
        )
    }
    checkpoint = output / f"ingest-checkpoint-{run_id}.json"
    try:
        for window in planned_windows(plan):
            if (window.kind, window.day) in completed:
                continue
            previous_activity = source.activity.copy()
            rows = source.fetch_window(window, scope_start, scope_end)
            tickets, counts, rejects, information_updates = prepare_tickets(rows)
            counts.update(
                {
                    name: current - previous_activity[name]
                    for name, current in source.activity.items()
                }
            )
            commit_window(conn, run_id, window, tickets, counts, rejects, information_updates)
            write_json(
                checkpoint,
                {"run_id": run_id, "pass": window.kind, "last_committed_day": window.day},
            )
            print(
                f"{window.kind} {window.day}: fetched={counts['rows_fetched']} "
                f"inserted={counts['rows_inserted']} updated={counts['rows_updated']} "
                f"info={counts['rows_skipped_info_requests']} rejected={counts['rows_failed']} "
                f"retries={counts['http_retries']} rate_limits={counts['rate_limits']}",
                flush=True,
            )
        finalize_run(conn, run_id)
        return save_receipt(conn, run_id, output)
    except (SourceError, psycopg.Error, OSError, KeyboardInterrupt):
        print(f"Run {run_id} is resumable from the last committed window.", flush=True)
        raise


def base_parser(description: str | None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--output-dir", type=Path, required=True, help="Private audit output directory"
    )
    parser.add_argument("--resume", type=int, metavar="RUN_ID")
    return parser


def cli_settings(parser: argparse.ArgumentParser) -> tuple[str, str]:
    load_dotenv(DIRECTORY.parent / ".env")
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        parser.error("Set DATABASE_URL for the intended PostGIS database.")
    return dsn, os.environ.get("CARTO_BASE_URL", BASE_URL)


def main() -> None:
    parser = base_parser(__doc__)
    parser.add_argument("--start", type=date.fromisoformat, help="First Philadelphia calendar date")
    parser.add_argument(
        "--end", type=date.fromisoformat, help="Exclusive end date, default source end"
    )
    parser.add_argument("--recheck-days", type=int, default=14)
    args = parser.parse_args()
    if (args.resume is None and args.start is None) or (
        args.resume is not None and (args.start is not None or args.end is not None)
    ):
        parser.error("Provide --start for a new run, or --resume for an existing run.")
    if args.recheck_days < 0:
        parser.error("--recheck-days must be non-negative.")
    dsn, endpoint = cli_settings(parser)
    with ingest_connection(dsn) as conn, httpx.Client(timeout=60) as client:
        source = CartoSource(client, endpoint)
        run_id = args.resume
        if run_id is None:
            plan = backfill_plan(source.snapshot(), args.start, args.end, args.recheck_days)
            run_id = start_run(conn, "backfill", source, plan)
        print(run_ingest(conn, source, run_id, "backfill", args.output_dir))


if __name__ == "__main__":
    main()
