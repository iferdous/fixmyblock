"""Verify photo handling, the measured model metadata, and classification limits."""

import json
from io import BytesIO
from threading import current_thread
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from starlette import formparsers

from app.classify import MODEL_VERSION, Classifier, evaluation_note
from app.config import Settings
from app.main import create_app, get_classifier

RANKED = [("pothole", 0.81), ("sidewalk", 0.14), ("streetlight", 0.03)]


@pytest.fixture
def photo_client(monkeypatch):
    monkeypatch.setattr("app.main.load_classifier", lambda settings: None)
    application = create_app(Settings())
    calls = []

    def rank(image):
        calls.append((image.size, dict(image.info), dict(image.getexif()), current_thread().name))
        return RANKED

    note, count = evaluation_note(Settings().eval_receipt)
    application.dependency_overrides[get_classifier] = lambda: Classifier(rank, note, count)
    with TestClient(application) as client:
        yield client, calls, application


def jpeg(size=(48, 32), exif=None):
    content = BytesIO()
    image = Image.new("RGB", size, "grey")
    options = {"exif": exif} if exif is not None else {}
    image.save(content, "JPEG", **options)
    return content.getvalue()


def upload(client, photo=None, *, content_type="image/jpeg", **kwargs):
    return client.post(
        "/classify",
        files={"photo": ("sensitive-name.jpg", jpeg() if photo is None else photo, content_type)},
        **kwargs,
    )


def test_classification_returns_three_reviewable_routes_and_logs_safely(photo_client, caplog):
    client, calls, _ = photo_client
    with caplog.at_level("INFO", logger="app.classify"):
        response = upload(client, data={"lat": "39.9187654321", "lon": "-75.2187654321"})
    assert response.status_code == 200
    result = response.json()
    assert [item["category"] for item in result["predictions"]] == [key for key, _ in RANKED]
    assert [item["rank"] for item in result["predictions"]] == [1, 2, 3]
    assert result["top_category"] == "pothole"
    assert result["service_name"] == "Street Defect"
    assert result["agency"] == "Department of Streets"
    assert result["requires_confirmation"] is True
    assert result["model_version"] == MODEL_VERSION
    assert result["eval_note"] == "Top-1 90.0% on the locked Commons test set (n=30)."
    assert result["eval_n"] == 30
    assert UUID(result["photo_id"]).version == 4
    assert response.headers["Cache-Control"] == "no-store"
    assert "worker thread" in calls[0][3]
    assert "scores=" in caplog.text and "latency_ms=" in caplog.text
    for private in ("sensitive-name.jpg", "39.9187654321", "-75.2187654321"):
        assert private not in caplog.text and private not in response.text


def test_jpeg_orientation_is_applied_and_gps_and_metadata_are_removed(photo_client, monkeypatch):
    client, calls, _ = photo_client
    exif = Image.Exif()
    exif[274] = 6
    exif[34853] = {1: "N", 2: (39.0, 55.0, 0.0), 3: "W", 4: (75.0, 10.0, 0.0)}
    raw = jpeg((1500, 600), exif)
    with Image.open(BytesIO(raw)) as original:
        assert original.getexif().get_ifd(34853)[1] == "N"
    raw += bytes(2 * 1024 * 1024)

    def unexpected_disk_write(_):
        raise AssertionError("An unstripped photo was written to a disk-backed spool.")

    monkeypatch.setattr(formparsers.SpooledTemporaryFile, "rollover", unexpected_disk_write)
    assert upload(client, raw).status_code == 200
    assert calls[0][:3] == ((410, 1024), {}, {})


def test_png_is_supported_and_its_text_metadata_is_removed(photo_client):
    client, calls, _ = photo_client
    raw = BytesIO()
    metadata = PngInfo()
    metadata.add_text("Comment", "private details")
    Image.new("RGBA", (64, 32)).save(raw, "PNG", pnginfo=metadata)
    response = upload(client, raw.getvalue(), content_type="image/png")
    assert response.status_code == 200
    assert calls[0][:3] == ((64, 32), {}, {})
    assert "private details" not in response.text


@pytest.mark.parametrize(
    ("image", "media_type", "status", "code"),
    [
        (b"plain text", "text/plain", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (b"GIF89a", "image/jpeg", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (b"\xff\xd8\xffcorrupt", "image/jpeg", 422, "INVALID_IMAGE"),
        (b"x" * (10 * 1024 * 1024 + 1), "image/jpeg", 413, "PAYLOAD_TOO_LARGE"),
        (jpeg((4001, 20)), "image/jpeg", 413, "IMAGE_TOO_LARGE"),
    ],
)
def test_rejects_unsupported_undecodable_or_oversized_uploads(
    photo_client, image, media_type, status, code
):
    client, calls, _ = photo_client
    response = upload(client, image, content_type=media_type)
    assert response.status_code == status
    assert set(response.json()) == {"detail", "code"}
    assert response.json()["code"] == code
    assert not calls


def test_body_limit_applies_without_content_length(photo_client):
    client, calls, _ = photo_client
    prefix = (
        b'--test\r\nContent-Disposition: form-data; name="photo"; filename="x"\r\n'
        b"Content-Type: image/jpeg\r\n\r\n"
    )
    response = client.post(
        "/classify",
        headers={"Content-Type": "multipart/form-data; boundary=test"},
        content=iter((prefix, b"a" * (11 * 1024 * 1024))),
    )
    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert response.json()["code"] == "PAYLOAD_TOO_LARGE"
    assert not calls


def test_rejects_missing_photo_and_invalid_location(photo_client):
    client, calls, _ = photo_client
    response = client.post("/classify", files={"lat": (None, "42")})
    assert response.status_code == 422
    assert response.json()["code"] == "MISSING_PHOTO"
    response = upload(client, data={"lat": "nan"})
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_LOCATION"
    assert not calls


def test_31st_classification_is_rate_limited(photo_client):
    client, calls, _ = photo_client
    for _ in range(30):
        assert upload(client).status_code == 200
    response = upload(client)
    assert response.status_code == 429
    assert response.json()["code"] == "RATE_LIMITED"
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert len(calls) == 30


def test_missing_route_returns_clear_error(photo_client):
    client, _, application = photo_client
    del application.state.routes["pothole"]
    response = upload(client)
    assert response.status_code == 500
    assert response.json()["code"] == "MISSING_ROUTE"


def test_receipt_only_reports_accuracy_for_the_pinned_release(tmp_path):
    path = tmp_path / "receipt.json"
    assert evaluation_note(path)[1] is None
    source = json.loads(Settings().eval_receipt.read_text())
    source["checkpoint"]["sha256"] = "wrong"
    path.write_text(json.dumps(source))
    assert evaluation_note(path)[1] is None
