"""Evaluate one public photo cohort with the single-prompt and ensemble methods."""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
from collections import Counter
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from time import perf_counter
from zoneinfo import ZoneInfo

import torch

from .categories import PHOTO_CATEGORIES, TAXONOMY_VERSION
from .clip import (
    CHECKPOINT_NAME,
    CHECKPOINT_REPO,
    CHECKPOINT_REVISION,
    CHECKPOINT_SHA256,
    classify_photo,
    encode_photo,
    encode_prompts,
    load_model,
    rank_photo,
)
from .eval_metrics import summarize_rankings
from .prompts import CLIP_MODEL, CLIP_PRETRAINED, PROMPT_VERSIONS
from .public_manifest import read_public_manifest, summarize, verify_images

__all__ = ["classify_photo", "encode_prompts", "evaluate", "load_model"]

METHODS = ("single", "ensemble")


def approved_rows(rows: list[dict], categories: tuple[str, ...]) -> list[dict]:
    eligible = [
        row
        for row in rows
        if row["review_status"] == "accepted" and row["pool"] in {"baseline", "challenge"}
    ]
    counts = Counter(row["category"] for row in eligible if row["pool"] == "baseline")
    if not 50 <= sum(counts.values()) <= 100 or any(
        not 6 <= counts[key] <= 12 for key in categories
    ):
        raise ValueError("The Stage 4 baseline needs 50–100 photos and 6–12 per category.")
    return sorted(eligible, key=lambda row: row["photo_id"])


def evaluate(model, preprocess, tokenizer, prompt_lists: dict, rows: list[dict], images: Path):
    """Encode each image once and compare prompt methods on identical inputs."""
    categories = tuple(prompt_lists)
    prompt_sets = {
        "single": {key: (texts[0],) for key, texts in prompt_lists.items()},
        "ensemble": prompt_lists,
    }
    embeddings = {
        method: encode_prompts(model, tokenizer, prompts) for method, prompts in prompt_sets.items()
    }
    predictions = {method: [] for method in METHODS}
    elapsed = []
    for row in rows:
        start = perf_counter()
        vector = encode_photo(model, preprocess, images / row["filename"])
        ranked = rank_photo(model, vector, embeddings["ensemble"])
        elapsed.append((perf_counter() - start) * 1000)
        rankings = {"ensemble": ranked, "single": rank_photo(model, vector, embeddings["single"])}
        for method, ranking in rankings.items():
            predictions[method].append(
                {key: row[key] for key in ("photo_id", "category", "pool", "group_id")}
                | {"ranking": ranking}
            )
    metrics = {method: summarize_rankings(predictions[method], categories) for method in METHODS}
    return metrics, predictions, elapsed


def timing(elapsed: list[float]) -> dict:
    ordered = sorted(elapsed)
    return {
        "n": len(elapsed),
        "first_ms": round(elapsed[0], 2),
        "mean_ms": round(mean(elapsed), 2),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 2),
    }


def _percent(rate: float | None) -> str:
    return "—" if rate is None else f"{rate:.1%}"


def markdown(receipt: dict) -> str:
    single, ensemble = (receipt["results"][key] for key in METHODS)
    n = ensemble["n"]
    labels = receipt["category_labels"]
    table = [
        "# FixMyBlock zero-shot baseline",
        "",
        f"Measured {receipt['measured_at'][:10]} with `{receipt['model']['architecture']}` and "
        f"`{receipt['model']['pretrained']}` using prompts `{receipt['prompt_version']}`.",
        "",
        f"The baseline contains **{n} manually reviewed photos** from "
        f"{receipt['cohort']['accepted_by_pool']['baseline']['scenes']} scenes. "
        "The source counts and exact checkpoint are in the JSON receipt.",
        "",
        "| Method | Top-1 | Top-3 |",
        "| --- | ---: | ---: |",
    ]
    for name, result in [("Single prompt", single), ("Ensemble", ensemble)]:
        one, three = result["top1"], result["top3"]
        table.append(
            f"| {name} | {_percent(one['accuracy'])} ({one['correct']}/{n}) | "
            f"{_percent(three['accuracy'])} ({three['correct']}/{n}) |"
        )
    table.extend(
        [
            "",
            "## Ensemble by category",
            "",
            "| Actual category | n | Precision | Recall | F1 |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for key, metrics in ensemble["per_category"].items():
        precision, recall, f1 = [
            _percent(metrics[metric]) for metric in ("precision", "recall", "f1")
        ]
        table.append(f"| {labels[key]} | {metrics['n']} | {precision} | {recall} | {f1} |")
    table.extend(
        [
            "",
            "## Ensemble confusion matrix",
            "",
            "Rows are actual categories. Columns are Top-1 predictions.",
            "",
            "| Actual / predicted | " + " | ".join(labels.values()) + " |",
            "| --- | " + " | ".join(["---:"] * len(labels)) + " |",
        ]
    )
    for key, counts in ensemble["confusion_matrix"].items():
        table.append(f"| {labels[key]} | " + " | ".join(str(counts[col]) for col in labels) + " |")
    table.extend(["", "## Most frequent ensemble errors", ""])
    for error in ensemble["common_confusions"][:3]:
        table.append(
            f"- {labels[error['actual']]} → {labels[error['predicted']]} ({error['count']})"
        )
    if not ensemble["common_confusions"]:
        table.append("Every baseline photo had the correct Top-1 prediction.")
    table.extend(["", "## Unsupported controls", ""])
    challenge = ensemble["challenge"]
    breakdown = ", ".join(
        f"{labels[key]} {count}" for key, count in challenge["forced_top1_counts"].items() if count
    )
    table.append(
        f"The ensemble forced a supported label for each of {challenge['n']} unsupported controls"
        + (f" ({breakdown})." if breakdown else ".")
        + " These results are outside the accuracy denominator."
    )
    latency = receipt["timing"]
    inference = latency["ensemble_photo"]
    table.extend(
        [
            "",
            "## CPU latency",
            "",
            f"On {receipt['environment']['architecture']} {receipt['environment']['system']} "
            f"with {receipt['environment']['torch_threads']} Torch threads, checkpoint "
            f"verification and model load took {latency['model_load_seconds']:.2f} s. "
            f"First-photo inference took {inference['first_ms']:.1f} ms. After prompt encoding, "
            "image preparation, encoding, and ensemble ranking averaged "
            f"{inference['mean_ms']:.1f} "
            f"ms per photo, with p95 {inference['p95_ms']:.1f} ms (n={inference['n']}).",
            "",
            "The samples are a small selected public cohort. The scores depend on the candidate "
            "labels and should be displayed as uncalibrated match scores.",
        ]
    )
    return "\n".join(table) + "\n"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--private-output", type=Path, required=True)
    parser.add_argument("--prompts", choices=PROMPT_VERSIONS, default="v1")
    parser.add_argument("--model", choices=(CLIP_MODEL,), default=CLIP_MODEL)
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--threads", type=int, choices=range(1, 17), default=2)
    args = parser.parse_args()
    prompts = PROMPT_VERSIONS[args.prompts]
    try:
        rows = read_public_manifest(args.manifest)
        evaluated = approved_rows(rows, tuple(prompts))
        verify_images(rows, args.images)
        torch.set_num_threads(args.threads)
        torch.use_deterministic_algorithms(True)
        started = perf_counter()
        model, preprocess, tokenizer = load_model(
            args.model, CLIP_PRETRAINED, checkpoint=args.checkpoint
        )
        load_seconds = perf_counter() - started
        results, predictions, elapsed = evaluate(
            model, preprocess, tokenizer, prompts, evaluated, args.images
        )
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    baseline = [row for row in evaluated if row["pool"] == "baseline"]
    measured_at = datetime.now(ZoneInfo("America/Chicago")).isoformat(timespec="seconds")
    receipt = {
        "measured_at": measured_at,
        "revision": os.environ.get("GITHUB_SHA"),
        "taxonomy": TAXONOMY_VERSION,
        "category_labels": PHOTO_CATEGORIES,
        "prompt_version": args.prompts,
        "prompt_sha256": _digest(json.dumps(prompts, sort_keys=True).encode()),
        "manifest_sha256": _digest(args.manifest.read_bytes()),
        "model": {
            "architecture": args.model,
            "pretrained": CLIP_PRETRAINED,
            "hub_repository": CHECKPOINT_REPO,
            "hub_revision": CHECKPOINT_REVISION,
            "filename": CHECKPOINT_NAME,
            "sha256": CHECKPOINT_SHA256,
        },
        "environment": {
            "system": platform.system(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
            "torch": torch.__version__,
            "open_clip": version("open_clip_torch"),
            "pillow": version("pillow"),
            "torch_threads": torch.get_num_threads(),
        },
        "cohort": summarize(rows)
        | {
            "baseline_sources": dict(Counter(row["source_collection"] for row in baseline)),
            "baseline_licences": dict(Counter(row["licence_id"] for row in baseline)),
        },
        "results": results,
        "timing": {"model_load_seconds": round(load_seconds, 3), "ensemble_photo": timing(elapsed)},
    }
    args.output.mkdir(parents=True, exist_ok=True)
    args.private_output.mkdir(parents=True, exist_ok=True)
    stem = f"eval-zero-shot-{measured_at[:10]}"
    (args.output / f"{stem}.json").write_text(json.dumps(receipt, indent=2) + "\n")
    (args.output / f"{stem}.md").write_text(markdown(receipt))
    (args.private_output / "predictions.json").write_text(json.dumps(predictions, indent=2) + "\n")
    print(f"Scored {len(baseline)} baseline photos and {len(evaluated) - len(baseline)} controls.")


if __name__ == "__main__":
    main()
