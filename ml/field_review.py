"""Create independent Stage 5 review samples and check completed responses."""

from collections import Counter
from pathlib import Path
from random import Random

from .categories import PHOTO_CATEGORIES
from .datasets import SEED
from .eval_metrics import accuracy
from .photo_manifest import csv_records

AGREEMENT_FIELDS = ("photo_id", "filename", "sha256", "category")
PRIVACY_FIELDS = ("photo_id", "filename", "sha256", "visual_check")
AGREEMENT_N = 30
PRIVACY_N = 10
MIN_AGREED = 27


def review_samples(eligible: list[dict], groups: dict[str, str]) -> tuple[list[dict], list[dict]]:
    rows = sorted(eligible, key=lambda row: row["photo_id"])
    by_category = {category: [] for category in PHOTO_CATEGORIES}
    for row in rows:
        by_category[row["category"]].append(row)

    order = Random(f"{SEED}:agreement")
    for bucket in by_category.values():
        order.shuffle(bucket)
    agreement, seen = [], set()
    while len(agreement) < AGREEMENT_N and any(by_category.values()):
        for bucket in by_category.values():
            while bucket:
                row = bucket.pop()
                scene = groups[row["photo_id"]]
                if scene not in seen:
                    agreement.append(row)
                    seen.add(scene)
                    break
            if len(agreement) == AGREEMENT_N:
                break
    if len(agreement) != AGREEMENT_N:
        raise ValueError(f"The agreement review needs {AGREEMENT_N} independent scenes.")

    order.shuffle(agreement)
    privacy = Random(f"{SEED}:privacy").sample(rows, PRIVACY_N)
    return agreement, privacy


def check_review(path: Path, fields: tuple[str, ...], sample: list[dict]) -> dict[str, dict]:
    expected = {row["photo_id"]: row["filename"] for row in sample}
    rows = {}
    for _, row in csv_records(path, fields):
        photo_id = row["photo_id"]
        if photo_id in rows or expected.get(photo_id) != row["filename"]:
            raise ValueError(f"{path.name} contains a repeated or unexpected photo.")
        rows[photo_id] = row
    if rows.keys() != expected.keys():
        raise ValueError(f"{path.name} must contain every sampled photo.")
    return rows


def agreement_result(path: Path, sample: list[dict], digests: dict[str, str]) -> dict:
    replies = check_review(path, AGREEMENT_FIELDS, sample)
    matches, actual = Counter(), Counter()
    for row in sample:
        reference = row["category"]
        photo_id = row["photo_id"]
        reply = replies[photo_id]
        if reply["sha256"] != digests[photo_id]:
            raise ValueError("The agreement response refers to a different clean copy.")
        response = reply["category"]
        if response not in {*PHOTO_CATEGORIES, "ambiguous"}:
            raise ValueError("Every independent answer needs a category ID or ambiguous.")
        actual[reference] += 1
        matches[reference] += response == reference
    score = accuracy(matches.total(), AGREEMENT_N)
    return {
        "n": AGREEMENT_N,
        "agreed": score["correct"],
        "rate": score["accuracy"],
        "wilson_95": score["wilson_95"],
        "by_category": {
            category: {"n": actual[category], "agreed": matches[category]}
            for category in PHOTO_CATEGORIES
        },
        "target_met": score["correct"] >= MIN_AGREED,
    }


def verify_privacy_review(path: Path, sample: list[dict], digests: dict[str, str]) -> None:
    replies = check_review(path, PRIVACY_FIELDS, sample)
    for photo_id, record in replies.items():
        if record["visual_check"] != "clear" or record["sha256"] != digests[photo_id]:
            raise ValueError(
                "The privacy spot check needs 10 clear observations of current copies."
            )
