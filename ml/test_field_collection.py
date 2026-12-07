"""Verify the complete Stage 5 gate with synthetic photos only."""

import pytest
from PIL import Image

from ml.field_collection import (
    REVIEW_FIELDS,
    Collection,
    inspect_clean,
    publish_collection,
    verify_collection,
    write_samples,
)
from ml.field_review import AGREEMENT_FIELDS, PRIVACY_FIELDS, agreement_result, review_samples
from ml.photo_manifest import csv_records
from ml.photo_privacy import checked_jpeg
from ml.test_datasets import synthetic_labels
from ml.test_photo_manifest import write_csv


def read_rows(path, fields):
    return [row for _, row in csv_records(path, fields)]


@pytest.fixture
def prepared(tmp_path):
    labels, groups = synthetic_labels()
    clean = tmp_path / "clean"
    clean.mkdir()
    consent = []
    for index, row in enumerate(labels):
        row.update(photographer="Fixture", date_taken="2026-12-05")
        photo = clean / row["filename"]
        Image.new("RGB", (16, 16), (index, index * 17 % 256, index * 51 % 256)).save(photo)
        consent.append(
            {
                "photo_id": row["photo_id"],
                "permission": "private_eval_training",
                "sha256": checked_jpeg(photo),
                "visual_check": "clear",
            }
        )
    collection = Collection(labels, groups)
    review = write_csv(tmp_path / "review.csv", REVIEW_FIELDS, consent)
    samples = tmp_path / "samples"
    write_samples(collection, clean, review, samples)

    agreement = read_rows(samples / "agreement.csv", AGREEMENT_FIELDS)
    category = {row["photo_id"]: row["category"] for row in labels}
    assert len(agreement) == 30
    assert all(not row["category"] for row in agreement)
    for row in agreement:
        row["category"] = category[row["photo_id"]]
    answers = write_csv(tmp_path / "answers.csv", AGREEMENT_FIELDS, agreement)

    privacy = read_rows(samples / "privacy.csv", PRIVACY_FIELDS)
    assert len(privacy) == 10
    for row in privacy:
        row["visual_check"] = "clear"
    privacy_file = write_csv(tmp_path / "spot.csv", PRIVACY_FIELDS, privacy)
    return collection, clean, review, answers, privacy_file


def test_review_samples_are_reproducible_and_use_distinct_scenes(prepared):
    collection, *_ = prepared
    agreement, spot = review_samples(collection.eligible, collection.groups)
    reordered = review_samples(list(reversed(collection.eligible)), collection.groups)
    assert (agreement, spot) == reordered
    assert len({collection.groups[row["photo_id"]] for row in agreement}) == 30


def test_publish_checks_the_artifacts_and_binds_clean_copies(prepared, tmp_path):
    bundle = tmp_path / "locked"
    receipt = publish_collection(*prepared, bundle)
    assert receipt["split"]["actual_counts"] == {"train": 140, "val": 30, "test": 30}
    assert receipt["labeller_agreement"]["agreed"] == 30
    assert receipt["privacy"] == {"metadata_checked": 200, "spot_checked": 10}
    assert receipt["test_size_target_met"] is True
    clean = prepared[1]
    assert verify_collection(bundle, clean) == 30
    assert "Fixture" not in (bundle / "photo-collection.json").read_text()
    Image.new("RGB", (16, 16), "white").save(clean / "FMB-001.jpg")
    with pytest.raises(ValueError, match="differs from the verified collection"):
        verify_collection(bundle, clean)


def test_rejects_withdrawal_and_approval_of_duplicate_bytes(prepared):
    collection, clean, review, *_ = prepared
    rows = read_rows(review, REVIEW_FIELDS)
    write_csv(review, REVIEW_FIELDS, rows[1:])
    with pytest.raises(ValueError, match="active opt-in"):
        inspect_clean(collection, clean, review)
    rows[0]["permission"] = "withdrawn"
    write_csv(review, REVIEW_FIELDS, rows)
    with pytest.raises(ValueError, match="active opt-in"):
        inspect_clean(collection, clean, review)
    rows[0]["permission"] = "private_eval_training"
    second = clean / collection.labels[1]["filename"]
    second.write_bytes((clean / collection.labels[0]["filename"]).read_bytes())
    rows[1]["sha256"] = rows[0]["sha256"]
    write_csv(review, REVIEW_FIELDS, rows)
    with pytest.raises(ValueError, match="duplicates another clean file"):
        inspect_clean(collection, clean, review)


def test_records_low_agreement_and_rejects_stale_privacy_review(prepared, tmp_path):
    collection, clean, review, answers, privacy = prepared
    original = read_rows(answers, AGREEMENT_FIELDS)
    write_csv(
        answers,
        AGREEMENT_FIELDS,
        [
            row | {"category": "ambiguous"} if index < 4 else row
            for index, row in enumerate(original)
        ],
    )
    sample, _ = review_samples(collection.eligible, collection.groups)
    result = agreement_result(answers, sample, inspect_clean(collection, clean, review))
    assert (result["agreed"], result["target_met"]) == (26, False)
    bundle = tmp_path / "locked"
    with pytest.raises(ValueError, match="Independent agreement is 26/30"):
        publish_collection(*prepared, bundle)
    assert not bundle.exists()

    altered = original[0] | {"sha256": "0" * 64}
    write_csv(answers, AGREEMENT_FIELDS, [altered, *original[1:]])
    with pytest.raises(ValueError, match="different clean copy"):
        publish_collection(*prepared, bundle)
    assert not bundle.exists()

    write_csv(answers, AGREEMENT_FIELDS, original)
    rows = read_rows(privacy, PRIVACY_FIELDS)
    rows[0]["sha256"] = "0" * 64
    write_csv(privacy, PRIVACY_FIELDS, rows)
    with pytest.raises(ValueError, match="clear observations of current copies"):
        publish_collection(*prepared, bundle)
    assert not bundle.exists()
