"""Rebuild a reviewed Commons subset off-Mac and verify it against the reviewed copies."""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from PIL import Image

from .categories import PHOTO_CATEGORIES
from .commons_photos import AGENT, Commons, _write_csv, candidate
from .photo_privacy import mask_regions
from .public_manifest import PHOTO_ID, PUBLIC_FIELDS, read_public_manifest, verify_images


def redact_copy(path: Path, boxes: list[list[int]]) -> str:
    with Image.open(path) as source:
        photo = source.convert("RGB")
    mask_regions(photo, boxes)
    photo.save(path, format="JPEG", quality=92)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(
    source: Commons, review: dict, output: Path, *, copies: Path | None = None, study: bool = False
) -> list[dict]:
    accepted = review["accepted"]
    reasons = review.get("excluded", {})
    if not isinstance(accepted, list) or not (30 if study else 50) <= len(accepted) <= 125:
        raise ValueError("Provide a reviewed baseline and optional controls.")
    ids = [entry["photo_id"] for entry in accepted] + list(reasons)
    if len(ids) != len(set(ids)) or any(not PHOTO_ID.fullmatch(item) for item in ids):
        raise ValueError("Every reviewed photo ID must be unique.")
    assets = [int(entry["source_asset_id"]) for entry in accepted]
    if len(assets) != len(set(assets)) or any(asset < 1 for asset in assets):
        raise ValueError("Every accepted source asset must be unique.")
    valid_categories = {*PHOTO_CATEGORIES, "unsupported"}
    counts = Counter(entry["category"] for entry in accepted)
    positives = len(accepted) - counts["unsupported"]
    if study:
        if counts.keys() - valid_categories or any(counts[key] < 5 for key in PHOTO_CATEGORIES):
            raise ValueError("The independent study needs five eligible scenes per category.")
    elif (
        not 50 <= positives <= 100
        or any(not 6 <= counts[key] <= 12 for key in PHOTO_CATEGORIES)
        or counts.keys() - valid_categories
    ):
        raise ValueError("The reviewed baseline needs 50–100 photos and 6–12 per category.")

    images = output / "images"
    images.mkdir(parents=True)
    pages = {str(page["pageid"]): page for page in source.metadata(assets)}
    reviewed_at = datetime.now(ZoneInfo("America/Chicago")).date().isoformat()
    rows = []
    private_provenance = []
    for index, entry in enumerate(sorted(accepted, key=lambda item: item["photo_id"]), 1):
        photo_id = entry["photo_id"]
        page = pages.get(str(entry["source_asset_id"]), {})
        item = candidate(page, entry["category"])
        if item is None or item["licence_id"] != entry["licence_id"]:
            raise ValueError(f"{photo_id} no longer has its reviewed licence or source record.")
        filename = f"{photo_id}.jpg"
        image = images / filename
        if copies is None:
            media_url = (
                item["original_url"] if entry.get("original_download") else item["media_url"]
            )
            digest = source.photo(media_url, image)
        else:
            reviewed = copies / filename
            if reviewed.is_symlink() or not reviewed.is_file():
                raise ValueError(f"{photo_id} is missing from the reviewed copies.")
            shutil.copyfile(reviewed, image)
            with image.open("rb") as copied:
                digest = hashlib.file_digest(copied, "sha256").hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"{photo_id} source image changed since review.")
        redactions = entry.get("redactions", [])
        if redactions:
            digest = redact_copy(images / filename, redactions)
        pool = "challenge" if entry["category"] == "unsupported" else "baseline"
        rows.append(
            item
            | {
                "photo_id": photo_id,
                "filename": filename,
                "pool": pool,
                "review_status": "accepted",
                "licence_checked_at": reviewed_at,
                "group_id": f"scene-{index:03}",
                "privacy_review": "redacted" if redactions else "cleared",
                "sha256": digest,
                "evidence": entry["evidence"],
            }
        )
        private_provenance.append(
            {
                "photo_id": photo_id,
                "source_title": item["title"],
                "description": item["description"],
                "original_sha1": item["original_sha1"],
                "modifications": "rotated and resized, metadata removed"
                + (", identifying region masked" if redactions else ""),
            }
        )
    rows.extend(
        {"photo_id": photo_id, "review_status": "excluded", "exclusion_reason": reason}
        for photo_id, reason in sorted(reasons.items())
    )
    manifest = output / "public_eval.csv"
    _write_csv(manifest, rows, PUBLIC_FIELDS)
    _write_csv(
        output / "source-details.csv",
        private_provenance,
        ("photo_id", "source_title", "description", "original_sha1", "modifications"),
    )
    validated = read_public_manifest(manifest)
    verify_images(validated, images)
    return validated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--copies", type=Path, help="Directory of the exact reviewed copies")
    parser.add_argument(
        "--study", action="store_true", help="Prepare an independent Stage 6 cohort"
    )
    args = parser.parse_args()
    try:
        review = json.loads(args.review.read_text())
        with httpx.Client(
            headers={"User-Agent": AGENT}, timeout=40, transport=httpx.HTTPTransport(retries=2)
        ) as client:
            rows = freeze(
                Commons(client), review, args.output, copies=args.copies, study=args.study
            )
    except httpx.HTTPError:
        parser.exit(1, "The reviewed sources could not be re-fetched. Check the publisher.\n")
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified {sum(row['review_status'] == 'accepted' for row in rows)} reviewed photos.")


if __name__ == "__main__":
    main()
