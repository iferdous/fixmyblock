"""Ensure the public Stage 3 plan can be regenerated from measured civic data."""

import json

from ml.categories import CONTEXT_ONLY_ROUTE_IDS, PHOTO_CATEGORIES
from scripts.build_photo_plan import RECEIPT, build_plan


def test_photo_plan_matches_measured_routes_and_frozen_taxonomy():
    rebuilt = build_plan()
    assert rebuilt == json.loads(RECEIPT.read_text())
    assert {
        row["category_id"]: row["city_label"] for row in rebuilt["photo_categories"]
    } == PHOTO_CATEGORIES
    assert {row["category_id"] for row in rebuilt["context_only_routes"]} == CONTEXT_ONLY_ROUTE_IDS
    potholes = next(row for row in rebuilt["photo_categories"] if row["category_id"] == "pothole")
    assert (potholes["requests"], potholes["eligible_closed"]) == (9294, 8988)
    assert potholes["source_routes"][0]["service_type"] == "Pothole Repair"
