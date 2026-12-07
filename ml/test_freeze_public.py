"""Prove the hosted cohort freezer preserves accepted reviews and detects drift."""

import hashlib

import pytest
from PIL import Image

from ml.categories import PHOTO_CATEGORIES
from ml.freeze_public import freeze, redact_copy


class FixtureSource:
    def metadata(self, ids):
        return [
            {
                "pageid": number,
                "title": f"File:Synthetic_{number}.jpg",
                "imageinfo": [
                    {
                        "url": f"https://upload.wikimedia.org/{number}.jpg",
                        "descriptionurl": f"https://commons.wikimedia.org/wiki/File:Synthetic_{number}.jpg",
                        "sha1": "example",
                        "mime": "image/jpeg",
                        "size": 1000,
                        "width": 500,
                        "height": 400,
                        "extmetadata": {
                            "Licence": {},
                            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                            "Artist": {"value": "Fixture author"},
                        },
                    }
                ],
            }
            for number in ids
        ]

    def photo(self, url, destination):
        payload = url.encode()
        destination.write_bytes(payload)
        return hashlib.sha256(payload).hexdigest()


@pytest.fixture
def review():
    return {
        "accepted": [
            {
                "category": category,
                "photo_id": f"PUB-{index:03}",
                "source_asset_id": str(index),
                "licence_id": "CC-BY-4.0",
                "sha256": hashlib.sha256(
                    f"https://upload.wikimedia.org/{index}.jpg".encode()
                ).hexdigest(),
                "evidence": "Synthetic reviewer evidence",
            }
            for index, category in enumerate(
                [key for key in PHOTO_CATEGORIES for _ in range(9)] + ["unsupported"], 1
            )
        ],
        "excluded": {"PUB-999": "ambiguous"},
    }


def test_freeze_writes_approved_cohort_and_records_exclusions(tmp_path, review):
    final = freeze(FixtureSource(), review, tmp_path)
    assert len(final) == 56
    assert len(list((tmp_path / "images").iterdir())) == 55
    assert final[-2]["pool"] == "challenge"
    assert final[-1]["exclusion_reason"] == "ambiguous"
    assert final[0]["licence_id"] == "CC-BY-4.0"


def test_freeze_can_use_exact_reviewed_copies_without_redownloading(tmp_path, review, monkeypatch):
    source = FixtureSource()
    copies = tmp_path / "copies"
    copies.mkdir()
    for entry in review["accepted"]:
        photo_id, asset = entry["photo_id"], entry["source_asset_id"]
        source.photo(f"https://upload.wikimedia.org/{asset}.jpg", copies / f"{photo_id}.jpg")

    def unexpected_fetch(*_args):
        raise AssertionError("The already-reviewed copies should be used directly.")

    monkeypatch.setattr(source, "photo", unexpected_fetch)
    rows = freeze(source, review, tmp_path / "frozen", copies=copies)
    assert rows[0]["sha256"] == review["accepted"][0]["sha256"]
    assert len(rows) == 56


@pytest.mark.parametrize(
    "change, match",
    [
        ({"sha256": "wrong"}, "source image changed"),
        ({"licence_id": "CC-BY-SA-4.0"}, "reviewed licence"),
    ],
)
def test_freeze_rejects_changed_source(tmp_path, review, change, match):
    review["accepted"][0].update(change)
    with pytest.raises(ValueError, match=match):
        freeze(FixtureSource(), review, tmp_path)


def test_redaction_replaces_reviewed_pixels_and_changes_the_file_hash(tmp_path):
    path = tmp_path / "fixture.jpg"
    Image.new("RGB", (128, 128), "white").save(path)
    original = hashlib.sha256(path.read_bytes()).hexdigest()
    digest = redact_copy(path, [[10, 10, 90, 90]])
    assert digest != original
    with Image.open(path) as photo:
        assert photo.getpixel((50, 50)) == (0, 0, 0)
        assert photo.getpixel((110, 110)) == (255, 255, 255)
    with pytest.raises(ValueError, match="outside"):
        redact_copy(path, [[0, 0, 150, 100]])
