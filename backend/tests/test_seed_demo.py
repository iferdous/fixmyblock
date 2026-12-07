"""Verify the Stage 8 demo-data seeder and committed demo-case invariants."""

import json

import pytest

from scripts.seed_demo import (
    DEFAULT_MEDIAN_TABLE,
    DEFAULT_OUTPUT,
    DEFAULT_PUBLIC_DIR,
    DEMO_SPECS,
    build_history_from_table,
    load_route_catalog,
    validate_demo_dataset,
)


def test_committed_demo_dataset_passes_stage8_checklist():
    dataset = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    validate_demo_dataset(dataset, public_dir=DEFAULT_PUBLIC_DIR)
    assert len(dataset["cases"]) == len(DEMO_SPECS) == 6
    assert "block-level reported locations" in dataset["_notice"]


def test_build_history_from_table_supports_eligible_and_sparse_zips():
    table = json.loads(DEFAULT_MEDIAN_TABLE.read_text(encoding="utf-8"))
    eligible = build_history_from_table(table, "pothole", "19143", "Street Defect")
    assert eligible["status"] == "ok"
    assert eligible["n"] == 328
    assert eligible["median_days"] == 24.14
    assert eligible["citywide_n"] == 8988

    sparse = build_history_from_table(table, "vacant_lot", "19127", "Maintenance Complaint")
    assert sparse["status"] == "not_enough_data"
    assert sparse["median_days"] is None
    assert sparse["n"] == 0
    assert sparse["citywide_median_days"] == 37.7
    assert sparse["citywide_n"] == 10531


def test_validate_demo_dataset_rejects_sparse_history(tmp_path):
    dataset = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    dataset["cases"][0]["history"]["n"] = 9
    with pytest.raises(ValueError, match="n >= 10"):
        validate_demo_dataset(dataset, public_dir=DEFAULT_PUBLIC_DIR)


def test_validate_demo_dataset_rejects_missing_nearby_reports():
    dataset = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    dataset["cases"][0]["nearby"]["total_count"] = 0
    with pytest.raises(ValueError, match="no nearby public reports"):
        validate_demo_dataset(dataset, public_dir=DEFAULT_PUBLIC_DIR)


def test_route_catalog_includes_all_eight_verified_routes():
    catalog = load_route_catalog()
    assert len(catalog) == 8
    for route in catalog.values():
        assert route["official_url"].startswith("https://www.phila.gov/")
        assert route["agency"]
        assert route["what_happens_next"]
