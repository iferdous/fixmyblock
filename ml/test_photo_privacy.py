"""Exercise field-photo privacy checks with synthetic pixels and metadata."""

from pathlib import Path

import pytest
from PIL import Image, TiffImagePlugin

from ml.photo_privacy import checked_jpeg, prepare_photo


def tagged_photo(path: Path) -> None:
    exif = Image.Exif()
    exif[274] = 6
    coord = tuple(TiffImagePlugin.IFDRational(number) for number in (40, 0, 0))
    exif[34853] = {1: "N", 2: coord}
    Image.new("RGB", (100, 80), "white").save(
        path, exif=exif, xmp=b"<fixture>discard</fixture>", comment=b"private fixture"
    )


def test_prepare_orients_photo_masks_pixels_and_removes_gps_xmp_comment(tmp_path):
    raw = tmp_path / "phone.jpg"
    clean = tmp_path / "FMB-001.jpg"
    tagged_photo(raw)
    with pytest.raises(ValueError, match="contains metadata"):
        checked_jpeg(raw)
    digest = prepare_photo(raw, clean, [[10, 10, 48, 48]])
    assert digest == checked_jpeg(clean)
    with Image.open(clean) as image:
        assert image.size == (80, 100)
        assert image.getpixel((32, 32)) == (0, 0, 0)
        assert image.getpixel((70, 70)) == (255, 255, 255)
        assert not image.getexif()
        assert [tag for tag, _ in image.applist] == ["APP0"]

    with pytest.raises(FileExistsError):
        prepare_photo(raw, clean, [])
    assert checked_jpeg(clean) == digest


def test_invalid_mask_leaves_no_published_copy_and_marker_checks_reject_appended_data(tmp_path):
    raw = tmp_path / "phone.jpg"
    clean = tmp_path / "FMB-001.jpg"
    tagged_photo(raw)
    with pytest.raises(ValueError, match="outside"):
        prepare_photo(raw, clean, [[1, 1, 120, 120]])
    assert not clean.exists()
    prepare_photo(raw, clean, [])
    with clean.open("ab") as output:
        output.write(b"trailing fixture")
    with pytest.raises(ValueError, match="trailing content"):
        checked_jpeg(clean)
