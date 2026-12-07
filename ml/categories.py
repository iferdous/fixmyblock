"""Versioned photo labels backed by the city's verified route IDs."""

TAXONOMY_VERSION = "philly-photo-v1"
PHOTO_CATEGORIES = {
    "pothole": "Pothole Repair",
    "abandoned_vehicle": "Abandoned Vehicle",
    "graffiti": "Graffiti Removal",
    "illegal_dumping": "Illegal Dumping",
    "streetlight": "Street Light Outage",
    "sidewalk": "Dangerous Sidewalk",
}
CONTEXT_ONLY_ROUTE_IDS = frozenset({"missed_trash", "vacant_lot"})
