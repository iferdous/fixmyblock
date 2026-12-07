"""Validate the blank templates and the private photo manifest contract."""

import csv
from pathlib import Path

import pytest

from ml.photo_manifest import LABEL_FIELDS, SCENE_FIELDS, read_labels, read_scene_groups

DIRECTORY = Path(__file__).resolve().parent


def write_csv(path: Path, fields: tuple[str, ...], rows) -> Path:
    with path.open("w", newline="", encoding="utf-8-sig") as dest:
        writer = csv.DictWriter(dest, fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def row(**changes) -> dict[str, str]:
    return {
        "photo_id": "FMB-001",
        "filename": "FMB-001.jpg",
        "category": "pothole",
        "photographer": "P01",
        "location_zip": "19143",
        "location_block": "Woodland Ave, 1900 block",
        "date_taken": "2026-12-04",
        "ambiguous": "no",
        "notes": "Synthetic manifest entry used for validation.",
        "blur_needed": "no",
        "exif_stripped": "yes",
        "split": "",
    } | changes


def test_blank_templates_have_the_exact_columns():
    for name, fields in (
        ("labelling_template.csv", LABEL_FIELDS),
        ("scene_groups_template.csv", SCENE_FIELDS),
    ):
        with (DIRECTORY / name).open(newline="", encoding="utf-8") as source:
            assert list(csv.reader(source)) == [list(fields)]


def test_valid_manifest_accepts_a_bom_and_blank_unknown_location(tmp_path):
    first = row(location_zip="", location_block="", date_taken="")
    path = write_csv(tmp_path / "labels.csv", LABEL_FIELDS, [first])
    assert read_labels(path) == [first]


def test_unresolved_ambiguous_row_can_be_kept_privately(tmp_path):
    ambiguous = row(category="", ambiguous="yes", blur_needed="yes", exif_stripped="no")
    path = write_csv(tmp_path / "labels.csv", LABEL_FIELDS, [ambiguous])
    assert read_labels(path) == [ambiguous]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"category": "missed_trash"}, "frozen photo taxonomy"),
        ({"category": "sidewalk-ish"}, "frozen photo taxonomy"),
        ({"category": ""}, "frozen photo taxonomy"),
        ({"filename": "../FMB-001.jpg"}, "bare image filename"),
        ({"filename": "FMB-002.png"}, "bare image filename"),
        ({"photographer": "Contact Name"}, "contributor alias"),
        ({"location_zip": "1914"}, "five digits"),
        ({"location_block": "1201 Woodland Ave, 1200 block"}, "street name and block"),
        ({"date_taken": "20261204"}, "YYYY-MM-DD"),
        ({"ambiguous": "maybe"}, "ambiguous must be yes or no"),
        ({"blur_needed": "yes"}, "pending privacy work"),
        ({"exif_stripped": "no"}, "pending privacy work"),
        ({"split": "test"}, "Leave split empty"),
    ],
)
def test_rejects_invalid_label_rows(tmp_path, change, reason):
    path = write_csv(tmp_path / "labels.csv", LABEL_FIELDS, [row(**change)])
    with pytest.raises(ValueError, match=reason):
        read_labels(path)


def test_rejects_duplicate_photo_ids(tmp_path):
    path = write_csv(tmp_path / "labels.csv", LABEL_FIELDS, [row(), row()])
    with pytest.raises(ValueError, match="duplicate photo_id"):
        read_labels(path)


def test_rejects_changed_header(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("photo_id,category\nFMB-001,pothole\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columns in order"):
        read_labels(path)


def test_scene_manifest_requires_exact_id_coverage(tmp_path):
    path = tmp_path / "groups.csv"
    entry = {"photo_id": "FMB-001", "group_id": "scene-001"}
    write_csv(path, SCENE_FIELDS, [entry])
    assert read_scene_groups(path, {"FMB-001"}) == {"FMB-001": "scene-001"}
    with pytest.raises(ValueError, match="missing scene groups"):
        read_scene_groups(path, {"FMB-001", "FMB-002"})
    with pytest.raises(ValueError, match="unknown or duplicate"):
        read_scene_groups(path, {"FMB-002"})

    write_csv(path, SCENE_FIELDS, [entry, entry])
    with pytest.raises(ValueError, match="unknown or duplicate"):
        read_scene_groups(path, {"FMB-001"})

    write_csv(path, SCENE_FIELDS, [entry | {"group_id": "Woodland Ave"}])
    with pytest.raises(ValueError, match="opaque"):
        read_scene_groups(path, {"FMB-001"})
