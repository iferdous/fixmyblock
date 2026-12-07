"""Publish and verify a private, write-once supervised split bundle."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from .categories import PHOTO_CATEGORIES, TAXONOMY_VERSION
from .datasets import SEED, SPLIT_RECIPE, SPLITS, split_targets, stratified_splits
from .photo_manifest import LABEL_FIELDS, SCENE_FIELDS, csv_records, read_labels, read_scene_groups

EXCLUSION_FIELDS = ("photo_id", "reason", "date")
LOCKED_FILES = (*[f"{split}.csv" for split in SPLITS], "ambiguous.csv", "scene_groups.csv")
RECEIPT_FILE = "photo-split.json"
LOCK_FILE_SETS = {2: LOCKED_FILES, 3: (*LOCKED_FILES, RECEIPT_FILE)}
LOCK_VERSION = 3


def _write_csv(path: Path, fields: tuple[str, ...], rows) -> None:
    with path.open("x", encoding="utf-8", newline="") as dest:
        writer = csv.DictWriter(dest, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _split_receipt(partitions: dict, groups: dict[str, str]) -> dict:
    class_counts = {
        split: Counter(row["category"] for row in rows)
        for split, rows in partitions.items()
        if split in SPLITS
    }
    eligible = sum(len(partitions[split]) for split in SPLITS)
    return {
        "taxonomy": TAXONOMY_VERSION,
        "recipe": SPLIT_RECIPE,
        "seed": SEED,
        "eligible_photos": eligible,
        "ambiguous_photos": len(partitions["ambiguous"]),
        "target_counts": split_targets(eligible),
        "actual_counts": {split: len(partitions[split]) for split in SPLITS},
        "scenes_by_split": {
            split: len({groups[row["photo_id"]] for row in rows})
            for split, rows in partitions.items()
        },
        "category_counts": {
            category: {split: class_counts[split][category] for split in SPLITS}
            for category in PHOTO_CATEGORIES
        },
    }


def publish_split(manifest: Path, sidecar: Path, output: Path) -> dict:
    """Initialize a new split directory. A published bundle is immutable."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Split bundle {output} already exists.")
    labels = read_labels(manifest)
    groups = read_scene_groups(sidecar, {row["photo_id"] for row in labels})
    partitions = stratified_splits(labels, groups)
    receipt = _split_receipt(partitions, groups)
    output.parent.mkdir(parents=True, exist_ok=True)

    # Stage everything beside the destination. A same-volume directory rename publishes
    # all files at once and refuses to replace an existing non-empty bundle.
    with TemporaryDirectory(dir=output.parent, prefix=".photo-split-") as working:
        bundle = Path(working) / "bundle"
        bundle.mkdir(mode=0o700)
        for split, rows in partitions.items():
            _write_csv(bundle / f"{split}.csv", LABEL_FIELDS, rows)
        _write_csv(
            bundle / "scene_groups.csv",
            SCENE_FIELDS,
            (
                {"photo_id": photo_id, "group_id": group_id}
                for photo_id, group_id in sorted(groups.items())
            ),
        )
        _write_csv(bundle / "test-exclusions.csv", EXCLUSION_FIELDS, [])
        _write_json(bundle / RECEIPT_FILE, receipt)
        _write_json(
            bundle / "test.lock.json",
            {
                "version": LOCK_VERSION,
                "files": {name: _sha256(bundle / name) for name in LOCK_FILE_SETS[LOCK_VERSION]},
            },
        )
        try:
            bundle.rename(output)
        except OSError as error:
            if output.exists() or output.is_symlink():
                raise FileExistsError(f"Split bundle {output} already exists.") from error
            raise
    return receipt


def verify_test_lock(bundle: Path) -> None:
    """Check the published files against the versioned private lock."""
    lock = json.loads((bundle / "test.lock.json").read_text(encoding="utf-8"))
    if isinstance(lock, dict) and lock.keys() == {"sha256"}:
        files = {"test.csv": lock["sha256"]}
    elif isinstance(lock, dict) and type(lock.get("version")) is int:
        expected = LOCK_FILE_SETS.get(lock["version"])
        if expected is None:
            raise ValueError("The split lock receipt has an unknown format.")
        files = lock.get("files")
        if not isinstance(files, dict) or files.keys() != set(expected):
            raise ValueError("The split lock receipt is missing one or more bundle files.")
    else:
        raise ValueError("The split lock receipt has an unknown format.")
    for name, digest in files.items():
        if digest != _sha256(bundle / name):
            raise ValueError(f"{name} differs from its lock receipt.")


def load_locked_test(bundle: Path) -> list[dict[str, str]]:
    """Return effective test rows after verified, documented exclusions."""
    verify_test_lock(bundle)
    rows = {row["photo_id"]: row for _, row in csv_records(bundle / "test.csv", LABEL_FIELDS)}
    exclusions = set()
    for line, exclusion in csv_records(bundle / "test-exclusions.csv", EXCLUSION_FIELDS):
        photo_id = exclusion["photo_id"]
        if photo_id not in rows or photo_id in exclusions:
            raise ValueError(f"Test exclusion at line {line} has an unknown or repeated photo ID.")
        try:
            logged_date = date.fromisoformat(exclusion["date"]).isoformat()
        except ValueError as error:
            raise ValueError(f"Test exclusion at line {line} needs a YYYY-MM-DD date.") from error
        if logged_date != exclusion["date"] or not exclusion["reason"]:
            raise ValueError(f"Test exclusion at line {line} needs a reason and a YYYY-MM-DD date.")
        exclusions.add(photo_id)
    return [row for photo_id, row in rows.items() if photo_id not in exclusions]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    split = commands.add_parser("split", help="Create a new immutable supervised split bundle")
    split.add_argument("--manifest", type=Path, required=True)
    split.add_argument("--scene-groups", type=Path, required=True)
    split.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify", help="Check the split lock and test exclusions")
    verify.add_argument("bundle", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "split":
            receipt = publish_split(args.manifest, args.scene_groups, args.output)
            print(json.dumps(receipt, indent=2))
        else:
            rows = load_locked_test(args.bundle)
            print(f"Split matches its lock receipt. Eligible test photos: {len(rows)}.")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
