"""Check the actual HTTP server with the pinned CLIP model and restored 311 snapshot."""

import os
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.integration


def test_live_api_with_reviewed_photo_and_restored_postgis():
    url = os.environ.get("STAGE7_API_BASE")
    if not url:
        pytest.skip("Set STAGE7_API_BASE to run against a restored Stage 7 service.")
    photo = Path(os.environ["STAGE7_DEMO_PHOTO"]).read_bytes()
    lat, lon = os.environ["STAGE7_NEARBY_POINT"].split(",")
    with httpx.Client(base_url=url, timeout=15, trust_env=False) as api:
        ready = api.get("/health").raise_for_status().json()
        assert ready["status"] == "ok" and ready["model_ready"] and ready["db"] == "ok"

        prediction = (
            api.post("/classify", files={"photo": ("reviewed.jpg", photo, "image/jpeg")})
            .raise_for_status()
            .json()
        )
        assert prediction["top_category"] == "pothole"
        assert prediction["service_name"] == "Street Defect"
        assert prediction["eval_n"] == 30 and prediction["requires_confirmation"]
        assert len(prediction["predictions"]) == 3

        no_location = api.get("/nearby", params={"category": "pothole"}).raise_for_status().json()
        assert not no_location["available"] and no_location["reason"] == "no_location"
        nearby = (
            api.get("/nearby", params={"category": "pothole", "lat": lat, "lon": lon})
            .raise_for_status()
            .json()
        )
        assert nearby["available"] and nearby["as_of"].startswith("2026-11-03")
        assert nearby["same_category_count"] >= 1
        assert (
            nearby["total_count"]
            == nearby["same_category_count"] + nearby["related_category_count"]
        )
        assert all(
            row["address"] is None for row in nearby["same_category"] + nearby["related_category"]
        )

        history = (
            api.get("/history", params={"category": "pothole", "zip_code": "19143"})
            .raise_for_status()
            .json()
        )
        assert (history["median_days"], history["n"]) == (24.14, 328)
        assert (history["citywide_median_days"], history["citywide_n"]) == (12.04, 8988)
        assert history["as_of"] == nearby["as_of"]

        sparse = (
            api.get("/history", params={"category": "vacant_lot", "zip_code": "19127"})
            .raise_for_status()
            .json()
        )
        assert (sparse["median_days"], sparse["n"], sparse["status"]) == (
            None,
            8,
            "not_enough_data",
        )
        assert (sparse["citywide_median_days"], sparse["citywide_n"]) == (37.70, 10531)

        table = (
            api.get("/history/table", params={"limit": 2, "offset": 1}).raise_for_status().json()
        )
        assert table["total_count"] == 359
        assert len(table["rows"]) == 2 and all(row["n"] >= 10 for row in table["rows"])
