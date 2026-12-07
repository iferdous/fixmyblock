"""Measure 730-day median coverage (n >= 10) across 10 randomly sampled Philadelphia ZIPs."""

from __future__ import annotations

import argparse
import json
import random
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from backend.app.history import MINIMUM_CLOSED
from pipeline.seed_routing import DIRECTORY as PIPELINE_DIR
from pipeline.seed_routing import read_routes

ROOT = Path(__file__).resolve().parents[1]
CARTO_URL = "https://phl.carto.com/api/v2/sql"
DEFAULT_MEDIAN_TABLE = ROOT / "docs/measurements/median-table.json"
DEFAULT_OUTPUT = ROOT / "docs/measurements/zip-coverage-2026-12-05.json"

# Standard 5-digit Philadelphia residential/commercial ZIPs (seed=42 selects 10 unflagged ZIPs).
PHILLY_ZIPS = (
    "19102",
    "19103",
    "19104",
    "19106",
    "19107",
    "19111",
    "19114",
    "19115",
    "19116",
    "19118",
    "19119",
    "19120",
    "19121",
    "19122",
    "19123",
    "19124",
    "19125",
    "19126",
    "19127",
    "19128",
    "19129",
    "19130",
    "19131",
    "19132",
    "19133",
    "19134",
    "19135",
    "19136",
    "19137",
    "19138",
    "19139",
    "19140",
    "19141",
    "19142",
    "19143",
    "19144",
    "19145",
    "19146",
    "19147",
    "19148",
    "19149",
    "19150",
    "19151",
    "19152",
    "19153",
    "19154",
)


def sample_zips(seed: int = 42, count: int = 10) -> list[str]:
    rng = random.Random(seed)
    return sorted(rng.sample(PHILLY_ZIPS, count))


def query_zip_coverage(zips: list[str], median_table_path: Path = DEFAULT_MEDIAN_TABLE) -> dict:
    table = json.loads(median_table_path.read_text(encoding="utf-8"))
    window_start = table["window_start"]
    window_end = table["window_end"]
    updated_through = table["source_updated_through"]

    routes = read_routes(PIPELINE_DIR / "routing.csv")
    in_scope_pairs = [(name, stype, cat_id) for name, stype, cat_id, *rest in routes if rest[3]]
    categories = sorted({cat_id for _, _, cat_id in in_scope_pairs})

    case_branches = " ".join(
        f"WHEN service_name = '{name.replace(chr(39), chr(39) * 2)}' "
        f"AND service_type = '{stype.replace(chr(39), chr(39) * 2)}' THEN '{cat_id}'"
        for name, stype, cat_id in in_scope_pairs
    )
    zip_list = ", ".join(f"'{z}'" for z in zips)
    sql = f"""
        SELECT
            zipcode AS zip_code,
            CASE {case_branches} END AS category_id,
            count(*) FILTER (
                WHERE status = 'Closed'
                  AND closed_datetime >= requested_datetime
                  AND closed_datetime <= '{updated_through}'
            ) AS n
        FROM public_cases_fc
        WHERE zipcode IN ({zip_list})
          AND requested_datetime >= '{window_start}'
          AND requested_datetime <= '{window_end}'
          AND (CASE {case_branches} END) IS NOT NULL
        GROUP BY zipcode, category_id
        ORDER BY zipcode, category_id
    """
    url = f"{CARTO_URL}?{urllib.parse.urlencode({'q': sql})}"
    req = urllib.request.Request(url, headers={"User-Agent": "FixMyBlock-Philly/0.10"})
    with urllib.request.urlopen(req, timeout=30) as response:
        rows = json.loads(response.read()).get("rows", [])

    counts = {(row["zip_code"], row["category_id"]): int(row["n"]) for row in rows}
    pairs = []
    usable = 0
    sparse = 0
    zero = 0
    for zip_code in zips:
        for category_id in categories:
            n = counts.get((zip_code, category_id), 0)
            status = "ok" if n >= MINIMUM_CLOSED else "not_enough_data"
            if status == "ok":
                usable += 1
            elif n > 0:
                sparse += 1
            else:
                zero += 1
            pairs.append(
                {
                    "zip_code": zip_code,
                    "category_id": category_id,
                    "n": n,
                    "status": status,
                }
            )

    total_pairs = len(pairs)
    return {
        "measured_at": datetime.now(ZoneInfo("America/Chicago")).isoformat(timespec="seconds"),
        "seed": 42,
        "minimum_closed": MINIMUM_CLOSED,
        "window_days": table["window_days"],
        "as_of": table["as_of"],
        "sampled_zips": zips,
        "categories": categories,
        "total_pairs": total_pairs,
        "usable_pairs": usable,
        "sparse_pairs_nonzero": sparse,
        "zero_pairs": zero,
        "coverage_ratio": round(usable / total_pairs, 4),
        "citywide_snapshot": {
            "eligible_zip_groups": table["eligible_zip_groups"],
            "sparse_zip_groups": table["sparse_zip_groups"],
        },
        "pairs": pairs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    zips = sample_zips(args.seed, args.count)
    receipt = query_zip_coverage(zips)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(
        f"Coverage across {args.count} sampled ZIPs: "
        f"{receipt['usable_pairs']}/{receipt['total_pairs']} pairs with n >= {MINIMUM_CLOSED} "
        f"({receipt['coverage_ratio']:.1%})"
    )


if __name__ == "__main__":
    main()
