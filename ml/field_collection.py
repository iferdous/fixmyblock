"""Review private field photos and publish an auditable Stage 5 split bundle."""

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from .field_review import (
    AGREEMENT_FIELDS,
    PRIVACY_FIELDS,
    PRIVACY_N,
    agreement_result,
    review_samples,
    verify_privacy_review,
)
from .photo_manifest import LABEL_FIELDS, SCENE_FIELDS, csv_records, read_labels, read_scene_groups
from .photo_privacy import checked_jpeg
from .photo_split import _sha256, _write_csv, _write_json, load_locked_test, publish_split

REVIEW_FIELDS = ("photo_id", "permission", "sha256", "visual_check")
CLEAN_FIELDS = ("photo_id", "filename", "sha256")


@dataclass(frozen=True)
class Collection:
    labels: list[dict]
    groups: dict[str, str]

    @classmethod
    def load(cls, manifest: Path, scene_groups: Path):
        labels = read_labels(manifest)
        return cls(labels, read_scene_groups(scene_groups, {row["photo_id"] for row in labels}))

    @property
    def eligible(self) -> list[dict]:
        return [row for row in self.labels if row["ambiguous"] == "no"]


def inspect_clean(collection: Collection, clean_dir: Path, review: Path) -> dict[str, str]:
    all_ids = collection.groups.keys()
    reviews = {}
    for line, row in csv_records(review, REVIEW_FIELDS):
        photo_id = row["photo_id"]
        if photo_id not in all_ids or photo_id in reviews:
            raise ValueError(f"Collection review line {line} has an unknown or repeated photo.")
        reviews[photo_id] = row

    digests = {}
    seen = set()
    for row in collection.eligible:
        photo_id, filename = row["photo_id"], row["filename"]
        if not row["photographer"] or not row["date_taken"]:
            raise ValueError(f"{photo_id} needs a contributor alias and date.")
        if filename != f"{photo_id}.jpg":
            raise ValueError(f"{photo_id} needs a canonical clean JPEG.")
        record = reviews.get(photo_id, {})
        if record.get("permission") != "private_eval_training":
            raise ValueError(f"{photo_id} needs active opt-in permission.")
        if record["visual_check"] != "clear":
            raise ValueError(f"{photo_id} needs a completed visual privacy review.")
        digest = checked_jpeg(clean_dir / filename)
        if digest != record.get("sha256"):
            raise ValueError(f"{photo_id} differs from the reviewed clean copy.")
        if digest in seen:
            raise ValueError(f"{photo_id} duplicates another clean file.")
        seen.add(digest)
        digests[photo_id] = digest
    return digests


def write_samples(collection: Collection, clean: Path, review: Path, output: Path) -> None:
    agreement, privacy = review_samples(collection.eligible, collection.groups)
    hashes = inspect_clean(collection, clean, review)
    output.mkdir(mode=0o700)
    _write_csv(
        output / "agreement.csv",
        AGREEMENT_FIELDS,
        (
            {
                "photo_id": row["photo_id"],
                "filename": row["filename"],
                "sha256": hashes[row["photo_id"]],
                "category": "",
            }
            for row in agreement
        ),
    )
    _write_csv(
        output / "privacy.csv",
        PRIVACY_FIELDS,
        (
            {
                "photo_id": row["photo_id"],
                "filename": row["filename"],
                "sha256": hashes[row["photo_id"]],
                "visual_check": "",
            }
            for row in privacy
        ),
    )


def publish_collection(
    collection: Collection,
    clean: Path,
    review: Path,
    agreement_file: Path,
    privacy_file: Path,
    output: Path,
) -> dict:
    if output.exists() or output.is_symlink():
        raise FileExistsError("Choose a new collection bundle.")
    eligible = collection.eligible
    agreement, privacy = review_samples(eligible, collection.groups)
    digests = inspect_clean(collection, clean, review)
    result = agreement_result(agreement_file, agreement, digests)
    if not result["target_met"]:
        raise ValueError(f"Independent agreement is {result['agreed']}/{result['n']}. Need 27/30.")
    verify_privacy_review(privacy_file, privacy, digests)
    output.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=output.parent, prefix=".field-collection-") as staging:
        working = Path(staging)
        manifest = working / "labels.csv"
        scenes = working / "scenes.csv"
        _write_csv(manifest, LABEL_FIELDS, collection.labels)
        _write_csv(
            scenes,
            SCENE_FIELDS,
            (
                {"photo_id": photo_id, "group_id": group}
                for photo_id, group in collection.groups.items()
            ),
        )
        bundle = working / "bundle"
        bundle.mkdir(mode=0o700)
        split = publish_split(manifest, scenes, bundle / "split")
        _write_csv(
            bundle / "clean-files.csv",
            CLEAN_FIELDS,
            (
                {
                    "photo_id": row["photo_id"],
                    "filename": row["filename"],
                    "sha256": digests[row["photo_id"]],
                }
                for row in sorted(eligible, key=lambda row: row["photo_id"])
            ),
        )
        dates = [row["date_taken"] for row in eligible]
        target, actual = split["target_counts"]["test"], split["actual_counts"]["test"]
        receipt = {
            "eligible_photos": len(eligible),
            "total_labelled": len(collection.labels),
            "collection_start": min(dates),
            "collection_end": max(dates),
            "contributor_count": len({row["photographer"] for row in eligible}),
            "ambiguous_excluded": split["ambiguous_photos"],
            "ambiguous_fraction": split["ambiguous_photos"] / len(collection.labels),
            "labeller_agreement": result,
            "privacy": {"metadata_checked": len(digests), "spot_checked": PRIVACY_N},
            "split": split,
            "test_size_target_met": actual >= target,
        }
        _write_json(bundle / "photo-collection.json", receipt)
        _write_json(
            bundle / "collection.lock.json",
            {
                name: _sha256(bundle / name)
                for name in ("clean-files.csv", "photo-collection.json", "split/test.lock.json")
            },
        )
        bundle.rename(output)
    return receipt


def verify_collection(bundle: Path, clean: Path) -> int:
    lock = json.loads((bundle / "collection.lock.json").read_text())
    names = {"clean-files.csv", "photo-collection.json", "split/test.lock.json"}
    if not isinstance(lock, dict) or lock.keys() != names:
        raise ValueError("The collection lock is incomplete.")
    if any(lock[name] != _sha256(bundle / name) for name in names):
        raise ValueError("An artifact differs from the collection lock.")
    test = load_locked_test(bundle / "split")
    for _, row in csv_records(bundle / "clean-files.csv", CLEAN_FIELDS):
        filename = row["filename"]
        if Path(filename).name != filename or checked_jpeg(clean / filename) != row["sha256"]:
            raise ValueError("A clean file differs from the verified collection.")
    return len(test)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for mode in ("sample", "agreement", "publish"):
        command = commands.add_parser(mode)
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--scene-groups", type=Path, required=True)
        command.add_argument("--clean", type=Path, required=True)
        command.add_argument("--review", type=Path, required=True)
        if mode != "agreement":
            command.add_argument("--output", type=Path, required=True)
        if mode != "sample":
            command.add_argument("--agreement", type=Path, required=True)
        if mode == "publish":
            command.add_argument("--privacy", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("bundle", type=Path)
    verify.add_argument("--clean", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.operation == "verify":
            n = verify_collection(args.bundle, args.clean)
            print(f"Collection matches its lock. Eligible held-out photos: {n}.")
            return
        collection = Collection.load(args.manifest, args.scene_groups)
        match args.operation:
            case "sample":
                write_samples(collection, args.clean, args.review, args.output)
            case "agreement":
                sample, _ = review_samples(collection.eligible, collection.groups)
                digests = inspect_clean(collection, args.clean, args.review)
                print(json.dumps(agreement_result(args.agreement, sample, digests), indent=2))
            case "publish":
                receipt = publish_collection(
                    collection, args.clean, args.review, args.agreement, args.privacy, args.output
                )
                print(json.dumps(receipt, indent=2))
    except (ValueError, OSError, csv.Error, Image.DecompressionBombError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
