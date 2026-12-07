"""Verify official Philly311 link-out config, non-filing URL behavior, and portal labels."""

from io import BytesIO
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.classify import TEXT_MODEL_VERSION, Classifier, text_evaluation_note
from app.config import Settings
from app.main import create_app, get_classifier
from app.routing import PORTAL_CATEGORY_NAMES, official_report_url, resident_routes


def test_official_311_form_url_config_is_https_and_rejects_http():
    settings = Settings()
    assert settings.official_311_form_url.startswith("https://")
    assert urlsplit(settings.official_311_form_url).hostname == "iframe.publicstuff.com"

    with pytest.raises(ValueError, match="HTTPS"):
        Settings(official_311_form_url="http://iframe.publicstuff.com/#?client_id=242")


def test_all_eight_routes_have_verified_portal_labels_and_what_happens_next():
    routes = resident_routes()
    assert set(routes) == set(PORTAL_CATEGORY_NAMES)
    for category_id, route in routes.items():
        assert route.portal_category == PORTAL_CATEGORY_NAMES[category_id]
        assert route.what_happens_next
        assert route.source_url.startswith("https://www.phila.gov/")


def test_classify_returns_verified_report_url_and_portal_category(monkeypatch):
    monkeypatch.setattr("app.main.load_classifier", lambda settings: None)
    settings = Settings()
    application = create_app(settings)
    application.dependency_overrides[get_classifier] = lambda: Classifier(
        lambda _image: [("abandoned_vehicle", 0.88), ("pothole", 0.08), ("sidewalk", 0.04)],
        "test note",
        30,
    )

    buf = BytesIO()
    Image.new("RGB", (32, 32), "grey").save(buf, "JPEG")
    with TestClient(application) as client:
        response = client.post(
            "/classify",
            files={"photo": ("demo.jpg", buf.getvalue(), "image/jpeg")},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["report_url"] == official_report_url(settings.official_311_form_url)
    assert urlsplit(payload["report_url"]).hostname == "iframe.publicstuff.com"
    assert payload["portal_category"] == "Abandoned Automobile"
    assert payload["predictions"][0]["portal_category"] == "Abandoned Automobile"
    assert payload["predictions"][1]["portal_category"] == "Pothole Repair"


def test_text_classification_returns_text_match_mode_and_omits_user_text_from_logs(
    monkeypatch, caplog
):
    monkeypatch.setattr("app.main.load_classifier", lambda settings: None)
    settings = Settings()
    note, count = text_evaluation_note(settings.text_eval_receipt)
    assert count == 20 and "100.0%" in note

    application = create_app(settings)
    application.dependency_overrides[get_classifier] = lambda: Classifier(
        lambda _image: [],
        "photo note",
        30,
        rank_text=lambda _desc: [
            ("missed_trash", 0.71),
            ("illegal_dumping", 0.21),
            ("vacant_lot", 0.08),
        ],
        text_eval_note=note,
        text_eval_n=count,
    )

    secret_description = "Trash pickup skipped outside 1900 Woodland Ave apartment 2B"
    with TestClient(application) as client, caplog.at_level("INFO", logger="app.classify"):
        response = client.post(
            "/classify/text",
            json={"description": secret_description, "lat": 39.94, "lon": -75.21},
        )
        rejected = client.post("/classify/text", json={"description": "  "})
        bad_coords = client.post(
            "/classify/text",
            json={"description": "Broken streetlight", "lat": 91.0, "lon": -75.2},
        )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    data = response.json()
    assert data["match_mode"] == "text"
    assert data["top_category"] == "missed_trash"
    assert data["portal_category"] == "Rubbish Collection"
    assert data["model_version"] == TEXT_MODEL_VERSION
    assert data["eval_n"] == 20
    assert data["photo_id"] is None
    assert data["requires_confirmation"] is True
    assert data["report_url"] == official_report_url(settings.official_311_form_url)
    assert secret_description not in caplog.text
    assert rejected.status_code == 422 and rejected.json()["code"] == "INVALID_DESCRIPTION"
    assert bad_coords.status_code == 422 and bad_coords.json()["code"] == "INVALID_LOCATION"
