"""Validate the private provenance manifest for the Stage 4 public-photo baseline."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from .categories import PHOTO_CATEGORIES
from .photo_manifest import PHOTO_EXTENSIONS, SCENE_ID, csv_records

PUBLIC_FIELDS = (
    "photo_id",
    "filename",
    "category",
    "review_status",
    "pool",
    "source_collection",
    "source_page",
    "source_asset_id",
    "source_author",
    "licence_id",
    "licence_url",
    "licence_checked_at",
    "group_id",
    "evidence",
    "privacy_review",
    "sha256",
    "exclusion_reason",
)
PHOTO_ID = re.compile(r"PUB-[0-9]{3,}")
SHA256 = re.compile(r"[0-9a-f]{64}")
POOLS = ("baseline", "challenge", "dev", "demo")
STATUSES = ("candidate", "accepted", "excluded")
SOURCES = ("wikimedia_commons", "open_images_v7", "coco")
LICENCE_PATHS = {
    "CC0-1.0": "/publicdomain/zero/1.0/",
    "PDM-1.0": "/publicdomain/mark/1.0/",
    **{
        f"CC-{family.upper()}-{version}": f"/licenses/{family}/{version}/"
        for family in ("by", "by-sa")
        for version in ("1.0", "2.0", "2.5", "3.0", "4.0")
    },
}


def _https_url(value: str):
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or any(char.isspace() or char == "\\" for char in value)
    ):
        raise ValueError("Use an absolute HTTPS source and licence URL.")
    return url


def _validate_accepted(row: dict[str, str]) -> None:
    pool, category, collection = row["pool"], row["category"], row["source_collection"]
    if pool not in POOLS or category not in (
        {"unsupported"} if pool == "challenge" else PHOTO_CATEGORIES
    ):
        raise ValueError(
            "Use a supported category for baseline, dev, and demo, or a challenge control."
        )
    if collection not in SOURCES or (collection == "coco" and pool != "challenge"):
        raise ValueError(
            "Use a reviewed source collection. COCO is reserved for challenge controls."
        )
    if not all(row[field] for field in ("source_asset_id", "source_author", "evidence")):
        raise ValueError("Record the original asset ID, credit, and visible evidence.")
    source = _https_url(row["source_page"])
    if collection == "wikimedia_commons" and (
        source.hostname != "commons.wikimedia.org" or not source.path.startswith("/wiki/File:")
    ):
        raise ValueError("Record the individual Wikimedia Commons file page.")
    licence = _https_url(row["licence_url"])
    expected_path = LICENCE_PATHS.get(row["licence_id"])
    if licence.netloc != "creativecommons.org" or expected_path != licence.path:
        raise ValueError("The eligible licence ID must match its Creative Commons URL.")
    checked_at = row["licence_checked_at"]
    if date.fromisoformat(checked_at).isoformat() != checked_at:
        raise ValueError("licence_checked_at must use YYYY-MM-DD.")
    if not SCENE_ID.fullmatch(row["group_id"]) or not SHA256.fullmatch(row["sha256"]):
        raise ValueError("Provide an opaque scene group and the reviewed copy's SHA-256.")
    if row["privacy_review"] not in {"cleared", "redacted"}:
        raise ValueError("Finish and record the privacy review before acceptance.")
    if row["exclusion_reason"]:
        raise ValueError("An accepted photo must have an empty exclusion reason.")


def read_public_manifest(path: Path) -> list[dict[str, str]]:
    rows = []
    ids = set()
    digests = set()
    assets = set()
    scene_pools = {}
    for line, row in csv_records(path, PUBLIC_FIELDS):
        photo_id = row["photo_id"]
        filename = Path(row["filename"])
        status = row["review_status"]
        try:
            if not PHOTO_ID.fullmatch(photo_id) or photo_id in ids:
                raise ValueError("Use a unique PUB-001 style ID.")
            if row["filename"] or status == "accepted":
                if (
                    filename.name != row["filename"]
                    or filename.stem != photo_id
                    or filename.suffix.lower() not in PHOTO_EXTENSIONS
                ):
                    raise ValueError("Use a bare filename matching the photo ID.")
            if status not in STATUSES:
                raise ValueError("review_status must be candidate, accepted, or excluded.")
            if status == "excluded" and not row["exclusion_reason"]:
                raise ValueError("Record the reason for exclusion.")
            if status == "accepted":
                _validate_accepted(row)
                asset = (row["source_collection"], row["source_asset_id"])
                if row["sha256"] in digests or asset in assets:
                    raise ValueError("An accepted file or original asset is duplicated.")
                pool = scene_pools.setdefault(row["group_id"], row["pool"])
                if pool != row["pool"]:
                    raise ValueError("An accepted scene appears in more than one pool.")
                digests.add(row["sha256"])
                assets.add(asset)
        except ValueError as error:
            raise ValueError(f"{path.name} line {line}: {error}") from error
        ids.add(photo_id)
        rows.append(row)
    return rows


def summarize(rows: list[dict[str, str]]) -> dict:
    accepted = [row for row in rows if row["review_status"] == "accepted"]
    statuses = Counter(row["review_status"] for row in rows)
    return {
        "rows_by_status": {status: statuses[status] for status in STATUSES},
        "accepted_by_pool": {
            pool: {
                "photos": sum(row["pool"] == pool for row in accepted),
                "scenes": len({row["group_id"] for row in accepted if row["pool"] == pool}),
            }
            for pool in POOLS
        },
        "baseline_by_category": {
            category: sum(
                row["pool"] == "baseline" and row["category"] == category for row in accepted
            )
            for category in PHOTO_CATEGORIES
        },
    }


def verify_images(rows: list[dict[str, str]], directory: Path) -> None:
    if not directory.is_dir():
        raise ValueError("The directory of reviewed photo copies is missing.")
    for row in rows:
        if row["review_status"] != "accepted":
            continue
        image = directory / row["filename"]
        if image.is_symlink() or not image.is_file():
            raise ValueError(f"{row['photo_id']} is missing its own reviewed photo file.")
        with image.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if digest != row["sha256"]:
            raise ValueError(f"{row['photo_id']} differs from its reviewed SHA-256.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--images", type=Path, help="Verify the SHA-256 of every accepted file")
    args = parser.parse_args()
    try:
        rows = read_public_manifest(args.manifest)
        if args.images is not None:
            verify_images(rows, args.images)
        counts = summarize(rows)
        counts["image_hashes_verified"] = args.images is not None
        print(json.dumps(counts, indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
