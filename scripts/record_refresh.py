"""Format a Stage 12 weekly 311 refresh receipt markdown file from an ingest JSON receipt."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path


def render_refresh_markdown(
    receipt: dict,
    *,
    median_summary: dict | None = None,
    refresh_date: str | None = None,
) -> str:
    """Render docs/measurements/refresh-<date>.md with counts, source cutoff, and errors."""
    date_label = refresh_date or datetime.now(UTC).strftime("%Y-%m-%d")
    totals = receipt.get("totals", {})
    source = receipt.get("plan", {}).get("source", {})
    scope = receipt.get("database_scope", {})
    wall = receipt.get("wall_seconds")
    wall_str = f"{wall:.2f} s" if isinstance(wall, (int, float)) else "unknown"

    rows_inserted = int(totals.get("rows_inserted", 0))
    rows_updated = int(totals.get("rows_updated", 0))
    rows_unchanged = int(totals.get("rows_unchanged", 0))
    rows_fetched = int(totals.get("rows_fetched", 0))
    rows_failed = int(totals.get("rows_failed", 0))
    rows_info = int(totals.get("rows_skipped_info_requests", 0))
    rows_in_scope = scope.get("rows_in_scope")
    latest_created = source.get("latest_created", "unknown")
    latest_updated = source.get("latest_updated", "unknown")

    lines = [
        f"# Weekly 311 refresh receipt — {date_label}",
        "",
        f"- Run ID: `{receipt.get('run_id', 'unknown')}` (`mode={receipt.get('mode', 'refresh')}`)",
        f"- Source: `{receipt.get('source', 'https://phl.carto.com/api/v2/sql')}`",
        f"- Duration: `{wall_str}`",
        f"- Latest `requested_datetime` (`latest_created`): `{latest_created}`",
        f"- Latest `updated_datetime` (`latest_updated`): `{latest_updated}`",
        "",
        "## Row counts",
        "",
        f"- Rows fetched: `{rows_fetched}`",
        f"- Rows added (`rows_inserted`): `{rows_inserted}`",
        f"- Rows updated (`rows_updated`): `{rows_updated}`",
        f"- Rows skipped / unchanged (`rows_unchanged`): `{rows_unchanged}`",
        f"- Info requests filtered (`rows_skipped_info_requests`): `{rows_info}`",
        f"- Ingest errors (`rows_failed`): `{rows_failed}`",
    ]
    if rows_in_scope is not None:
        lines.append(f"- Total rows in scope after refresh: `{rows_in_scope}`")

    lines.extend(
        [
            "",
            "## Median wait-time query check",
            "",
            (
                "- Wait-time medians are computed on read directly from "
                "`service_requests` + `routing`."
            ),
        ]
    )
    if median_summary is not None:
        groups = median_summary.get("groups", [])
        sparse = median_summary.get("sparse_groups", [])
        lines.append(
            f"- Verified `{len(groups)}` eligible `(category, ZIP)` cohorts (`n >= 10`) "
            f"and `{len(sparse)}` sparse cohorts after refresh."
        )

    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True, help="Path to ingest-311-<id>.json")
    parser.add_argument(
        "--medians",
        type=Path,
        help="Optional median-table.json generated immediately after refresh",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Output markdown file path (default: docs/measurements/refresh-<UTC-date>.md)",
    )
    parser.add_argument("--date", help="Override YYYY-MM-DD receipt date")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
    median_summary = json.loads(args.medians.read_text(encoding="utf-8")) if args.medians else None
    date_label = args.date or datetime.now(UTC).strftime("%Y-%m-%d")
    output_path = args.output or Path("docs/measurements") / f"refresh-{date_label}.md"
    rendered = render_refresh_markdown(
        receipt,
        median_summary=median_summary,
        refresh_date=date_label,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
