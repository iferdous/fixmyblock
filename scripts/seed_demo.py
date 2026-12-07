"""Seed and verify the pre-loaded Stage 8 demo cases for offline and live use.

Each demo case pairs a privacy-reviewed, EXIF-stripped Wikimedia Commons photo
with a block-level Philadelphia reported location, real OpenCLIP rankings,
measured 730-day wait times from ``docs/measurements/median-table.json`` (or a
live Stage 7 API), and real nearby public reports within 200 m / 90 days.
"""

from __future__ import annotations

import argparse
import json
import math
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from PIL import Image

from backend.app.classify import build_suggestions, load_classifier
from backend.app.config import Settings
from backend.app.history import DEFAULT_NEARBY_DAYS, DEFAULT_RADIUS_M, MINIMUM_CLOSED
from backend.app.routing import PORTAL_CATEGORY_NAMES, RELATED_SUBTYPES, resident_routes
from ml.categories import PHOTO_CATEGORIES
from ml.photo_privacy import checked_jpeg
from pipeline.seed_routing import DIRECTORY as PIPELINE_DIR
from pipeline.seed_routing import read_routes

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "frontend/src/demo-data.json"
DEFAULT_PUBLIC_DIR = ROOT / "frontend/public"
DEFAULT_MEDIAN_TABLE = ROOT / "docs/measurements/median-table.json"
CARTO_URL = "https://phl.carto.com/api/v2/sql"
DEFAULT_MODEL_PATH = Path(
    "/Volumes/SSK/FixMyBlock/models/vit-b-32-laion2b-s34b-b79k/open_clip_model.safetensors"
)
# Match the Stage 7 live /nearby window behavior as of the Stage 7 verification date.
DEFAULT_REFERENCE_AT = "2026-12-05T16:39:16-06:00"


@dataclass(frozen=True)
class DemoSpec:
    id: str
    photo: str
    photo_id: str
    category: str
    zip_code: str
    lat: float
    lon: float
    block_label: str
    caption: str
    source_collection: str
    source_page: str
    source_author: str
    licence_id: str
    licence_url: str
    privacy_note: str


DEMO_SPECS: tuple[DemoSpec, ...] = (
    DemoSpec(
        id="pothole-woodland",
        photo="/demo-photos/pothole-woodland.jpg",
        photo_id="PUB-61002",
        category="pothole",
        zip_code="19143",
        lat=39.934,
        lon=-75.231,
        block_label="Kingsessing Ave & S 61st St block, 19143",
        caption="Open road cavity exposing aggregate in an asphalt travel lane.",
        source_collection="Wikimedia Commons",
        source_page="https://commons.wikimedia.org/wiki/File:2026-09-13_13_08_01_Pothole_revealing_the_original_cement_surface_of_Mercer_County_Route_579_(Bear_Tavern_Road)_in_Ewing_Township,_Mercer_County,_New_Jersey.jpg",
        source_author="Famartin",
        licence_id="CC-BY-SA-4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
        privacy_note="Cleared: road surface close-up, no faces, plates, or EXIF metadata.",
    ),
    DemoSpec(
        id="abandoned-vehicle-south",
        photo="/demo-photos/abandoned-vehicle-south.jpg",
        photo_id="PUB-42015",
        category="abandoned_vehicle",
        zip_code="19148",
        lat=39.922,
        lon=-75.152,
        block_label="S 4th St & Mifflin St block, 19148",
        caption="Damaged sedan with broken windows and missing front fascia.",
        source_collection="Wikimedia Commons",
        source_page="https://commons.wikimedia.org/wiki/File:An_abandoned_Nissan_Bluebird_910_in_Riyadh.jpg",
        source_author="Kskhh",
        licence_id="CC-BY-SA-4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
        privacy_note="Redacted: front plate masked in black, no faces or EXIF metadata.",
    ),
    DemoSpec(
        id="graffiti-bella-vista",
        photo="/demo-photos/graffiti-bella-vista.jpg",
        photo_id="PUB-43016",
        category="graffiti",
        zip_code="19147",
        lat=39.935,
        lon=-75.152,
        block_label="E Passyunk Ave & Tasker St block, 19147",
        caption="Spray-paint tag across an exterior street-level masonry panel.",
        source_collection="Wikimedia Commons",
        source_page="https://commons.wikimedia.org/wiki/File:Graffiti_in_Brussels_(2).jpg",
        source_author="Daniel Naczk",
        licence_id="CC-BY-SA-4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
        privacy_note="Cleared: masonry wall and pavement only, no faces, plates, or EXIF.",
    ),
    DemoSpec(
        id="illegal-dumping-kensington",
        photo="/demo-photos/illegal-dumping-kensington.jpg",
        photo_id="PUB-44004",
        category="illegal_dumping",
        zip_code="19134",
        lat=39.997,
        lon=-75.108,
        block_label="E Allegheny Ave & Kensington Ave block, 19134",
        caption="Discarded mattress and broken furniture piled along a public sidewalk.",
        source_collection="Wikimedia Commons",
        source_page="https://commons.wikimedia.org/wiki/File:D%C3%A9p%C3%B4t_clandestin_rue_d%27Artois_%C3%A0_Saint-Gilles.jpg",
        source_author="Frances Mc Fadden",
        licence_id="CC-BY-SA-3.0",
        licence_url="https://creativecommons.org/licenses/by-sa/3.0/",
        privacy_note="Cleared: no readable house numbers, faces, plates, or EXIF metadata.",
    ),
    DemoSpec(
        id="streetlight-north-philly",
        photo="/demo-photos/streetlight-north-philly.jpg",
        photo_id="PUB-45006",
        category="streetlight",
        zip_code="19122",
        lat=39.982,
        lon=-75.137,
        block_label="N 4th St & Cecil B. Moore Ave block, 19122",
        caption="Damaged streetlamp fixture with cracked and open lower housing.",
        source_collection="Wikimedia Commons",
        source_page="https://commons.wikimedia.org/wiki/File:Prague,_S%C3%ADdli%C5%A1t%C4%9B_%C4%8Cern%C3%BD_Most,_rozbit%C3%A1_lampa_(01).jpg",
        source_author="ŠJů",
        licence_id="CC-BY-4.0",
        licence_url="https://creativecommons.org/licenses/by/4.0/",
        privacy_note="Cleared: lamp head against overcast sky, no faces or EXIF metadata.",
    ),
    DemoSpec(
        id="sidewalk-powelton",
        photo="/demo-photos/sidewalk-powelton.jpg",
        photo_id="PUB-46004",
        category="sidewalk",
        zip_code="19104",
        lat=39.968,
        lon=-75.212,
        block_label="Lancaster Ave & N 45th St block, 19104",
        caption="Concrete sidewalk slab visibly lifted by a street-tree root.",
        source_collection="Wikimedia Commons",
        source_page="https://commons.wikimedia.org/wiki/File:2018-07-07_10_40_00_Sidewalk_uplifted_by_tree_roots_along_South_Overbrook_Avenue_in_Ewing_Township,_Mercer_County,_New_Jersey.jpg",
        source_author="Famartin",
        licence_id="CC-BY-SA-4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
        privacy_note="Cleared: walkway and curb context only, no faces, plates, or EXIF.",
    ),
)


def load_route_catalog() -> dict[str, dict[str, str]]:
    """Return official Philly311 routing metadata keyed by category_id."""
    catalog: dict[str, dict[str, str]] = {}
    for (
        service_name,
        _service_type,
        category_id,
        category_label,
        agency,
        what_happens_next,
        in_scope,
        _reason,
        source_url,
    ) in read_routes(PIPELINE_DIR / "routing.csv"):
        if not in_scope:
            continue
        catalog.setdefault(
            category_id,
            {
                "category": category_id,
                "label": category_label,
                "portal_category": PORTAL_CATEGORY_NAMES.get(category_id, category_label),
                "service_name": service_name,
                "agency": agency,
                "what_happens_next": what_happens_next,
                "official_url": source_url,
            },
        )
    return catalog


def build_history_from_table(table: dict, category: str, zip_code: str, service_name: str) -> dict:
    """Build a WaitTimeResponse-shaped dictionary from docs/measurements/median-table.json."""
    zip_group = next(
        (g for g in table["groups"] if g["category_id"] == category and g["zip_code"] == zip_code),
        None,
    )
    if zip_group is None:
        zip_group = next(
            (
                g
                for g in table.get("sparse_groups", [])
                if g["category_id"] == category and g["zip_code"] == zip_code
            ),
            {"n": 0, "median_days": None, "status": "not_enough_data"},
        )
    city = table["citywide"][category]
    enough = zip_group["n"] >= MINIMUM_CLOSED
    return {
        "window_days": table["window_days"],
        "as_of": table["as_of"],
        "ingested_at": table["ingested_at"],
        "window_start": table["window_start"],
        "window_end": table["window_end"],
        "coverage_complete": table["coverage_complete"],
        "category": category,
        "service_name": service_name,
        "zip_code": zip_code,
        "median_days": zip_group["median_days"] if enough else None,
        "n": zip_group["n"],
        "status": "ok" if enough else "not_enough_data",
        "citywide_median_days": city["median_days"],
        "citywide_n": city["n"],
    }


def _category_sql_pairs(category: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    same_pairs: list[tuple[str, str]] = []
    for name, stype, cat_id, *_rest in read_routes(PIPELINE_DIR / "routing.csv"):
        if _rest[3] and cat_id == category:
            same_pairs.append((name, stype))
    related_pairs = list(RELATED_SUBTYPES.get(category, ()))
    return same_pairs, related_pairs


def _pair_predicate(pairs: list[tuple[str, str]]) -> str:
    if not pairs:
        return "FALSE"
    clauses = [
        "(service_name = '{}' AND service_type = '{}')".format(
            name.replace("'", "''"), stype.replace("'", "''")
        )
        for name, stype in pairs
    ]
    return "(" + " OR ".join(clauses) + ")"


def fetch_carto_nearby(
    lat: float,
    lon: float,
    category: str,
    as_of_iso: str,
    ingested_at_iso: str,
    reference_at: datetime,
) -> dict:
    """Query Philadelphia's public CARTO table using the Stage 2 nearby definition."""
    as_of = datetime.fromisoformat(as_of_iso)
    desired_start = reference_at.astimezone(UTC) - timedelta(days=DEFAULT_NEARBY_DAYS)
    window_end = min(reference_at.astimezone(UTC), as_of.astimezone(UTC))
    coverage_start = datetime(2024, 11, 1, 4, 0, tzinfo=UTC)
    window_start = max(desired_start, coverage_start)
    coverage_complete = desired_start >= coverage_start and reference_at.astimezone(UTC) <= as_of

    same_pairs, related_pairs = _category_sql_pairs(category)
    same_sql = _pair_predicate(same_pairs)
    related_sql = _pair_predicate(related_pairs)
    combined_sql = f"({same_sql} OR {related_sql})"

    sql = f"""
        WITH point AS (
            SELECT ST_SetSRID(ST_MakePoint({lon}, {lat}), 4326)::geography AS geom
        ), matches AS (
            SELECT
                s.service_request_id::text AS service_request_id,
                s.service_name,
                s.service_type,
                s.status,
                s.requested_datetime,
                s.closed_datetime,
                s.zipcode AS zip_code,
                round(lat::numeric, 3)::float8 AS approx_lat,
                round(lon::numeric, 3)::float8 AS approx_lon,
                ST_Distance(
                    ST_SetSRID(ST_MakePoint(s.lon, s.lat), 4326)::geography,
                    point.geom
                ) AS exact_distance_m,
                ({same_sql}) AS is_same
            FROM public_cases_fc AS s
            CROSS JOIN point
            WHERE s.lat IS NOT NULL AND s.lon IS NOT NULL
              AND ST_DWithin(
                    ST_SetSRID(ST_MakePoint(s.lon, s.lat), 4326)::geography,
                    point.geom,
                    {DEFAULT_RADIUS_M}
                  )
              AND s.requested_datetime >= '{window_start.astimezone(UTC).isoformat()}'
              AND s.requested_datetime <= '{window_end.astimezone(UTC).isoformat()}'
              AND {combined_sql}
        )
        SELECT *,
               count(*) OVER () AS total_count,
               count(*) FILTER (WHERE is_same) OVER () AS same_category_count
        FROM matches
        ORDER BY is_same DESC, exact_distance_m, service_request_id
        LIMIT 20
    """
    url = f"{CARTO_URL}?{urllib.parse.urlencode({'q': sql})}"
    req = urllib.request.Request(url, headers={"User-Agent": "FixMyBlock-Philly/0.8"})
    with urllib.request.urlopen(req, timeout=30) as response:
        rows = json.loads(response.read()).get("rows", [])

    total_count = int(rows[0]["total_count"]) if rows else 0
    same_count = int(rows[0]["same_category_count"]) if rows else 0
    same_list = []
    related_list = []
    for row in rows:
        requested = datetime.fromisoformat(row["requested_datetime"].replace("Z", "+00:00"))
        entry = {
            "service_request_id": str(row["service_request_id"]),
            "service_name": row["service_name"],
            "service_type": row["service_type"],
            "status": row["status"],
            "requested_datetime": row["requested_datetime"],
            "closed_datetime": row["closed_datetime"],
            "address": None,
            "zip_code": row["zip_code"],
            "approx_lat": float(row["approx_lat"]),
            "approx_lon": float(row["approx_lon"]),
            "distance_m": round(float(row["exact_distance_m"]) / 10) * 10,
            "days_ago": max(0, (reference_at.astimezone(UTC) - requested).days),
        }
        (same_list if row["is_same"] else related_list).append(entry)

    return {
        "available": True,
        "reason": None,
        "same_category": same_list,
        "related_category": related_list,
        "total_count": total_count,
        "same_category_count": same_count,
        "related_category_count": total_count - same_count,
        "radius_m": DEFAULT_RADIUS_M,
        "days": DEFAULT_NEARBY_DAYS,
        "as_of": as_of_iso,
        "ingested_at": ingested_at_iso,
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "coverage_complete": coverage_complete,
    }


def _http_json(url: str, *, method: str = "GET", body: bytes | None = None, headers=None) -> dict:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read())


def _post_photo(api_url: str, photo_path: Path, lat: float, lon: float) -> dict:
    boundary = "----FixMyBlockSeedBoundary7MA4YWxkTrZu0gW"
    photo_bytes = photo_path.read_bytes()
    parts = [
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="photo"; filename="{photo_path.name}"\r\n'
        "Content-Type: image/jpeg\r\n\r\n".encode(),
        photo_bytes,
        f"\r\n--{boundary}\r\n"
        'Content-Disposition: form-data; name="lat"\r\n\r\n'
        f"{lat}\r\n--{boundary}\r\n"
        'Content-Disposition: form-data; name="lon"\r\n\r\n'
        f"{lon}\r\n--{boundary}--\r\n".encode(),
    ]
    payload = b"".join(parts)
    return _http_json(
        f"{api_url.rstrip('/')}/classify",
        method="POST",
        body=payload,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )


def validate_demo_dataset(dataset: dict, public_dir: Path = DEFAULT_PUBLIC_DIR) -> None:
    """Enforce the Stage 8 demo-photo checklist on a seeded dataset."""
    cases = dataset.get("cases", [])
    if not 6 <= len(cases) <= 8:
        raise ValueError(f"Expected 6-8 demo cases, got {len(cases)}.")
    seen_categories = set()
    for case in cases:
        category = case["category"]
        if category not in PHOTO_CATEGORIES:
            raise ValueError(f"Unsupported demo category: {category}.")
        seen_categories.add(category)

        photo_file = public_dir / case["photo"].lstrip("/")
        if not photo_file.is_file():
            raise ValueError(f"Missing demo photo file: {photo_file}.")
        checked_jpeg(photo_file)

        lat, lon = case["lat"], case["lon"]
        if not (math.isfinite(lat) and math.isfinite(lon) and 39.85 <= lat <= 40.15):
            raise ValueError(f"Demo lat out of Philadelphia bounds for {case['id']}.")
        if not (-75.30 <= lon <= -74.95):
            raise ValueError(f"Demo lon out of Philadelphia bounds for {case['id']}.")

        classify = case["classify"]
        if classify["top_category"] != category:
            raise ValueError(
                f"Demo photo {case['id']} predicted {classify['top_category']} != {category}."
            )
        if len(classify["predictions"]) != 3:
            raise ValueError(f"Demo photo {case['id']} does not have 3 predictions.")

        history = case["history"]
        if history["n"] < MINIMUM_CLOSED or history["status"] != "ok":
            raise ValueError(f"Demo case {case['id']} ZIP median lacks n >= {MINIMUM_CLOSED}.")

        nearby = case["nearby"]
        if not nearby["available"] or nearby["total_count"] < 1:
            raise ValueError(f"Demo case {case['id']} has no nearby public reports.")

        for field in ("source_collection", "source_page", "source_author", "licence_id"):
            if not case.get(field):
                raise ValueError(f"Demo case {case['id']} missing provenance field {field}.")

    if seen_categories != set(PHOTO_CATEGORIES):
        missing = sorted(set(PHOTO_CATEGORIES) - seen_categories)
        raise ValueError(f"Demo cases missing photo categories: {missing}.")


def build_demo_dataset(
    *,
    api_url: str | None = None,
    model_path: Path = DEFAULT_MODEL_PATH,
    public_dir: Path = DEFAULT_PUBLIC_DIR,
    median_table_path: Path = DEFAULT_MEDIAN_TABLE,
    reference_at: datetime | None = None,
) -> dict:
    """Build the full Stage 8 saved demo payload from verified photos and real 311 data."""
    routes_catalog = load_route_catalog()
    routes = resident_routes()
    table = json.loads(median_table_path.read_text(encoding="utf-8"))
    ref_time = reference_at or datetime.fromisoformat(DEFAULT_REFERENCE_AT)

    classifier = None
    if api_url is None:
        settings = Settings(
            model_path=model_path,
            eval_receipt=ROOT / "docs/measurements/train-report-2026-12-05.json",
        )
        classifier = load_classifier(settings)
        if classifier is None:
            raise RuntimeError(f"Could not load OpenCLIP checkpoint from {model_path}.")

    cases = []
    for spec in DEMO_SPECS:
        photo_file = public_dir / spec.photo.lstrip("/")
        checked_jpeg(photo_file)

        if api_url is not None:
            classify = _post_photo(api_url, photo_file, spec.lat, spec.lon)
            # Keep deterministic demo photo IDs across runs.
            classify["photo_id"] = spec.photo_id
            history = _http_json(
                f"{api_url.rstrip('/')}/history?"
                + urllib.parse.urlencode({"category": spec.category, "zip_code": spec.zip_code})
            )
            nearby = _http_json(
                f"{api_url.rstrip('/')}/nearby?"
                + urllib.parse.urlencode(
                    {"category": spec.category, "lat": spec.lat, "lon": spec.lon}
                )
            )
            history_by_category = {
                pred["category"]: _http_json(
                    f"{api_url.rstrip('/')}/history?"
                    + urllib.parse.urlencode(
                        {"category": pred["category"], "zip_code": spec.zip_code}
                    )
                )
                for pred in classify["predictions"]
            }
            nearby_by_category = {
                pred["category"]: _http_json(
                    f"{api_url.rstrip('/')}/nearby?"
                    + urllib.parse.urlencode(
                        {"category": pred["category"], "lat": spec.lat, "lon": spec.lon}
                    )
                )
                for pred in classify["predictions"]
            }
        else:
            with Image.open(photo_file) as image:
                classify_model = build_suggestions(classifier, image.convert("RGB"), routes, 0.0)
            classify = classify_model.model_dump(mode="json")
            classify["photo_id"] = spec.photo_id
            history = build_history_from_table(
                table, spec.category, spec.zip_code, routes_catalog[spec.category]["service_name"]
            )
            nearby = fetch_carto_nearby(
                spec.lat,
                spec.lon,
                spec.category,
                table["as_of"],
                table["ingested_at"],
                ref_time,
            )
            history_by_category = {
                pred["category"]: build_history_from_table(
                    table,
                    pred["category"],
                    spec.zip_code,
                    routes_catalog[pred["category"]]["service_name"],
                )
                for pred in classify["predictions"]
            }
            nearby_by_category = {
                pred["category"]: (
                    nearby
                    if pred["category"] == spec.category
                    else fetch_carto_nearby(
                        spec.lat,
                        spec.lon,
                        pred["category"],
                        table["as_of"],
                        table["ingested_at"],
                        ref_time,
                    )
                )
                for pred in classify["predictions"]
            }

        cases.append(
            {
                "id": spec.id,
                "photo": spec.photo,
                "photo_id": spec.photo_id,
                "category": spec.category,
                "zip_code": spec.zip_code,
                "lat": spec.lat,
                "lon": spec.lon,
                "block_label": spec.block_label,
                "caption": spec.caption,
                "source_collection": spec.source_collection,
                "source_page": spec.source_page,
                "source_author": spec.source_author,
                "licence_id": spec.licence_id,
                "licence_url": spec.licence_url,
                "privacy_note": spec.privacy_note,
                "classify": classify,
                "history": history,
                "nearby": nearby,
                "history_by_category": history_by_category,
                "nearby_by_category": nearby_by_category,
            }
        )

    dataset = {
        "_notice": (
            "Saved Stage 8 demo cases seeded from reviewed public Wikimedia Commons photos, "
            "the Stage 7 OpenCLIP ViT-B/32 classifier, measured Philly311 730-day cohorts, "
            "and public 200 m / 90-day reports. Coordinates are block-level reported locations "
            "in Philadelphia (not photo capture GPS) and serve only as an explicit offline "
            "fallback when the live API is unavailable."
        ),
        "generated_at": ref_time.isoformat(),
        "as_of": table["as_of"],
        "ingested_at": table["ingested_at"],
        "routes": routes_catalog,
        "cases": cases,
    }
    validate_demo_dataset(dataset, public_dir=public_dir)
    return dataset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", help="Optional running Stage 7 API base URL.")
    parser.add_argument("--model-path", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--public-dir", type=Path, default=DEFAULT_PUBLIC_DIR)
    parser.add_argument("--median-table", type=Path, default=DEFAULT_MEDIAN_TABLE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--reference-at", default=DEFAULT_REFERENCE_AT)
    args = parser.parse_args()

    dataset = build_demo_dataset(
        api_url=args.api_url,
        model_path=args.model_path,
        public_dir=args.public_dir,
        median_table_path=args.median_table,
        reference_at=datetime.fromisoformat(args.reference_at),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dataset, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(dataset['cases'])} verified demo cases to {args.output}")


if __name__ == "__main__":
    main()
