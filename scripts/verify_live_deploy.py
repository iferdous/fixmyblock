"""Measure Stage 12 live API latency, CORS headers, and dependency health once deployed."""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from time import perf_counter

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEMO_PHOTO = ROOT / "frontend/public/demo-photos/pothole-woodland.jpg"


def summarize_durations(durations_ms: list[float]) -> dict[str, float | int]:
    """Compute exact n, p50_ms, and nearest-rank p95_ms from sorted durations."""
    if not durations_ms:
        raise ValueError("Expected at least one measured duration.")
    ordered = sorted(durations_ms)
    p95_index = math.ceil(len(ordered) * 0.95) - 1
    return {
        "n": len(ordered),
        "p50_ms": round(median(ordered), 2),
        "p95_ms": round(ordered[p95_index], 2),
    }


def validate_cors_origin(allow_origin_header: str | None, expected_origin: str) -> bool:
    """Confirm Access-Control-Allow-Origin matches the explicit frontend origin and not '*'."""
    if not allow_origin_header or allow_origin_header.strip() == "*":
        return False
    return allow_origin_header.strip().rstrip("/") == expected_origin.strip().rstrip("/")


def time_calls(call, rounds: int) -> tuple[dict[str, float | int], dict]:
    """Run sequential requests and return latency percentiles alongside the last JSON body."""
    durations: list[float] = []
    last_json: dict = {}
    for _ in range(rounds):
        start = perf_counter()
        response = call()
        durations.append((perf_counter() - start) * 1000)
        response.raise_for_status()
        last_json = response.json()
    return summarize_durations(durations), last_json


def run_probe(
    *,
    api_url: str,
    frontend_origin: str | None,
    photo_path: Path,
    rounds: int,
    lat: float,
    lon: float,
    zip_code: str,
) -> dict:
    """Probe the live Stage 12 API and return a structured measurement receipt."""
    photo_bytes = photo_path.read_bytes()
    base = api_url.rstrip("/")
    with httpx.Client(base_url=base, timeout=30.0, trust_env=False) as client:
        health_headers = {"Origin": frontend_origin} if frontend_origin else {}
        health_resp = client.get("/health", headers=health_headers).raise_for_status()
        health = health_resp.json()

        cors_ok: bool | None = None
        if frontend_origin:
            cors_ok = validate_cors_origin(
                health_resp.headers.get("access-control-allow-origin"),
                frontend_origin,
            )
            if not cors_ok:
                raise RuntimeError(
                    "CORS check failed: Access-Control-Allow-Origin was missing, '*', "
                    "or mismatched."
                )

        if not health.get("model_ready"):
            raise RuntimeError("Live /health reports model_ready=false.")
        if health.get("db") != "ok":
            raise RuntimeError("Live /health reports db != 'ok'.")

        classify_timing, classify_body = time_calls(
            lambda: client.post(
                "/classify", files={"photo": ("demo.jpg", photo_bytes, "image/jpeg")}
            ),
            rounds=rounds,
        )
        nearby_timing, nearby_body = time_calls(
            lambda: client.get("/nearby", params={"category": "pothole", "lat": lat, "lon": lon}),
            rounds=rounds,
        )
        history_timing, history_body = time_calls(
            lambda: client.get("/history", params={"category": "pothole", "zip_code": zip_code}),
            rounds=rounds,
        )

    return {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "api_url": base,
        "frontend_origin": frontend_origin,
        "cors_ok": cors_ok,
        "health": health,
        "classify": classify_timing
        | {
            "top_category": classify_body.get("top_category"),
            "eval_n": classify_body.get("eval_n"),
            "p50_target_ms": 2000,
            "p95_target_ms": 5000,
        },
        "nearby": nearby_timing
        | {
            "total_count": nearby_body.get("total_count"),
            "p95_target_ms": 500,
        },
        "history": history_timing
        | {
            "zip_code": zip_code,
            "median_days": history_body.get("median_days"),
            "n": history_body.get("n"),
            "p95_target_ms": 500,
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", required=True, help="Deployed API base URL")
    parser.add_argument("--frontend-origin", help="Deployed frontend origin for strict CORS check")
    parser.add_argument("--photo", type=Path, default=DEFAULT_DEMO_PHOTO)
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--lat", type=float, default=39.934)
    parser.add_argument("--lon", type=float, default=-75.231)
    parser.add_argument("--zip-code", default="19143")
    parser.add_argument("--output", type=Path, help="Optional JSON receipt output path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    receipt = run_probe(
        api_url=args.api_url,
        frontend_origin=args.frontend_origin,
        photo_path=args.photo,
        rounds=args.rounds,
        lat=args.lat,
        lon=args.lon,
        zip_code=args.zip_code,
    )
    rendered = json.dumps(receipt, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
