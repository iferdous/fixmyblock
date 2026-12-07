"""Load the measured zero-shot classifier once and format its resident suggestions."""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Literal
from uuid import uuid4

import torch
from PIL import Image

from ml.clip import CHECKPOINT_SHA256, classify_photo, classify_text, encode_prompts, load_model
from ml.prompts import CLIP_MODEL, CLIP_PRETRAINED, PROMPT_VERSIONS, TEXT_PROMPT_VERSIONS

from .config import Settings
from .errors import ApiError
from .routing import ResidentRoute, official_report_url
from .schemas import ClassifyResponse, Prediction

LOGGER = logging.getLogger(__name__)
MODEL_VERSION = "clip-ViT-B-32-zero-shot-prompts-v1"
TEXT_MODEL_VERSION = "clip-ViT-B-32-text-prompts-v1"
UNMEASURED = "Locked-test accuracy is not yet measured for this model."
UNMEASURED_TEXT = "Text-match accuracy is not yet measured for this model."


@dataclass(frozen=True)
class Classifier:
    rank: Callable[[Image.Image], list[tuple[str, float]]]
    eval_note: str
    eval_n: int | None
    rank_text: Callable[[str], list[tuple[str, float]]] | None = None
    text_eval_note: str = UNMEASURED_TEXT
    text_eval_n: int | None = None


def evaluation_note(path: Path) -> tuple[str, int | None]:
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        checkpoint = receipt["checkpoint"]
        if (
            checkpoint["sha256"] != CHECKPOINT_SHA256
            or checkpoint["model"] != CLIP_MODEL
            or checkpoint["pretrained"] != CLIP_PRETRAINED
            or receipt["release"]["model"] != "zero_shot"
        ):
            return UNMEASURED, None
        study = receipt["test_zero_shot"]
        n, hits = study["n"], study["top1"]["correct"]
        if type(n) is not int or type(hits) is not int or not 0 <= hits <= n or n == 0:
            return UNMEASURED, None
    except (KeyError, OSError, TypeError, ValueError):
        return UNMEASURED, None
    return f"Top-1 {hits / n:.1%} on the locked Commons test set (n={n}).", n


def text_evaluation_note(path: Path) -> tuple[str, int | None]:
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        if (
            receipt["checkpoint_sha256"] != CHECKPOINT_SHA256
            or receipt["model"] != CLIP_MODEL
            or receipt["pretrained"] != CLIP_PRETRAINED
        ):
            return UNMEASURED_TEXT, None
        study = receipt["clip_text"]
        n, hits = receipt["n"], study["top1_correct"]
        if type(n) is not int or type(hits) is not int or not 0 <= hits <= n or n == 0:
            return UNMEASURED_TEXT, None
    except (KeyError, OSError, TypeError, ValueError):
        return UNMEASURED_TEXT, None
    return f"Text match Top-1 {hits / n:.1%} on {n} hand-written descriptions (n={n}).", n


def load_classifier(settings: Settings) -> Classifier | None:
    if (settings.clip_model, settings.clip_pretrained, settings.prompt_version) != (
        CLIP_MODEL,
        CLIP_PRETRAINED,
        "v1",
    ):
        raise ValueError("Stage 7 serves the measured ViT-B-32 checkpoint with v1 prompts.")
    checkpoint = settings.checkpoint
    resolved_checkpoint: Path | None = None
    if checkpoint is not None and checkpoint.is_file():
        resolved_checkpoint = checkpoint
    elif not settings.allow_model_download:
        LOGGER.warning("Classification unavailable until a verified checkpoint is configured.")
        return None

    start = perf_counter()
    torch.set_num_threads(settings.clip_threads)
    model, preprocess, tokenizer = load_model(
        CLIP_MODEL, CLIP_PRETRAINED, checkpoint=resolved_checkpoint
    )
    model.requires_grad_(False)
    prompt_vectors = encode_prompts(model, tokenizer, PROMPT_VERSIONS[settings.prompt_version])
    text_prompt_vectors = encode_prompts(model, tokenizer, TEXT_PROMPT_VERSIONS["v1"])
    LOGGER.info("Classifier ready version=%s startup_ms=%.2f", MODEL_VERSION, elapsed_ms(start))

    def rank(image):
        return classify_photo(model, preprocess, image, prompt_vectors)

    def rank_text(description: str):
        return classify_text(model, tokenizer, description, text_prompt_vectors)

    eval_note, eval_n = evaluation_note(settings.eval_receipt)
    text_note, text_n = text_evaluation_note(settings.text_eval_receipt)
    return Classifier(rank, eval_note, eval_n, rank_text, text_note, text_n)


def elapsed_ms(start: float) -> float:
    return (perf_counter() - start) * 1000


def _format_suggestions(
    ranked: list[tuple[str, float]],
    routes: dict[str, ResidentRoute],
    started: float,
    *,
    form_url: str,
    model_version: str,
    eval_note: str,
    eval_n: int | None,
    match_mode: Literal["photo", "text"],
) -> ClassifyResponse:
    top = ranked[:3]
    if len({category for category, _ in top}) != 3:
        raise ApiError(
            500, "INVALID_RANKING", "The classifier could not produce three suggestions."
        )
    predictions = []
    for rank, (category, score) in enumerate(top, 1):
        route = routes.get(category)
        if route is None:
            LOGGER.error("The classifier returned a category without a configured route.")
            raise ApiError(500, "MISSING_ROUTE", "A predicted category has no Philly311 route.")
        predictions.append(
            Prediction(
                category=category,
                service_name=route.service_name,
                portal_category=route.portal_category or route.service_name,
                agency=route.agency,
                match_score=score,
                rank=rank,
            )
        )

    first = predictions[0]
    first_route = routes[first.category]
    request_id = str(uuid4())
    response = ClassifyResponse(
        predictions=predictions,
        top_category=first.category,
        service_name=first.service_name,
        portal_category=first.portal_category,
        agency=first.agency,
        what_happens_next=first_route.what_happens_next,
        report_url=official_report_url(form_url),
        model_version=model_version,
        eval_note=eval_note,
        eval_n=eval_n,
        photo_id=request_id if match_mode == "photo" else None,
        match_mode=match_mode,
    )
    LOGGER.info(
        "Classification mode=%s id=%s category=%s scores=%s version=%s latency_ms=%.2f",
        match_mode,
        request_id,
        first.category,
        [round(item.match_score, 6) for item in predictions],
        model_version,
        elapsed_ms(started),
    )
    return response


def build_suggestions(
    classifier: Classifier,
    photo: Image.Image,
    routes: dict[str, ResidentRoute],
    started: float,
    form_url: str = "https://iframe.publicstuff.com/#?client_id=242",
) -> ClassifyResponse:
    return _format_suggestions(
        classifier.rank(photo),
        routes,
        started,
        form_url=form_url,
        model_version=MODEL_VERSION,
        eval_note=classifier.eval_note,
        eval_n=classifier.eval_n,
        match_mode="photo",
    )


def build_text_suggestions(
    classifier: Classifier,
    description: str,
    routes: dict[str, ResidentRoute],
    started: float,
    form_url: str = "https://iframe.publicstuff.com/#?client_id=242",
) -> ClassifyResponse:
    if classifier.rank_text is None:
        raise ApiError(503, "MODEL_UNAVAILABLE", "The text matcher is unavailable.")
    return _format_suggestions(
        classifier.rank_text(description),
        routes,
        started,
        form_url=form_url,
        model_version=TEXT_MODEL_VERSION,
        eval_note=classifier.text_eval_note,
        eval_n=classifier.text_eval_n,
        match_mode="text",
    )
