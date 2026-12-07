"""Unit tests for Stage 12 weekly refresh receipt rendering and live deploy helpers."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from record_refresh import main as record_refresh_main  # noqa: E402
from verify_live_deploy import summarize_durations, validate_cors_origin  # noqa: E402


def test_record_refresh_writes_expected_receipt_markdown(tmp_path):
    receipt_path = tmp_path / "ingest-311-9.json"
    medians_path = tmp_path / "median-table.json"
    out_path = tmp_path / "refresh-2026-12-06.md"

    receipt_path.write_text(
        json.dumps(
            {
                "run_id": 9,
                "mode": "refresh",
                "source": "https://phl.carto.com/api/v2/sql",
                "wall_seconds": 14.25,
                "plan": {
                    "source": {
                        "latest_created": "2026-12-05T18:00:00Z",
                        "latest_updated": "2026-12-05T19:00:00Z",
                    }
                },
                "totals": {
                    "rows_fetched": 1200,
                    "rows_inserted": 340,
                    "rows_updated": 115,
                    "rows_unchanged": 45,
                    "rows_skipped_info_requests": 700,
                    "rows_failed": 0,
                },
                "database_scope": {"rows_in_scope": 426601},
            }
        ),
        encoding="utf-8",
    )
    medians_path.write_text(
        json.dumps({"groups": [{"id": 1}, {"id": 2}], "sparse_groups": [{"id": 3}]}),
        encoding="utf-8",
    )

    rc = record_refresh_main(
        [
            "--receipt",
            str(receipt_path),
            "--medians",
            str(medians_path),
            "--date",
            "2026-12-06",
            "--output",
            str(out_path),
        ]
    )
    assert rc == 0
    md = out_path.read_text(encoding="utf-8")
    assert "# Weekly 311 refresh receipt — 2026-12-06" in md
    assert "Rows added (`rows_inserted`): `340`" in md
    assert "Rows skipped / unchanged (`rows_unchanged`): `45`" in md
    assert "Ingest errors (`rows_failed`): `0`" in md
    assert "2026-12-05T18:00:00Z" in md
    assert "Verified `2` eligible `(category, ZIP)` cohorts" in md


def test_verify_live_deploy_duration_percentiles_and_cors_validation():
    stats = summarize_durations([10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0])
    assert stats == {"n": 10, "p50_ms": 55.0, "p95_ms": 100.0}

    with pytest.raises(ValueError):
        summarize_durations([])

    assert validate_cors_origin(
        "https://fixmyblock-philly.vercel.app", "https://fixmyblock-philly.vercel.app/"
    )
    assert not validate_cors_origin("*", "https://fixmyblock-philly.vercel.app")
    assert not validate_cors_origin(None, "https://fixmyblock-philly.vercel.app")
    assert not validate_cors_origin(
        "https://evil.example.com", "https://fixmyblock-philly.vercel.app"
    )
