"""Time the real Stage 7 HTTP routes and save an aggregate-only receipt."""

import argparse
import json
import math
import os
import platform
import re
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter
from zoneinfo import ZoneInfo

import httpx

ROUNDS = 20


def measure(call):
    durations = []
    for _ in range(ROUNDS):
        start = perf_counter()
        response = call()
        durations.append((perf_counter() - start) * 1000)
        response.raise_for_status()
    timings = sorted(durations)
    return {
        "n": len(timings),
        "p50_ms": round(median(timings), 3),
        "p95_ms": round(timings[math.ceil(len(timings) * 0.95) - 1], 3),
    }, response.json()


def run(args):
    photo = args.photo.read_bytes()
    with httpx.Client(base_url=args.url, timeout=15, trust_env=False) as client:
        health = client.get("/health").raise_for_status().json()
        if not health["model_ready"]:
            raise RuntimeError("The pinned classifier is unavailable.")
        if args.nearby is not None and health["db"] != "ok":
            raise RuntimeError("The restored history database is unavailable.")
        timing, prediction = measure(
            lambda: client.post("/classify", files={"photo": ("demo.jpg", photo, "image/jpeg")})
        )
        if prediction["top_category"] != "pothole" or prediction["eval_n"] != 30:
            raise RuntimeError("The reviewed demo did not yield the expected measured suggestion.")
        receipt = {
            "measured_at": datetime.now(ZoneInfo("America/Chicago")).isoformat(timespec="seconds"),
            "revision": os.environ.get("GITHUB_SHA"),
            "system": platform.system(),
            "architecture": platform.machine(),
            "cpu": os.environ.get("STAGE7_CPU_NAME") or platform.processor() or None,
            "model_version": prediction["model_version"],
            "classify": timing
            | {
                "example_category": prediction["top_category"],
                "eval_n": prediction["eval_n"],
                "requires_confirmation": prediction["requires_confirmation"],
                "p50_target_ms": 2000,
                "p95_target_ms": 5000,
            },
        }
        if args.nearby is not None:
            lat, lon = args.nearby
            timing, result = measure(
                lambda: client.get(
                    "/nearby", params={"lat": lat, "lon": lon, "category": "pothole"}
                )
            )
            if not result["available"] or result["total_count"] < 1:
                raise RuntimeError("Select a covered public example with at least one nearby case.")
            receipt["nearby"] = timing | {
                "p95_target_ms": 500,
                "as_of": result["as_of"],
                "available": result["available"],
                "coverage_complete": result["coverage_complete"],
                "total_count": result["total_count"],
                "same_category_count": result["same_category_count"],
                "related_category_count": result["related_category_count"],
                "radius_m": result["radius_m"],
                "days": result["days"],
            }
            history_query = {"category": "pothole", "zip_code": "19143"}
            # Prime the snapshot-scoped cache before the timed history requests.
            client.get("/history", params=history_query).raise_for_status()
            timing, data = measure(lambda: client.get("/history", params=history_query))
            receipt["history_cached"] = timing | {
                "p95_target_ms": 500,
                "zip_code": data["zip_code"],
                "median_days": data["median_days"],
                "closures": data["n"],
                "citywide_median_days": data["citywide_median_days"],
                "citywide_closures": data["citywide_n"],
                "as_of": data["as_of"],
            }

    startup = re.findall(r"Classifier ready .*? startup_ms=(\d+\.\d+)", args.log.read_text())
    if len(startup) != 1:
        raise RuntimeError("Expected one measured model load in the server log.")
    receipt["model_startup"] = {"n": len(startup), "ms": float(startup[0])}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as output:
        json.dump(receipt, output, indent=2)
        output.write("\n")

    for endpoint in ("classify", "nearby", "history_cached"):
        if endpoint not in receipt:
            continue
        result = receipt[endpoint]
        for percentile in ("p50", "p95"):
            target = result.get(f"{percentile}_target_ms")
            if target is not None and result[f"{percentile}_ms"] >= target:
                raise RuntimeError(f"{endpoint} exceeded its {percentile} latency target.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--photo", required=True, type=Path)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--nearby", type=float, nargs=2, metavar=("LAT", "LON"))
    run(parser.parse_args())


if __name__ == "__main__":
    main()
