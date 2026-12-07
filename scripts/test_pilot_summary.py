"""Tests for Stage 11 pilot log parsing and summary report rendering."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from summarize_pilot import (  # noqa: E402
    load_markdown_entries,
    load_pilot_inputs,
    render_report,
    summarize_entries,
)


def test_summarize_jsonl_pilot_log(tmp_path):
    jsonl_path = tmp_path / "week1.pilot.jsonl"
    records = [
        {
            "participant_id": "P01",
            "source_mode": "upload",
            "top_category": "pothole",
            "selected_category": "pothole",
            "verdict": "yes",
            "top3_saved": False,
            "clicked_311": True,
            "note": None,
        },
        {
            "participant_id": "P02",
            "source_mode": "upload",
            "top_category": "pothole",
            "selected_category": "sidewalk",
            "verdict": "no",
            "top3_saved": True,
            "clicked_311": True,
            "note": "model picked pothole instead of sunken sidewalk",
        },
        {
            "participant_id": "P01",
            "source_mode": "text",
            "top_category": "illegal_dumping",
            "selected_category": "illegal_dumping",
            "verdict": "not_sure",
            "top3_saved": False,
            "clicked_311": False,
            "note": "copy button was a bit unclear on phone",
        },
        {
            "participant_id": "P03",
            "source_mode": "demo",
            "top_category": "graffiti",
            "selected_category": "graffiti",
            "verdict": "yes",
            "top3_saved": False,
            "clicked_311": False,
            "note": "would be nice to have Spanish language",
        },
    ]
    jsonl_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    entries, explicit = load_pilot_inputs([jsonl_path])
    assert explicit is None
    summary = summarize_entries(entries)

    assert summary.total_uses == 4
    assert summary.unique_participants == 3
    assert summary.participant_ids == ["P01", "P02", "P03"]
    assert summary.verdict_yes == 2
    assert summary.verdict_no == 1
    assert summary.verdict_not_sure == 1
    assert summary.top3_saved == 1
    assert summary.clicked_311 == 2
    assert summary.triage_counts == {
        "Model wrong": 1,
        "UI confusing": 1,
        "Feature request": 1,
    }
    assert summary.target_uses_met is False
    assert summary.target_participants_met is False

    report = render_report(summary, report_date="2026-12-19", app_version="abc1234")
    assert "`2 of 4` uses" in report
    assert "`1 of 4` uses" in report
    assert "App version(s) tested: `abc1234`" in report


def test_summarize_markdown_feedback_log_skips_template_placeholder():
    template_text = Path(ROOT.parent / "docs/pilot/feedback-log-template.md").read_text(
        encoding="utf-8"
    )
    entries, explicit = load_markdown_entries(template_text)
    assert entries == []
    assert explicit is None

    populated_md = (
        "# Stage 11 pilot feedback log\n\n"
        "| Date | Participant ID | App version / week | Photo source | Top-1 shown "
        "| Verdict | Selected category | Clicked 311 | Notes |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 2026-12-06 | P01 | abc123 | own | pothole | yes | pothole | yes | - |\n"
        "| 2026-12-06 | P02 | abc123 | own | pothole | no | sidewalk | no "
        "| Model misclassified |\n\n"
        "## Weekly triage buckets\n\n"
        "### Model wrong\n\n"
        "- Count: `1`\n\n"
        "### UI confusing\n\n"
        "- Count: `2`\n\n"
        "### Feature request\n\n"
        "- Count: `0`\n"
    )
    entries, explicit = load_markdown_entries(populated_md)
    assert len(entries) == 2
    assert explicit == {"Model wrong": 1, "UI confusing": 2, "Feature request": 0}
    summary = summarize_entries(entries, explicit_triage=explicit)
    assert summary.verdict_yes == 1
    assert summary.top3_saved == 1
    assert summary.clicked_311 == 1
    assert summary.triage_counts["UI confusing"] == 2
