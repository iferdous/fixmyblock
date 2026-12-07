"""Check the public baseline admission rules using synthetic provenance."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from ml.public_manifest import PUBLIC_FIELDS, read_public_manifest, summarize, verify_images
from ml.test_photo_manifest import write_csv

TEMPLATE = Path(__file__).with_name("public_photo_template.csv")


def accepted(index=1, **changes):
    photo_id = f"PUB-{index:03}"
    return (
        dict.fromkeys(PUBLIC_FIELDS, "")
        | {
            "photo_id": photo_id,
            "filename": f"{photo_id}.jpg",
            "category": "pothole",
            "review_status": "accepted",
            "pool": "baseline",
            "source_collection": "wikimedia_commons",
            "source_page": f"https://commons.wikimedia.org/wiki/File:Synthetic_{index}.jpg",
            "source_asset_id": f"fixture-{index}",
            "source_author": "Fixture author",
            "licence_id": "CC-BY-4.0",
            "licence_url": "https://creativecommons.org/licenses/by/4.0/",
            "licence_checked_at": "2026-12-04",
            "group_id": f"scene-{index:03}",
            "evidence": "Synthetic example only",
            "privacy_review": "cleared",
            "sha256": f"{index:064x}",
        }
        | changes
    )


def test_template_and_counts_by_pool_and_scene(tmp_path):
    assert read_public_manifest(TEMPLATE) == []
    manifest = write_csv(
        tmp_path / "public.csv",
        PUBLIC_FIELDS,
        [
            accepted(),
            accepted(2, group_id="scene-001"),
            accepted(3, pool="challenge", category="unsupported"),
            accepted(4, review_status="excluded", exclusion_reason="ambiguous"),
            dict.fromkeys(PUBLIC_FIELDS, "")
            | {"photo_id": "PUB-005", "review_status": "candidate"},
        ],
    )
    counts = summarize(read_public_manifest(manifest))
    assert counts["rows_by_status"] == {"candidate": 1, "accepted": 3, "excluded": 1}
    assert counts["accepted_by_pool"]["baseline"] == {"photos": 2, "scenes": 1}
    assert counts["accepted_by_pool"]["challenge"] == {"photos": 1, "scenes": 1}
    assert counts["baseline_by_category"]["pothole"] == 2


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"filename": "../PUB-001.jpg"}, "bare filename"),
        ({"category": "missed_trash"}, "supported category"),
        ({"pool": "challenge"}, "challenge control"),
        ({"source_collection": "coco"}, "reserved"),
        ({"source_collection": "unsplash"}, "reviewed source collection"),
        ({"source_page": "https://commons.wikimedia.org/wiki/Category:Potholes"}, "file page"),
        ({"source_author": ""}, "original asset ID, credit"),
        ({"licence_id": "CC-BY-SA-4.0"}, "Creative Commons URL"),
        ({"licence_checked_at": "20261204"}, "YYYY-MM-DD"),
        ({"privacy_review": "pending"}, "privacy review"),
        ({"sha256": "invalid"}, "SHA-256"),
        ({"review_status": "excluded"}, "reason for exclusion"),
    ],
)
def test_rejects_ineligible_entries(tmp_path, changes, message):
    manifest = write_csv(tmp_path / "public.csv", PUBLIC_FIELDS, [accepted(**changes)])
    with pytest.raises(ValueError, match=message):
        read_public_manifest(manifest)


@pytest.mark.parametrize(
    "other, message",
    [
        (accepted(2, group_id="scene-001", pool="dev"), "more than one pool"),
        (accepted(2, sha256=accepted()["sha256"]), "duplicated"),
        (accepted(2, source_asset_id=accepted()["source_asset_id"]), "duplicated"),
        (accepted(1), "unique PUB"),
    ],
)
def test_rejects_duplicate_assets_and_scenes_crossing_pools(tmp_path, other, message):
    manifest = write_csv(tmp_path / "public.csv", PUBLIC_FIELDS, [accepted(), other])
    with pytest.raises(ValueError, match=message):
        read_public_manifest(manifest)


def test_cli_checks_only_the_admitted_reviewed_files(tmp_path):
    copy = b"synthetic reviewed bytes"
    row = accepted(sha256=hashlib.sha256(copy).hexdigest())
    image = tmp_path / row["filename"]
    image.write_bytes(copy)
    pending = accepted(2, review_status="candidate")
    manifest = write_csv(tmp_path / "public.csv", PUBLIC_FIELDS, [row, pending])
    result = subprocess.run(
        [sys.executable, "-m", "ml.public_manifest", str(manifest), "--images", str(tmp_path)],
        cwd=TEMPLATE.parent.parent,
        text=True,
        capture_output=True,
        check=True,
    )
    assert json.loads(result.stdout)["image_hashes_verified"] is True
    assert "PUB-" not in result.stdout

    image.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="differs from its reviewed SHA-256"):
        verify_images([row], tmp_path)
    image.rename(tmp_path / "replacement.jpg")
    with pytest.raises(ValueError, match="missing"):
        verify_images([row], tmp_path)
