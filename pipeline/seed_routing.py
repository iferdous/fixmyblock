"""Seed the reviewed Philadelphia case-subtype map from its versioned CSV."""

import argparse
import csv
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

DIRECTORY = Path(__file__).resolve().parent
ROUTING_FIELDS = (
    "service_name",
    "service_type",
    "category_id",
    "category",
    "agency",
    "what_happens_next",
    "in_scope",
    "reason",
    "source_url",
)


def read_routes(path: Path) -> list[tuple[str | bool | None, ...]]:
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if tuple(reader.fieldnames or ()) != ROUTING_FIELDS:
            raise ValueError("Unexpected routing CSV columns.")
        routes = []
        keys = set()
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Incomplete routing CSV row {reader.line_num}.")
            name, subtype, category_id, category, agency, next_step, scope, reason, url = (
                row[field].strip() for field in ROUTING_FIELDS
            )
            key = (name, subtype)
            if not name or not reason or scope not in {"true", "false"} or key in keys:
                raise ValueError(f"Invalid or duplicate routing CSV row {reader.line_num}.")
            in_scope = scope == "true"
            if in_scope and not all((subtype, category_id, category, agency, next_step, url)):
                raise ValueError(f"Incomplete in-scope route on row {reader.line_num}.")
            keys.add(key)
            routes.append(
                (
                    name,
                    subtype,
                    category_id or None,
                    category or None,
                    agency or None,
                    next_step or None,
                    in_scope,
                    reason,
                    url or None,
                )
            )
    if not routes:
        raise ValueError("The routing CSV is empty.")
    return routes


def seed_routes(conn: psycopg.Connection, path: Path = DIRECTORY / "routing.csv") -> int:
    routes = read_routes(path)
    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute("LOCK TABLE routing IN SHARE ROW EXCLUSIVE MODE")
        cursor.execute("DELETE FROM routing")
        cursor.executemany(
            """
            INSERT INTO routing (
                service_name, service_type, category_id, category, agency,
                what_happens_next, in_scope, reason, source_url
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            routes,
        )
    return len(routes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routing-file", type=Path, default=DIRECTORY / "routing.csv")
    args = parser.parse_args()
    load_dotenv(DIRECTORY.parent / ".env")
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        parser.error("Set DATABASE_URL for the intended PostGIS database.")
    with psycopg.connect(dsn) as conn:
        count = seed_routes(conn, args.routing_file)
    print(f"Seeded {count} routing rules.")


if __name__ == "__main__":
    main()
