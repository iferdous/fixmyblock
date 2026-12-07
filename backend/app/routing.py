"""Resident routes and related cases from the reviewed Stage 1 map."""

from dataclasses import dataclass
from pathlib import Path

from pipeline.seed_routing import DIRECTORY, read_routes

# These Street Defect subtypes can describe a nearby road-surface opening or dip.
# Keep them out of the pothole closure cohort and label them as related on the map.
RELATED_SUBTYPES = {
    "pothole": (
        ("Street Defect", "Cave-In Repair"),
        ("Street Defect", "Depression"),
        ("Street Defect", "Ditch Repair"),
    ),
}


# Exact category labels in Philly311's PublicStuff / Accela web portal (docs/link-out.md).
PORTAL_CATEGORY_NAMES = {
    "pothole": "Pothole Repair",
    "abandoned_vehicle": "Abandoned Automobile",
    "graffiti": "Graffiti Removal Request",
    "illegal_dumping": "Illegal Dumping",
    "streetlight": "Street Light Out",
    "sidewalk": "Dangerous Sidewalk",
    "missed_trash": "Rubbish Collection",
    "vacant_lot": "Vacant Lot Clean Up",
}


@dataclass(frozen=True)
class ResidentRoute:
    service_name: str
    agency: str
    what_happens_next: str
    portal_category: str = ""
    source_url: str = ""


def official_report_url(form_url: str) -> str:
    """Return the configured Philly311 form URL for resident link-out.

    FixMyBlock does NOT call a 311 submission API, does NOT submit forms on a
    resident's behalf, does NOT create accounts, and does NOT store contact info
    or credentials. The verified PublicStuff portal does not accept URL category
    pre-fill parameters, so the UI opens the portal and pairs it with a
    copy-category-name button.
    """
    return form_url


def resident_routes(path: Path = DIRECTORY / "routing.csv") -> dict[str, ResidentRoute]:
    routes = {}
    for name, _, category_id, label, agency, next_step, in_scope, _, source_url in read_routes(
        path
    ):
        if not in_scope:
            continue
        portal_name = PORTAL_CATEGORY_NAMES.get(category_id, label)
        route = ResidentRoute(name, agency, next_step, portal_name, source_url)
        existing = routes.setdefault(category_id, route)
        if route != existing:
            raise ValueError(f"In-scope subtypes disagree on the resident route for {category_id}.")
    return routes
