"""Compare frozen and adapted OpenCLIP on a sealed independent photo study."""

import argparse
import json
import os
import platform
from datetime import datetime
from pathlib import Path
from statistics import mean
from time import perf_counter
from zoneinfo import ZoneInfo

import torch
from safetensors.torch import save_file
from torch.nn import functional as F

from .abstention import CONTROL_PROMPTS, choose_rule, rule_metrics
from .clip import CHECKPOINT_SHA256, encode_prompts, load_model, photo_batch
from .datasets import SEED
from .eval_metrics import summarize_rankings
from .model_study import (
    CATEGORIES,
    MIN_TRAIN_PER_CATEGORY,
    counts_by_role,
    freeze_study,
    included,
    load_study,
    verify_independence,
)
from .photo_split import _sha256, _write_json
from .prompts import CLIP_MODEL, CLIP_PRETRAINED, PROMPT_V1
from .train import (
    MAX_PUBLIC_TOP1_DROP,
    MIN_TEST_GAIN,
    MIN_TEST_TOP3,
    MIN_VAL_GAIN,
    augment_photo,
    clip_logits,
    fit_probe,
    fit_projection,
    probe_logits,
)

QUALITY_FLAG = 0.05


class FrozenCLIP:
    def __init__(self, checkpoint: Path):
        self.model, self.preprocess, tokenizer = load_model(
            CLIP_MODEL, CLIP_PRETRAINED, checkpoint=checkpoint
        )
        self.model.requires_grad_(False)
        named = dict(self.model.named_parameters())
        self.projection = named["visual.proj"].detach()
        if self.model.visual.pool_type != "tok" or self.projection.shape != (768, 512):
            raise ValueError("Unexpected vision architecture for the pinned ViT-B/32 checkpoint.")
        self.text = torch.stack(tuple(encode_prompts(self.model, tokenizer, PROMPT_V1).values()))
        self.controls = torch.stack(
            tuple(encode_prompts(self.model, tokenizer, CONTROL_PROMPTS).values())
        )
        self.scale = self.model.logit_scale.detach().exp()

    @torch.no_grad()
    def features(self, rows: list[dict], images: Path, *, augmented: bool = False) -> torch.Tensor:
        if not rows:
            return self.projection.new_empty((0, self.projection.shape[0]))
        output = []
        for index, row in enumerate(rows):
            image = photo_batch(
                self.model,
                self.preprocess,
                images / row["filename"],
                augment=augment_photo if augmented else None,
            )
            result = self.model.visual.forward_intermediates(
                image,
                indices=1,
                normalize_intermediates=True,
                intermediates_only=True,
                output_extra_tokens=True,
            )
            pooled = result["image_intermediates_prefix"][0][:, 0]
            if index == 0:
                torch.testing.assert_close(pooled @ self.projection, self.model.encode_image(image))
            output.append(pooled[0])
        return torch.stack(output)

    def logits(self, features, method="zero_shot", weights=None):
        if method == "linear_probe":
            return probe_logits(F.normalize(features @ self.projection, dim=-1), weights)
        projection = self.projection if weights is None else weights["projection"]
        return clip_logits(features, projection, self.text, self.scale)

    def margins(self, features):
        embeds = F.normalize(features @ self.projection, dim=-1)
        return ((embeds @ self.text.T).amax(1) - (embeds @ self.controls.T).amax(1)).tolist()


def predictions(rows: list[dict], logits: torch.Tensor, margins=None) -> list[dict]:
    result = []
    for index, (row, scores) in enumerate(zip(rows, logits.softmax(dim=1).tolist(), strict=True)):
        ranking = sorted(zip(CATEGORIES, scores, strict=True), key=lambda pair: (-pair[1], pair[0]))
        result.append(
            {
                "photo_id": row["photo_id"],
                "category": row["category"],
                "pool": "challenge" if row["category"] == "unsupported" else "baseline",
                "match_score": ranking[0][1],
                "rank_margin": ranking[0][1] - ranking[1][1],
                "contrast_margin": margins[index] if margins is not None else None,
                "ranking": ranking,
            }
        )
    return result


def results(rows: list[dict]) -> dict | None:
    supported = [row for row in rows if row["pool"] == "baseline"]
    if not supported:
        return None
    summary = summarize_rankings(rows, CATEGORIES)
    avg = mean(row["match_score"] for row in supported)
    summary["match_score"] = {
        "mean_top1": avg,
        "minus_top1_accuracy": avg - summary["top1"]["accuracy"],
    }
    return summary


def targets(rows):
    return torch.tensor([CATEGORIES.index(row["category"]) for row in rows], dtype=torch.long)


def comparable(primary: dict, baseline: dict, gain: float) -> bool:
    return primary["top1"]["accuracy"] - baseline["top1"]["accuracy"] + 1e-12 >= gain


def _qualifying_flags(train_predictions: list[dict], trained_rows: list[dict]) -> list[dict]:
    evidence = {row["photo_id"]: row["evidence"] for row in trained_rows}
    flags = []
    for row in train_predictions:
        score = dict(row["ranking"])[row["category"]]
        if score < QUALITY_FLAG:
            flags.append(
                {
                    "photo_id": row["photo_id"],
                    "category": row["category"],
                    "own_label_score": score,
                    "evidence": evidence[row["photo_id"]],
                }
            )
    return flags


def _reviewed(flags: list[dict], quality_review: Path | None, fingerprint: str) -> bool:
    if not flags:
        return True
    if quality_review is None:
        return False
    review = json.loads(quality_review.read_text())
    confirmed = review.get("confirmed", {})
    return (
        review.get("study_sha256") == fingerprint
        and isinstance(confirmed, dict)
        and confirmed.keys() == {row["photo_id"] for row in flags}
        and all(
            isinstance(reason, str) and len(reason.strip()) > 8 for reason in confirmed.values()
        )
    )


def choose_challenger(model, roles, train, validation, val_metrics, images, output, may_fit):
    method, weights = "zero_shot", None
    ladder = []
    if not may_fit:
        return method, weights, ladder
    fit_y = targets(roles["train"])
    val_known = [i for i, row in enumerate(roles["val"]) if row["category"] != "unsupported"]
    val_y = targets([roles["val"][i] for i in val_known])

    start = perf_counter()
    probe = fit_probe(F.normalize(train @ model.projection, dim=-1), fit_y, len(CATEGORIES))
    metrics = results(predictions(roles["val"], model.logits(validation, "linear_probe", probe)))
    probe_path = output / "linear_probe.safetensors"
    save_file(probe, probe_path)
    ladder.append(
        {
            "method": "linear_probe",
            "c": 1.0,
            "weights_sha256": _sha256(probe_path),
            "wall_seconds": round(perf_counter() - start, 3),
            "validation": metrics,
        }
    )
    if comparable(metrics, val_metrics, MIN_VAL_GAIN):
        return "linear_probe", probe, ladder

    start = perf_counter()
    variants = [model.features(roles["train"], images, augmented=True) for _ in range(2)]
    projection, epochs, best = fit_projection(
        (torch.cat([train, *variants]), fit_y.repeat(3)),
        (validation[val_known], val_y),
        model.projection,
        model.text,
        model.scale,
    )
    metrics = results(predictions(roles["val"], model.logits(validation, "projection", projection)))
    projection_path = output / "projection.safetensors"
    save_file(projection, projection_path)
    ladder.append(
        {
            "method": "projection",
            "weights_sha256": _sha256(projection_path),
            "lr": 0.0001,
            "weight_decay": 0.01,
            "distance_penalty": 0.1,
            "batch_size": 32,
            "wall_seconds": round(perf_counter() - start, 3),
            "best_epoch": best,
            "epochs": epochs,
            "validation": metrics,
        }
    )
    if comparable(metrics, val_metrics, MIN_VAL_GAIN):
        return "projection", projection, ladder
    return method, weights, ladder


def run(args) -> None:
    torch.set_num_threads(2)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    baseline = json.loads(args.baseline_receipt.read_text())
    if not (args.study / "study.lock.json").exists():
        freeze_study(args.study, args.baseline, baseline["manifest_sha256"])
    else:
        verify_independence(
            args.study,
            included(args.study / "public_eval.csv"),
            args.baseline,
            baseline["manifest_sha256"],
        )
    roles, fingerprint = load_study(args.study)
    args.output.mkdir(parents=True, exist_ok=True)
    args.private_output.mkdir(parents=True, exist_ok=True)
    if (args.output / "stage6-study.json").exists():
        raise FileExistsError("This evaluation output already has a locked test result.")
    images = args.study / "images"
    model = FrozenCLIP(args.checkpoint)
    training = model.features(roles["train"], images)
    validation = model.features(roles["val"], images)
    save_file(
        {
            "train": F.normalize(training @ model.projection, dim=-1),
            "validation": F.normalize(validation @ model.projection, dim=-1),
        },
        args.private_output / "frozen-embeddings.safetensors",
    )
    val_scores = predictions(roles["val"], model.logits(validation), model.margins(validation))
    val_metrics = results(val_scores)
    train_scores = predictions(roles["train"], model.logits(training))
    flags = _qualifying_flags(train_scores, roles["train"])
    _write_json(args.private_output / "training-flags.json", {"flags": flags})
    amounts = counts_by_role(roles)
    enough = (
        min(amounts["train"][key] for key in CATEGORIES) >= MIN_TRAIN_PER_CATEGORY
        and min(amounts["val"][key] for key in CATEGORIES) >= 2
    )
    if enough and not _reviewed(flags, args.quality_review, fingerprint):
        _write_json(
            args.output / "training-review-required.json",
            {"flagged": len(flags), "study_sha256": fingerprint},
        )
        return
    method, weights, ladder = choose_challenger(
        model, roles, training, validation, val_metrics, images, args.private_output, enough
    )
    rule = choose_rule(val_scores)
    _write_json(
        args.private_output / "frozen-selection.json",
        {"method": method, "rule": rule, "study_sha256": fingerprint},
    )

    # The locked test is first encoded after the rung and rejection rule are selected.
    test_rows = roles["test"]
    test = model.features(test_rows, images)
    test_scores = predictions(test_rows, model.logits(test), model.margins(test))
    test_metrics = results(test_scores)
    experimental = rule_metrics(test_scores, rule)
    evaluated_candidate, release = None, "zero_shot"
    private = {"validation_zero_shot": val_scores, "test_zero_shot": test_scores}
    if weights is not None:
        candidate_scores = predictions(test_rows, model.logits(test, method, weights))
        test_candidate = results(candidate_scores)
        public = included(args.baseline / "public_eval.csv")
        public_features = model.features(public, args.baseline / "images")
        public_candidate = results(
            predictions(public, model.logits(public_features, method, weights))
        )
        evaluated_candidate = {
            "method": method,
            "test": test_candidate,
            "stage4_public": public_candidate,
            "weights_sha256": _sha256(args.private_output / f"{method}.safetensors"),
        }
        private["test_candidate"] = candidate_scores
        if (
            comparable(test_candidate, test_metrics, MIN_TEST_GAIN)
            and test_candidate["top3"]["accuracy"] >= MIN_TEST_TOP3
            and comparable(public_candidate, baseline["results"]["ensemble"], -MAX_PUBLIC_TOP1_DROP)
        ):
            release = method

    holdout_passed = (
        experimental["unsupported_accepted"] == 0
        and 2 * experimental["supported_accepted"] >= experimental["supported_n"]
        and experimental["supported_correct_accepted"] == experimental["supported_accepted"]
    )
    report = {
        "measured_at": datetime.now(ZoneInfo("America/Chicago")).isoformat(timespec="seconds"),
        "revision": os.environ.get("GITHUB_SHA"),
        "study_sha256": fingerprint,
        "stage4_manifest_sha256": baseline["manifest_sha256"],
        "stage4_zero_shot": baseline["results"]["ensemble"],
        "checkpoint": {
            "model": CLIP_MODEL,
            "pretrained": CLIP_PRETRAINED,
            "sha256": CHECKPOINT_SHA256,
        },
        "environment": {
            "system": platform.system(),
            "architecture": platform.machine(),
            "threads": 2,
        },
        "seed": SEED,
        "cohort": amounts,
        "training_quality": {
            "threshold": QUALITY_FLAG,
            "flagged": len(flags),
            "kept_after_review": len(flags) if enough else 0,
            "relabeled": 0,
            "excluded": 0,
        },
        "validation_zero_shot": val_metrics,
        "validation_ladder": ladder,
        "adaptation_supported": enough,
        "test_zero_shot": test_metrics,
        "candidate": evaluated_candidate,
        "rejection_study": {
            "validation_rule": rule,
            "validation": rule_metrics(val_scores, rule),
            "validation_match_only": choose_rule(val_scores, signals=("match_score",)),
            "test": experimental,
            "test_met_development_rule": holdout_passed,
        },
        "release": {"model": release, "confirmation": "resident_review_required"},
    }
    _write_json(args.output / "stage6-study.json", report)
    _write_json(args.private_output / "predictions.json", private)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("study", "baseline", "baseline-receipt", "checkpoint", "output", "private-output"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--quality-review", type=Path)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
