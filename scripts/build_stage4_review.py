"""Turn one visual review log and hosted candidate catalogues into a private approval file."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from ml.public_manifest import read_public_manifest

FIELDS = ("photo_id", "decision", "evidence")
FIELDS_WITH_REDACTIONS = (*FIELDS, "redactions")


def compile_review(catalogues: list[Path], decisions: Path) -> dict:
    photos = {}
    for catalogue in catalogues:
        with (catalogue.parent / "source-details.csv").open(encoding="utf-8", newline="") as source:
            old_download = "original_url" not in (csv.DictReader(source).fieldnames or ())
        for row in read_public_manifest(catalogue):
            photo_id = row["photo_id"]
            if photo_id in photos:
                raise ValueError("Candidate catalogues have overlapping photo IDs.")
            photos[photo_id] = row | {"original_download": old_download}

    review = {"accepted": [], "excluded": {}}
    seen = set()
    approved_assets = set()
    approved_hashes = set()
    with decisions.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t", strict=True)
        if tuple(reader.fieldnames or ()) not in {FIELDS, FIELDS_WITH_REDACTIONS}:
            raise ValueError("Use the tab-delimited photo_id, decision, and evidence columns.")
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Review line {line} has the wrong number of columns.")
            photo_id, decision, evidence = (row[key].strip() for key in FIELDS)
            if photo_id not in photos or photo_id in seen or not evidence:
                raise ValueError(
                    f"Review line {line} needs a known unique photo and an observation."
                )
            seen.add(photo_id)
            if decision == "exclude":
                review["excluded"][photo_id] = evidence
            elif decision in {"accept", "control"}:
                photo = photos[photo_id]
                if decision == "control":
                    photo = photo | {"category": "unsupported"}
                asset, digest = photo["source_asset_id"], photo["sha256"]
                if asset in approved_assets or digest in approved_hashes:
                    raise ValueError(f"Review line {line} repeats an approved source or copy.")
                approved_assets.add(asset)
                approved_hashes.add(digest)
                approval = {
                    key: photo[key]
                    for key in (
                        "photo_id",
                        "category",
                        "source_asset_id",
                        "sha256",
                        "licence_id",
                        "original_download",
                    )
                } | {"evidence": evidence}
                if redactions := row.get("redactions", "").strip():
                    approval["redactions"] = json.loads(redactions)
                review["accepted"].append(approval)
            else:
                raise ValueError(f"Unknown review decision on line {line}.")
    return review


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue", type=Path, action="append", required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        review = compile_review(args.catalogue, args.decisions)
        with args.output.open("x", encoding="utf-8") as destination:
            json.dump(review, destination, separators=(",", ":"))
            destination.write("\n")
    except (ValueError, KeyError, AttributeError, OSError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    counts = Counter(row["category"] for row in review["accepted"])
    print(json.dumps({"accepted": dict(counts), "excluded": len(review["excluded"])}, indent=2))


if __name__ == "__main__":
    main()
