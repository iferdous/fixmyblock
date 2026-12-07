"""Tests for Stage 11 pilot privacy logging, feedback endpoint, and report template."""

import io
import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.classify import Classifier
from app.config import Settings
from app.main import create_app, get_database
from tests.test_api import StubDatabase

ROOT = Path(__file__).resolve().parents[2]


def _sample_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(120, 90, 80)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def pilot_client(monkeypatch, tmp_path):
    log_path = tmp_path / "stage11.pilot.jsonl"
    ranked = [("pothole", 0.71), ("sidewalk", 0.19), ("illegal_dumping", 0.10)]
    classifier = Classifier(
        lambda image: ranked,
        "test photo note",
        30,
        lambda text: ranked,
        "test text note",
        30,
    )
    monkeypatch.setattr("app.main.load_classifier", lambda settings: classifier)
    application = create_app(Settings(database_url=None, pilot_log_path=log_path))
    application.dependency_overrides[get_database] = lambda: StubDatabase(None)
    with TestClient(application) as api:
        yield api, log_path


def test_classify_logs_omit_filename_coordinates_and_raw_text(pilot_client, caplog):
    api, _log_path = pilot_client
    caplog.set_level(logging.INFO)

    photo_res = api.post(
        "/classify",
        files={"photo": ("secret-street-photo-2026.jpg", _sample_jpeg_bytes(), "image/jpeg")},
        data={"lat": "39.9526", "lon": "-75.1652"},
    )
    assert photo_res.status_code == 200

    text_res = api.post(
        "/classify/text",
        json={
            "description": "Large pothole at 1234 Broad St reported by Alice Smith",
            "lat": 39.9526,
            "lon": -75.1652,
        },
    )
    assert text_res.status_code == 200

    info_logs = "\n".join(rec.getMessage() for rec in caplog.records if rec.levelno >= logging.INFO)
    assert "mode=photo" in info_logs
    assert "mode=text" in info_logs
    assert "category=pothole" in info_logs
    assert "scores=" in info_logs
    assert "version=" in info_logs
    assert "latency_ms=" in info_logs

    for forbidden in (
        "secret-street-photo",
        "1234 Broad St",
        "Alice Smith",
        "39.9526",
        "-75.1652",
    ):
        assert forbidden not in info_logs


def test_pilot_feedback_validates_anonymous_ids_and_persists_jsonl(pilot_client, caplog):
    api, log_path = pilot_client
    caplog.set_level(logging.INFO)

    resp = api.post(
        "/pilot/feedback",
        json={
            "participant_id": "P04",
            "source_mode": "upload",
            "top_category": "pothole",
            "selected_category": "sidewalk",
            "verdict": "no",
            "clicked_311": True,
            "note": "Looks like sunken curb near alley",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["recorded"] is True
    assert body["persisted"] is True
    assert body["top3_saved"] is True

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["participant_id"] == "P04"
    assert entry["top3_saved"] is True
    assert entry["clicked_311"] is True

    info_logs = "\n".join(rec.getMessage() for rec in caplog.records if rec.levelno >= logging.INFO)
    assert "Pilot feedback" in info_logs
    assert "P04" not in info_logs
    assert "sunken curb" not in info_logs


@pytest.mark.parametrize("bad_id", ["Ismam", "p01", "P00", "P21", "user-1"])
def test_pilot_feedback_rejects_non_anonymous_participant_ids(pilot_client, bad_id):
    api, _log_path = pilot_client
    resp = api.post(
        "/pilot/feedback",
        json={
            "participant_id": bad_id,
            "source_mode": "demo",
            "top_category": "pothole",
            "selected_category": "pothole",
            "verdict": "yes",
        },
    )
    assert resp.status_code == 422


def test_pilot_feedback_rejects_unknown_categories_and_handles_no_log_path(monkeypatch):
    monkeypatch.setattr("app.main.load_classifier", lambda settings: None)
    with TestClient(create_app(Settings(database_url=None, pilot_log_path=None))) as api:
        ok = api.post(
            "/pilot/feedback",
            json={
                "source_mode": "demo",
                "top_category": "pothole",
                "selected_category": "pothole",
                "verdict": "yes",
            },
        )
        assert ok.status_code == 200
        assert ok.json()["persisted"] is False

        bad = api.post(
            "/pilot/feedback",
            json={
                "source_mode": "demo",
                "top_category": "unknown_category",
                "selected_category": "pothole",
                "verdict": "yes",
            },
        )
        assert bad.status_code == 422


def test_pilot_report_template_has_all_required_sections():
    template = (ROOT / "docs/pilot/report-template.md").read_text(encoding="utf-8")
    for heading in (
        "## Users",
        "## Correct routing",
        "## Click-through",
        "## Feedback triage",
        "## What changed",
        "## What did not happen",
        "## Volunteered photos",
    ):
        assert heading in template
