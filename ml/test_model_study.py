"""Keep the independent study split and the historical baseline isolated."""

import hashlib
from collections import Counter

import pytest

from ml.model_study import CATEGORIES, SOURCE_FIELDS, assign, freeze_study, load_study
from ml.public_manifest import PUBLIC_FIELDS
from ml.test_photo_manifest import write_csv
from ml.test_public_manifest import accepted


def make_cohort(directory, *, first, categories, originals=None):
    images = directory / "images"
    images.mkdir(parents=True)
    rows = []
    for index, category in enumerate(categories, first):
        payload = f"independent synthetic bytes {index}".encode()
        row = accepted(
            index,
            sha256=hashlib.sha256(payload).hexdigest(),
            category=category,
            pool="challenge" if category == "unsupported" else "baseline",
        )
        (images / row["filename"]).write_bytes(payload)
        rows.append(row)
    manifest = write_csv(directory / "public_eval.csv", PUBLIC_FIELDS, rows)
    write_csv(
        directory / "source-details.csv",
        SOURCE_FIELDS,
        [
            dict.fromkeys(SOURCE_FIELDS, "")
            | {
                "photo_id": row["photo_id"],
                "original_sha1": (originals or {}).get(row["photo_id"], row["sha256"][:40]),
            }
            for row in rows
        ],
    )
    return rows, hashlib.sha256(manifest.read_bytes()).hexdigest()


def test_freeze_reproduces_roles_and_detects_assignment_edits(tmp_path):
    baseline = tmp_path / "baseline"
    _, baseline_digest = make_cohort(baseline, first=1, categories=["pothole"])
    study = tmp_path / "study"
    rows, _ = make_cohort(
        study,
        first=100,
        categories=[key for key in CATEGORIES for _ in range(11)] + ["unsupported"] * 9,
    )
    assert assign(rows) == assign(list(reversed(rows)))
    freeze_study(study, baseline, baseline_digest)
    roles, _ = load_study(study)
    counts = {
        role: Counter(row["category"] for row in selected) for role, selected in roles.items()
    }
    assert counts["test"] == Counter(dict.fromkeys(CATEGORIES, 5) | {"unsupported": 5})
    assert counts["val"] == Counter(dict.fromkeys(CATEGORIES, 3) | {"unsupported": 4})
    assert counts["train"] == Counter(dict.fromkeys(CATEGORIES, 3))
    with (study / "assignments.csv").open("a") as assignments:
        assignments.write("PUB-999,test\n")
    with pytest.raises(ValueError, match="differs from the lock"):
        load_study(study)


def test_original_hash_rejects_a_differently_encoded_baseline_photo(tmp_path):
    baseline = tmp_path / "baseline"
    original, baseline_digest = make_cohort(baseline, first=1, categories=["pothole"])
    study = tmp_path / "study"
    make_cohort(
        study,
        first=100,
        categories=["pothole"],
        originals={"PUB-100": original[0]["sha256"][:40]},
    )
    with pytest.raises(ValueError, match="original Stage 4 image"):
        freeze_study(study, baseline, baseline_digest)


def test_rejects_multiple_views_from_the_same_scene():
    with pytest.raises(ValueError, match="one representative"):
        assign([accepted(1), accepted(2, group_id="scene-001")])
