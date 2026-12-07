"""Summarize Stage 11 pilot JSONL or markdown logs into truthful counts and a draft report."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

VALID_VERDICTS = {"yes", "no", "not_sure"}
TRIAGE_BUCKETS = ("Model wrong", "UI confusing", "Feature request")
UI_KEYWORDS = ("ui", "confus", "button", "unclear", "layout", "screen", "hard to find", "copy")
FEATURE_KEYWORDS = (
    "feature",
    "wish",
    "would be nice",
    "add ",
    "dark mode",
    "language",
    "spanish",
    "notify",
    "notification",
    "track",
)


@dataclass(frozen=True)
class PilotEntry:
    participant_id: str | None
    source_mode: str
    top_category: str
    selected_category: str
    verdict: str
    top3_saved: bool
    clicked_311: bool
    note: str | None = None


@dataclass(frozen=True)
class PilotSummary:
    total_uses: int
    unique_participants: int
    participant_ids: list[str]
    verdict_yes: int
    verdict_no: int
    verdict_not_sure: int
    top3_saved: int
    clicked_311: int
    triage_counts: dict[str, int]
    target_uses_met: bool
    target_participants_met: bool


def classify_triage_bucket(entry: PilotEntry) -> str | None:
    """Assign an entry to at most one Stage 11 triage bucket."""
    note_lower = (entry.note or "").lower()
    if any(keyword in note_lower for keyword in UI_KEYWORDS):
        return "UI confusing"
    if any(keyword in note_lower for keyword in FEATURE_KEYWORDS):
        return "Feature request"
    if entry.verdict == "no" or any(
        word in note_lower for word in ("wrong", "model", "category", "misclass")
    ):
        return "Model wrong"
    return None


def load_jsonl_entries(path: Path) -> list[PilotEntry]:
    """Parse append-only Stage 11 JSONL records emitted by PilotLog."""
    entries: list[PilotEntry] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        payload = json.loads(line)
        verdict = str(payload["verdict"]).strip()
        if verdict not in VALID_VERDICTS:
            raise ValueError(f"Unsupported verdict in {path}: {verdict!r}")
        top_cat = str(payload["top_category"]).strip()
        selected_cat = str(payload["selected_category"]).strip()
        top3_saved = bool(payload.get("top3_saved", verdict == "no" and selected_cat != top_cat))
        participant = payload.get("participant_id")
        note = payload.get("note")
        entries.append(
            PilotEntry(
                participant_id=str(participant).strip() if participant else None,
                source_mode=str(payload["source_mode"]).strip(),
                top_category=top_cat,
                selected_category=selected_cat,
                verdict=verdict,
                top3_saved=top3_saved,
                clicked_311=bool(payload.get("clicked_311", False)),
                note=str(note).strip() if note else None,
            )
        )
    return entries


def parse_explicit_triage_counts(text: str) -> dict[str, int] | None:
    """Read manually entered weekly triage bucket counts from feedback-log markdown if > 0."""
    counts: dict[str, int] = {bucket: 0 for bucket in TRIAGE_BUCKETS}
    current_bucket: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        heading_match = re.match(r"^###\s+(.+)$", stripped)
        if heading_match:
            heading = heading_match.group(1).strip()
            current_bucket = heading if heading in counts else None
            continue
        if current_bucket is not None:
            count_match = re.match(r"^-\s*Count:\s*`?(\d+)`?", stripped)
            if count_match:
                counts[current_bucket] = int(count_match.group(1))
    if any(value > 0 for value in counts.values()):
        return counts
    return None


def load_markdown_entries(text: str) -> tuple[list[PilotEntry], dict[str, int] | None]:
    """Parse markdown feedback table rows copied from feedback-log-template.md."""
    entries: list[PilotEntry] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 8:
            continue
        (
            date_cell,
            pid_cell,
            _version_cell,
            source_cell,
            top_cell,
            verdict_cell,
            sel_cell,
            clk_cell,
        ) = cells[:8]
        note_cell = cells[8] if len(cells) > 8 else ""

        # Skip markdown header, divider, and untouched template placeholder rows.
        if (
            date_cell.lower() == "date"
            or set(date_cell) <= {"-", ":"}
            or "xx" in date_cell.lower()
            or "/" in verdict_cell
        ):
            continue

        verdict = verdict_cell.lower()
        if verdict not in VALID_VERDICTS:
            raise ValueError(f"Unsupported verdict in markdown row: {verdict_cell!r}")
        pid = None if pid_cell in {"", "-", "N/A", "n/a"} else pid_cell
        note = None if note_cell in {"", "-", "N/A", "n/a"} else note_cell
        source_mode = "upload" if source_cell == "own" else source_cell
        top3_saved = verdict == "no" and sel_cell != top_cell
        clicked = clk_cell.lower() in {"yes", "true", "1"}
        entries.append(
            PilotEntry(
                participant_id=pid,
                source_mode=source_mode,
                top_category=top_cell,
                selected_category=sel_cell,
                verdict=verdict,
                top3_saved=top3_saved,
                clicked_311=clicked,
                note=note,
            )
        )
    return entries, parse_explicit_triage_counts(text)


def load_pilot_inputs(paths: list[Path]) -> tuple[list[PilotEntry], dict[str, int] | None]:
    """Load one or more JSONL or markdown pilot log files."""
    all_entries: list[PilotEntry] = []
    explicit_triage: dict[str, int] | None = None
    for path in paths:
        if path.suffix.lower() == ".jsonl":
            all_entries.extend(load_jsonl_entries(path))
        else:
            text = path.read_text(encoding="utf-8")
            md_entries, md_triage = load_markdown_entries(text)
            all_entries.extend(md_entries)
            if md_triage is not None:
                if explicit_triage is None:
                    explicit_triage = dict(md_triage)
                else:
                    for bucket, value in md_triage.items():
                        explicit_triage[bucket] = explicit_triage.get(bucket, 0) + value
    return all_entries, explicit_triage


def summarize_entries(
    entries: list[PilotEntry], explicit_triage: dict[str, int] | None = None
) -> PilotSummary:
    """Compute counts needed for Stage 11 gate review."""
    participants = sorted({entry.participant_id for entry in entries if entry.participant_id})
    yes_count = sum(1 for entry in entries if entry.verdict == "yes")
    no_count = sum(1 for entry in entries if entry.verdict == "no")
    not_sure_count = sum(1 for entry in entries if entry.verdict == "not_sure")
    top3_count = sum(1 for entry in entries if entry.top3_saved)
    click_count = sum(1 for entry in entries if entry.clicked_311)

    if explicit_triage is not None:
        triage_counts = {bucket: explicit_triage.get(bucket, 0) for bucket in TRIAGE_BUCKETS}
    else:
        triage_counts = {bucket: 0 for bucket in TRIAGE_BUCKETS}
        for entry in entries:
            bucket = classify_triage_bucket(entry)
            if bucket is not None:
                triage_counts[bucket] += 1

    total = len(entries)
    return PilotSummary(
        total_uses=total,
        unique_participants=len(participants),
        participant_ids=participants,
        verdict_yes=yes_count,
        verdict_no=no_count,
        verdict_not_sure=not_sure_count,
        top3_saved=top3_count,
        clicked_311=click_count,
        triage_counts=triage_counts,
        target_uses_met=total >= 20,
        target_participants_met=len(participants) >= 10,
    )


def render_report(
    summary: PilotSummary, report_date: str | None = None, app_version: str = "unreleased"
) -> str:
    """Render a draft Stage 11 pilot report matching docs/pilot/report-template.md sections."""
    date_label = report_date or datetime.now(UTC).strftime("%Y-%m-%d")
    uses = summary.total_uses
    uses_gate = "met (`>= 20`)" if summary.target_uses_met else "not yet met (`< 20`)"
    users_gate = (
        "met (`10–20` target)" if summary.target_participants_met else "not yet met (`< 10`)"
    )

    lines = [
        f"# Stage 11 pilot report — {date_label}",
        "",
        "Status: **Draft from recorded pilot logs** (verify against private triage notes).",
        f"App version(s) tested: `{app_version}`",
        "",
        "## Users",
        "",
        f"- Used the demo (unique anonymous IDs): `{summary.unique_participants}` ({users_gate})",
        f"- Total pilot uses: `{uses}` ({uses_gate})",
        "",
        "## Correct routing",
        "",
        f"- Top-1 judged right by user (`yes`): `{summary.verdict_yes} of {uses}` uses",
        (
            f"- Top-3 saved it (user switched from Top-1 to Top-2 or Top-3): "
            f"`{summary.top3_saved} of {uses}` uses"
        ),
        (
            f"- Not right (`no`): `{summary.verdict_no} of {uses}` uses; "
            f"`not_sure`: `{summary.verdict_not_sure} of {uses}` uses"
        ),
        "",
        "## Click-through",
        "",
        f"- Clicked **Report to Philly 311 →**: `{summary.clicked_311} of {uses}` uses",
        "",
        "## Feedback triage",
        "",
        f"- **Model wrong:** `{summary.triage_counts['Model wrong']}` items",
        f"- **UI confusing:** `{summary.triage_counts['UI confusing']}` items",
        (
            f"- **Feature request:** `{summary.triage_counts['Feature request']}` "
            "items (deferred to v2)"
        ),
        "",
        "## What changed",
        "",
        "- Fill in UI or routing fixes committed during the 2-week pilot window (or state none).",
        "",
        "## What did not happen",
        "",
        "- Fill in honest negatives observed during the 2-week pilot window.",
        "",
        "## Volunteered photos",
        "",
        "- Count: `0` (update manually only if residents explicitly opted in).",
        "",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        action="append",
        required=True,
        help="Path to a Stage 11 JSONL or markdown feedback log (repeatable).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional path to write the rendered markdown report.",
    )
    parser.add_argument("--date", help="Report date YYYY-MM-DD (defaults to UTC today).")
    parser.add_argument("--version", default="unreleased", help="App commit SHA / version tested.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary to stdout.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    entries, explicit_triage = load_pilot_inputs(args.input)
    summary = summarize_entries(entries, explicit_triage=explicit_triage)
    report = render_report(summary, report_date=args.date, app_version=args.version)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")

    if args.json:
        print(json.dumps(asdict(summary), indent=2))
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
