"""Exercise candidate collection with synthetic media and metadata."""

from io import BytesIO

import httpx
import pytest
from PIL import Image

from ml.commons_photos import Commons, candidate


@pytest.mark.parametrize("host", ["upload.wikimedia.org", "thumb.wikimedia.org"])
def test_single_frame_jpeg_is_normalized_and_keeps_no_exif(tmp_path, monkeypatch, host):
    monkeypatch.setattr("ml.commons_photos.time.sleep", lambda _: None)
    raw = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (80, 40), "red").save(raw, format="JPEG", exif=exif)
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=raw.getvalue()))
    ) as client:
        provider = Commons(client)
        output = tmp_path / "copy.jpg"
        url = f"https://{host}/test.jpg"
        assert provider.photo(url, output) == provider.photo(url, tmp_path / "replay.jpg")
        with Image.open(output) as result:
            assert result.size == (40, 80)
            assert not result.getexif()
        with pytest.raises(ValueError, match="Unexpected Wikimedia media host"):
            provider.photo("https://example.org/test.jpg", output)


def test_candidate_requires_per_file_licence_and_credit():
    page = {
        "title": "File:Synthetic candidate.jpg",
        "pageid": 42,
        "imageinfo": [
            {
                "extmetadata": {
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
                    "Artist": {"value": "<b>Fixture author</b>"},
                },
                "url": "https://upload.wikimedia.org/test.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Synthetic_candidate.jpg",
                "sha1": "synthetic",
                "height": 400,
                "width": 500,
                "mime": "image/jpeg",
                "size": 1000,
            }
        ],
    }
    assert candidate(page, "pothole")["licence_id"] == "CC-BY-SA-4.0"
    assert candidate(page, "pothole")["source_author"] == "Fixture author"
    page["imageinfo"][0]["extmetadata"]["Restrictions"] = {"value": "Known restriction"}
    assert candidate(page, "pothole") is None
