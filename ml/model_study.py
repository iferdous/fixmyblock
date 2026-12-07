"""Freeze scene-disjoint Stage 6 roles and verify isolation from the Stage 4 baseline."""

import json
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from .categories import PHOTO_CATEGORIES
from .datasets import SEED
from .photo_manifest import csv_records
from .photo_split import _sha256, _write_csv, _write_json
from .public_manifest import read_public_manifest, verify_images

ASSIGNMENT_FIELDS = ("photo_id", "split")
SOURCE_FIELDS = ("photo_id", "source_title", "description", "original_sha1", "modifications")
CATEGORIES = tuple(PHOTO_CATEGORIES)
SPLITS = ("train", "val", "test")
TEST_PER_CATEGORY = 5
VAL_PER_CATEGORY = 3
MIN_TRAIN_PER_CATEGORY = 3
STUDY_FILES = ("public_eval.csv", "source-details.csv", "assignments.csv")


def included(manifest: Path) -> list[dict]:
    return [row for row in read_public_manifest(manifest) if row["review_status"] == "accepted"]


def original_hashes(directory: Path, rows: list[dict]) -> set[str]:
    selected = {row["photo_id"] for row in rows}
    identities = {}
    for _, row in csv_records(directory / "source-details.csv", SOURCE_FIELDS):
        key, original = row["photo_id"], row["original_sha1"]
        if key not in selected or key in identities or not original:
            raise ValueError("The original-image provenance does not match the reviewed manifest.")
        identities[key] = original
    if identities.keys() != selected or len(set(identities.values())) != len(selected):
        raise ValueError("Original-image provenance is missing or contains duplicates.")
    return set(identities.values())


def verify_independence(
    directory: Path, rows: list[dict], baseline: Path, baseline_manifest_sha: str
) -> None:
    manifest = baseline / "public_eval.csv"
    if _sha256(manifest) != baseline_manifest_sha:
        raise ValueError("Use the unchanged Stage 4 public manifest.")
    historical = included(manifest)
    for fields in (("source_collection", "source_asset_id"), ("sha256",)):
        identities = {tuple(row[field] for field in fields) for row in historical}
        if identities.intersection(tuple(row[field] for field in fields) for row in rows):
            raise ValueError("The independent cohort reuses a Stage 4 asset.")
    if original_hashes(directory, rows) & original_hashes(baseline, historical):
        raise ValueError("The independent cohort reuses original Stage 4 image content.")
    verify_images(historical, baseline / "images")


def assign(rows: list[dict]) -> dict[str, str]:
    if len({row["group_id"] for row in rows}) != len(rows):
        raise ValueError("This study uses one representative photo per reviewed scene.")
    groups = defaultdict(list)
    for row in sorted(rows, key=lambda row: row["photo_id"]):
        groups[row["category"]].append(row["photo_id"])
    control_ids = groups["unsupported"]
    if len(control_ids) < 8:
        raise ValueError("The study needs eight or more independent unsupported controls.")
    allocations = {}
    for category in CATEGORIES:
        ids = groups[category]
        if len(ids) < TEST_PER_CATEGORY:
            raise ValueError(f"At least five independent test scenes are needed for {category}.")
        Random(f"{SEED}:{category}").shuffle(ids)
        for index, photo_id in enumerate(ids):
            allocations[photo_id] = (
                "test"
                if index < TEST_PER_CATEGORY
                else "val"
                if index < TEST_PER_CATEGORY + VAL_PER_CATEGORY
                else "train"
            )
    Random(f"{SEED}:unsupported").shuffle(control_ids)
    midpoint = len(control_ids) // 2
    allocations.update(
        {
            photo_id: "val" if index < midpoint else "test"
            for index, photo_id in enumerate(control_ids)
        }
    )
    return allocations


def freeze_study(directory: Path, baseline: Path, baseline_manifest_sha: str) -> dict:
    rows = included(directory / "public_eval.csv")
    verify_independence(directory, rows, baseline, baseline_manifest_sha)
    verify_images(rows, directory / "images")
    roles = assign(rows)
    _write_csv(
        directory / "assignments.csv",
        ASSIGNMENT_FIELDS,
        ({"photo_id": photo_id, "split": split} for photo_id, split in sorted(roles.items())),
    )
    lock = {"seed": SEED, "files": {name: _sha256(directory / name) for name in STUDY_FILES}}
    _write_json(directory / "study.lock.json", lock)
    return lock


def load_study(directory: Path) -> tuple[dict, str]:
    lock_path = directory / "study.lock.json"
    fingerprint = _sha256(lock_path)
    lock = json.loads(lock_path.read_text())
    if lock.get("seed") != SEED or lock.get("files", {}).keys() != set(STUDY_FILES):
        raise ValueError("The study lock is incomplete.")
    if any(lock["files"][name] != _sha256(directory / name) for name in STUDY_FILES):
        raise ValueError("A study file differs from the lock.")
    rows = included(directory / "public_eval.csv")
    verify_images(rows, directory / "images")
    roles = {
        row["photo_id"]: row["split"]
        for _, row in csv_records(directory / "assignments.csv", ASSIGNMENT_FIELDS)
    }
    if roles != assign(rows):
        raise ValueError("The locked roles differ from the prespecified assignments.")
    split = {key: [row for row in rows if roles[row["photo_id"]] == key] for key in SPLITS}
    return split, fingerprint


def counts_by_role(roles: dict) -> dict:
    by_role = {name: Counter(row["category"] for row in rows) for name, rows in roles.items()}
    return {
        name: {key: counts[key] for key in (*CATEGORIES, "unsupported")}
        for name, counts in by_role.items()
    }
