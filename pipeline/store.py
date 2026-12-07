"""Transactional window loads and private audit artifacts."""

import csv
import json
import os
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import fields
from datetime import date, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from pipeline import INGEST_LOCK
from pipeline.carto import Window
from pipeline.records import Ticket

DIRECTORY = Path(__file__).resolve().parent
COLUMNS = tuple(field.name for field in fields(Ticket)) + ("source_row_hash",)
COUNTERS = (
    "rows_fetched",
    "rows_inserted",
    "rows_updated",
    "rows_unchanged",
    "rows_skipped_info_requests",
    "rows_removed_as_information",
    "rows_failed",
    "rows_without_location",
    "rows_without_zip",
    "http_retries",
    "rate_limits",
    "csv_fallbacks",
)


@contextmanager
def ingest_connection(dsn: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as conn:
        locked = conn.execute("SELECT pg_try_advisory_lock(%s) AS locked", (INGEST_LOCK,))
        if not locked.fetchone()["locked"]:
            raise ValueError("Another FixMyBlock ingest is running on this database.")
        conn.execute((DIRECTORY / "schema.sql").read_text(encoding="utf-8"), prepare=False)
        yield conn
        # Closing the session releases the lock, including on an interrupted run.


def merge_tickets(conn: psycopg.Connection, tickets: list[Ticket]) -> tuple[int, int]:
    if not tickets:
        return (0, 0)
    columns = sql.SQL(", ").join(map(sql.Identifier, COLUMNS))
    assignments = sql.SQL(", ").join(
        sql.SQL("{key} = EXCLUDED.{key}").format(key=sql.Identifier(name)) for name in COLUMNS[1:]
    )
    conn.execute(
        sql.SQL(
            "CREATE TEMP TABLE incoming_tickets ON COMMIT DROP AS "
            "SELECT {} FROM service_requests WITH NO DATA"
        ).format(columns)
    )
    with conn.cursor().copy(
        sql.SQL("COPY incoming_tickets ({}) FROM STDIN").format(columns)
    ) as copy:
        for ticket in tickets:
            copy.write_row(ticket.db_values())

    counts = conn.execute(
        sql.SQL(
            """
            WITH previous AS MATERIALIZED (
                SELECT i.service_request_id, s.service_request_id IS NULL AS is_new
                FROM incoming_tickets i LEFT JOIN service_requests s USING (service_request_id)
            ), written AS (
                INSERT INTO service_requests ({columns})
                SELECT {columns} FROM incoming_tickets AS i
                WHERE NOT EXISTS (
                    SELECT 1 FROM information_reclassifications AS excluded_info
                    WHERE excluded_info.service_request_id = i.service_request_id
                      AND (i.updated_datetime IS NULL
                           OR i.updated_datetime <= excluded_info.updated_datetime)
                )
                ON CONFLICT (service_request_id) DO UPDATE
                SET {assignments}, updated_at = now()
                WHERE service_requests.source_row_hash <> EXCLUDED.source_row_hash
                  AND (service_requests.updated_datetime IS NULL
                    OR EXCLUDED.updated_datetime >= service_requests.updated_datetime)
                RETURNING service_request_id
            )
            SELECT count(*) FILTER (WHERE is_new) AS inserted,
                   count(*) FILTER (WHERE NOT is_new) AS updated
            FROM written JOIN previous USING (service_request_id)
            """
        ).format(columns=columns, assignments=assignments)
    ).fetchone()
    return counts["inserted"], counts["updated"]


def remove_information_requests(
    conn: psycopg.Connection, updates: list[tuple[str, datetime]]
) -> int:
    if not updates:
        return 0
    ids, versions = zip(*updates, strict=True)
    return conn.execute(
        """
        WITH incoming AS (
            SELECT * FROM unnest(%s::text[], %s::timestamptz[])
                AS info(service_request_id, updated_datetime)
        ), removed AS (
            DELETE FROM service_requests AS s USING incoming AS i
            WHERE i.service_request_id = s.service_request_id
              AND (s.updated_datetime IS NULL OR s.updated_datetime <= i.updated_datetime)
            RETURNING s.service_request_id
        ), remembered AS (
            INSERT INTO information_reclassifications (service_request_id, updated_datetime)
            SELECT i.service_request_id, i.updated_datetime FROM incoming AS i
            WHERE i.service_request_id IN (SELECT service_request_id FROM removed)
               OR i.service_request_id IN (
                    SELECT service_request_id FROM information_reclassifications
               )
            ON CONFLICT (service_request_id) DO UPDATE SET
                updated_datetime = greatest(
                    information_reclassifications.updated_datetime, EXCLUDED.updated_datetime
                )
            WHERE information_reclassifications.updated_datetime < EXCLUDED.updated_datetime
        )
        SELECT count(*) AS n FROM removed
        """,
        (list(ids), list(versions)),
    ).fetchone()["n"]


def commit_window(
    conn: psycopg.Connection,
    run_id: int,
    window: Window,
    tickets: list[Ticket],
    counts: dict,
    rejects: list[tuple[str, str]],
    information_updates: list[tuple[str, datetime]],
) -> None:
    # The case writes and progress row either both commit or both roll back.
    with conn.transaction():
        removed = remove_information_requests(conn, information_updates)
        inserted, updated = merge_tickets(conn, tickets)
        counts.update(
            rows_inserted=inserted,
            rows_updated=updated,
            rows_unchanged=len(tickets) - inserted - updated,
            rows_removed_as_information=removed,
        )
        conn.execute(
            "INSERT INTO ingest_windows VALUES (%s, %s, %s, %s, %s)",
            (run_id, window.kind, window.day, Jsonb(counts), Jsonb(rejects)),
        )


def write_json(path: Path, content: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(content, default=str, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _read_journal(conn: psycopg.Connection, run_id: int) -> list[dict]:
    return conn.execute(
        """
        SELECT kind, calendar_day, counts, rejects FROM ingest_windows WHERE run_id = %s
        ORDER BY CASE kind WHEN 'created' THEN 0 WHEN 'recheck' THEN 1 ELSE 2 END, calendar_day
        """,
        (run_id,),
    ).fetchall()


def _aggregate_receipt(conn: psycopg.Connection, run: dict, windows: list[dict]) -> dict:
    totals = Counter(dict.fromkeys(COUNTERS, 0))
    by_pass = {}
    for window in windows:
        totals.update(window["counts"])
        by_pass.setdefault(window["kind"], Counter(dict.fromkeys(COUNTERS, 0))).update(
            window["counts"]
        )

    plan = run["plan"]
    scope = (date.fromisoformat(plan["scope_start"]), date.fromisoformat(plan["created_end"]))
    where = """
        WHERE requested_datetime >= %s::date::timestamp AT TIME ZONE 'America/New_York'
          AND requested_datetime < %s::date::timestamp AT TIME ZONE 'America/New_York'
        """
    names = conn.execute(
        "SELECT service_name, count(*) AS n FROM service_requests "
        + where
        + " GROUP BY service_name ORDER BY n DESC, service_name LIMIT 30",
        scope,
    ).fetchall()
    stats = conn.execute(
        """
        SELECT count(*) AS rows_in_scope, count(*) FILTER (WHERE geom IS NULL) AS no_location,
               count(*) FILTER (WHERE zip_code IS NULL) AS no_zip,
               count(*) FILTER (WHERE closed_datetime < requested_datetime) AS negative_closure
        FROM service_requests
        """
        + where,
        scope,
    ).fetchone()
    statuses = conn.execute(
        "SELECT status, count(*) AS n FROM service_requests "
        + where
        + " GROUP BY status ORDER BY status",
        scope,
    ).fetchall()
    years = conn.execute(
        """
        SELECT extract(year FROM requested_datetime AT TIME ZONE 'America/New_York')::int
          AS requested_year, count(*) AS n
        FROM service_requests
        """
        + where
        + " GROUP BY 1 ORDER BY 1",
        scope,
    ).fetchall()
    return {
        "run_id": run["id"],
        "source": run["source_url"],
        "mode": run["mode"],
        "plan": plan,
        "started_at": run["started_at"],
        "finished_at": run["finished_at"],
        "wall_seconds": (
            (run["finished_at"] - run["started_at"]).total_seconds() if run["finished_at"] else None
        ),
        "postgres": conn.execute("SELECT current_setting('server_version') AS v").fetchone()["v"],
        "postgis": conn.execute("SELECT postgis_lib_version() AS v").fetchone()["v"],
        "windows_committed": len(windows),
        "totals": dict(totals),
        "by_pass": {kind: dict(counts) for kind, counts in by_pass.items()},
        "database_scope": stats,
        "top_service_names": names,
        "status_values": statuses,
        "requested_years": years,
    }


def finalize_run(conn: psycopg.Connection, run_id: int) -> None:
    # Capture the database totals before a later run can change the same scope.
    with conn.transaction():
        run = conn.execute(
            "UPDATE ingest_runs SET finished_at = now() WHERE id = %s RETURNING *", (run_id,)
        ).fetchone()
        receipt = _aggregate_receipt(conn, run, _read_journal(conn, run_id))
        conn.execute(
            "UPDATE ingest_runs SET receipt = %s WHERE id = %s",
            (Jsonb(receipt, dumps=lambda value: json.dumps(value, default=str)), run_id),
        )


def save_receipt(conn: psycopg.Connection, run_id: int, output: Path) -> Path:
    path = output / f"ingest-311-{run_id}.json"
    run = conn.execute("SELECT * FROM ingest_runs WHERE id = %s", (run_id,)).fetchone()
    windows = _read_journal(conn, run_id)
    receipt = run["receipt"]
    if receipt is None:
        # Older imports kept the original receipt outside PostgreSQL.
        if path.is_file():
            return path
        later_writes = conn.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM ingest_runs WHERE id > %s
                  AND (finished_at IS NOT NULL OR id IN (SELECT run_id FROM ingest_windows))
            ) AS changed
            """,
            (run_id,),
        ).fetchone()["changed"]
        if later_writes:
            raise ValueError("Use the original audit receipt for this legacy 311 run.")
        receipt = _aggregate_receipt(conn, run, windows)

    rejects_path = output / f"ingest-rejects-{run_id}.csv"
    rejects_tmp = rejects_path.with_suffix(".tmp")
    with rejects_tmp.open("w", encoding="utf-8", newline="") as dest:
        writer = csv.writer(dest)
        writer.writerow(("pass", "day", "service_request_id", "reason"))
        for window in windows:
            for reject in window["rejects"]:
                writer.writerow((window["kind"], window["calendar_day"], *reject))
    os.replace(rejects_tmp, rejects_path)
    write_json(path, receipt)
    return path
