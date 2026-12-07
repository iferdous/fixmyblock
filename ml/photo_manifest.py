"""Read the private supervised-photo manifest and its independent scene keys."""

import csv
import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from .categories import PHOTO_CATEGORIES

LABEL_FIELDS = (
    "photo_id",
    "filename",
    "category",
    "photographer",
    "location_zip",
    "location_block",
    "date_taken",
    "ambiguous",
    "notes",
    "blur_needed",
    "exif_stripped",
    "split",
)
SCENE_FIELDS = ("photo_id", "group_id")
PHOTO_ID = re.compile(r"FMB-[0-9]{3,}")
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
CONTRIBUTOR_ALIAS = re.compile(r"[^\W\d_][\w’'-]*")
BLOCK_LABEL = re.compile(r"[^,\r\n]+, [0-9]{1,5} block")
SCENE_ID = re.compile(r"scene-[0-9]{3,}")


def csv_records(path: Path, fields: tuple[str, ...]) -> Iterator[tuple[int, dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if tuple(reader.fieldnames or ()) != fields:
            raise ValueError(f"{path.name} must have these columns in order: {', '.join(fields)}.")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(
                    f"{path.name} line {reader.line_num} has the wrong number of fields."
                )
            yield reader.line_num, {key: value.strip() for key, value in row.items()}


def _validate_label(row: dict[str, str]) -> None:
    photo_id = row["photo_id"]
    if not PHOTO_ID.fullmatch(photo_id):
        raise ValueError("photo_id must use the FMB-001 format.")
    filename = Path(row["filename"])
    if (
        filename.name != row["filename"]
        or filename.stem != photo_id
        or filename.suffix.lower() not in PHOTO_EXTENSIONS
    ):
        raise ValueError("filename must be a bare image filename matching photo_id.")

    for flag in ("ambiguous", "blur_needed", "exif_stripped"):
        if row[flag] not in {"yes", "no"}:
            raise ValueError(f"{flag} must be yes or no.")
    ambiguous = row["ambiguous"] == "yes"
    if row["category"] not in PHOTO_CATEGORIES and (row["category"] or not ambiguous):
        raise ValueError("Use a category ID in the frozen photo taxonomy.")
    if row["split"]:
        raise ValueError("Leave split empty in the input manifest.")

    if row["photographer"] and not CONTRIBUTOR_ALIAS.fullmatch(row["photographer"]):
        raise ValueError("Use a first name or opaque contributor alias.")
    if row["location_zip"] and not re.fullmatch(r"[0-9]{5}", row["location_zip"]):
        raise ValueError("location_zip must be five digits.")
    block = row["location_block"]
    if block and (not BLOCK_LABEL.fullmatch(block) or re.match(r"[0-9]+\s", block)):
        raise ValueError("Use a street name and block label, such as 'Woodland Ave, 1900 block'.")
    if row["date_taken"]:
        try:
            value = date.fromisoformat(row["date_taken"])
            if value.isoformat() != row["date_taken"]:
                raise ValueError
        except ValueError as error:
            raise ValueError("date_taken must use YYYY-MM-DD.") from error

    if not ambiguous and (row["blur_needed"] != "no" or row["exif_stripped"] != "yes"):
        raise ValueError("Resolve pending privacy work before including this photo in a split.")


def read_labels(path: Path) -> list[dict[str, str]]:
    labels = []
    ids = set()
    for line, row in csv_records(path, LABEL_FIELDS):
        try:
            _validate_label(row)
        except ValueError as error:
            raise ValueError(f"{path.name} line {line}: {error}") from error
        if row["photo_id"] in ids:
            raise ValueError(f"{path.name} line {line}: duplicate photo_id.")
        ids.add(row["photo_id"])
        labels.append(row)
    return labels


def read_scene_groups(path: Path, photo_ids: set[str]) -> dict[str, str]:
    groups = {}
    for line, row in csv_records(path, SCENE_FIELDS):
        photo_id = row["photo_id"]
        if photo_id not in photo_ids or photo_id in groups:
            raise ValueError(f"{path.name} line {line}: unknown or duplicate photo_id.")
        if not SCENE_ID.fullmatch(row["group_id"]):
            raise ValueError(f"{path.name} line {line}: use an opaque scene-001 style group ID.")
        groups[photo_id] = row["group_id"]
    if missing := photo_ids - groups.keys():
        raise ValueError(f"{path.name} is missing scene groups for {len(missing)} photos.")
    return groups
