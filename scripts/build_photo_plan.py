"""Generate the Stage 3 plan receipt from the versioned taxonomy and measured routes."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from ml.categories import CONTEXT_ONLY_ROUTE_IDS, PHOTO_CATEGORIES, TAXONOMY_VERSION
from ml.datasets import MIN_PER_CATEGORY, MIN_PHOTOS, SEED, SPLIT_RECIPE, SPLITS, split_targets
from pipeline.seed_routing import ROUTING_FIELDS, read_routes

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "docs" / "measurements" / "photo-plan.json"
MEDIANS = ROOT / "docs" / "measurements" / "median-table.json"
ROUTES = ROOT / "pipeline" / "routing.csv"
BASELINE_PER_LABEL = 10


def build_plan() -> dict:
    history = json.loads(MEDIANS.read_text(encoding="utf-8"))
    routes = defaultdict(list)
    for values in read_routes(ROUTES):
        route = dict(zip(ROUTING_FIELDS, values, strict=True))
        if route["in_scope"]:
            routes[route["category_id"]].append(route)
    if set(routes) != set(PHOTO_CATEGORIES) | CONTEXT_ONLY_ROUTE_IDS:
        raise ValueError(
            "The frozen photo and context routes differ from the verified civic routes."
        )

    def route_summary(category_id: str, label: str, mode: str) -> dict:
        candidates = routes[category_id]
        names = {route["category"] for route in candidates}
        agencies = {route["agency"] for route in candidates}
        if names != {label} or len(agencies) != 1:
            raise ValueError(f"City routing label or agency is inconsistent for {category_id}.")
        cohort = history["citywide"][category_id]
        return {
            "category_id": category_id,
            "city_label": label,
            "mode": mode,
            "agency": next(iter(agencies)),
            "source_routes": [
                {name: route[name] for name in ("service_name", "service_type", "source_url")}
                for route in candidates
            ],
            "requests": cohort["total"],
            "eligible_closed": cohort["n"],
        }

    return {
        "status": "plan_and_synthetic_verification",
        "taxonomy_version": TAXONOMY_VERSION,
        "history_source": {
            "receipt": MEDIANS.relative_to(ROOT).as_posix(),
            "window_start": history["window_start"],
            "as_of": history["as_of"],
        },
        "photo_categories": [
            route_summary(category, label, "photo") for category, label in PHOTO_CATEGORIES.items()
        ],
        "context_only_routes": [
            route_summary(category, routes[category][0]["category"], "resident_context")
            for category in sorted(CONTEXT_ONLY_ROUTE_IDS)
        ],
        "public_zero_shot_evaluation": {
            "photo_target": len(PHOTO_CATEGORIES) * BASELINE_PER_LABEL,
            "photo_target_per_category": BASELINE_PER_LABEL,
            "approved_source_families": ["Wikimedia Commons", "Open Images", "COCO controls"],
            "real_photo_review": "stage_4",
        },
        "optional_supervised_split": {
            "recipe": SPLIT_RECIPE,
            "random_seed": SEED,
            "minimum_eligible_photos": MIN_PHOTOS,
            "minimum_eligible_photos_per_category": MIN_PER_CATEGORY,
            "minimum_independent_scenes_per_category": len(SPLITS),
            "target_sizes": [
                {"eligible_photos": total, **split_targets(total)} for total in (200, 350, 500)
            ],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=RECEIPT)
    args = parser.parse_args()
    args.output.write_text(json.dumps(build_plan(), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
