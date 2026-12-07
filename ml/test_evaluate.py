"""Verify the Stage 4 prompt math and metrics without loading pretrained weights."""

import math

import pytest
import torch
from PIL import Image

from ml.categories import PHOTO_CATEGORIES
from ml.clip import encode_prompts, rank_photo
from ml.evaluate import approved_rows, evaluate, timing
from ml.prompts import PROMPT_V1


class FixtureClip:
    logit_scale = torch.tensor(math.log(2))

    def encode_text(self, tokens):
        return tokens.float()

    def encode_image(self, pixels):
        return pixels.float()


def test_frozen_prompts_describe_every_category():
    assert PROMPT_V1.keys() == PHOTO_CATEGORIES.keys()
    for key, texts in PROMPT_V1.items():
        assert 4 <= len(texts) <= 6
        assert len(texts) == len(set(texts))
        assert all(text.startswith(("a photo of ", "a close-up photo of ")) for text in texts)
        assert PHOTO_CATEGORIES[key] not in texts


def test_prompt_ensemble_normalizes_each_description_before_averaging():
    result = encode_prompts(
        FixtureClip(),
        lambda _: torch.tensor([[9, 0], [0, 2], [0, 5]]),
        {"pair": ("left", "right"), "other": ("right",)},
    )
    assert result["pair"].tolist() == pytest.approx([2**-0.5, 2**-0.5])
    assert result["other"].tolist() == [0.0, 1.0]


def test_rank_returns_all_scores_sorted_with_a_deterministic_tiebreaker():
    result = rank_photo(
        FixtureClip(),
        torch.tensor([1.0, 0.0]),
        {
            "first": torch.tensor([1.0, 0.0]),
            "third": torch.tensor([0.0, 1.0]),
            "second": torch.tensor([0.0, 1.0]),
            "last": torch.tensor([-1.0, 0.0]),
        },
    )
    scores = [score for _, score in result]
    assert [label for label, _ in result[:3]] == ["first", "second", "third"]
    assert scores == sorted(scores, reverse=True)
    assert sum(scores) == pytest.approx(1.0)


def test_evaluation_uses_one_cohort_and_keeps_controls_outside_accuracy(tmp_path):
    rows = []
    for number, (color, category) in enumerate(
        [
            ("red", "left"),
            ("red", "left"),
            ("red", "right"),
            ("black", "right"),
            ("red", "unsupported"),
        ],
        1,
    ):
        photo_id = f"PUB-{number:03}"
        filename = f"{photo_id}.png"
        Image.new("RGB", (8, 8), color).save(tmp_path / filename)
        rows.append(
            {
                "photo_id": photo_id,
                "category": category,
                "filename": filename,
                "pool": "challenge" if category == "unsupported" else "baseline",
                "group_id": f"scene-{number:03}",
            }
        )
    vectors = {"left": [2, 0], "right": [0, 2]}
    metrics, private, elapsed = evaluate(
        FixtureClip(),
        lambda photo: torch.tensor(vectors["left" if photo.getpixel((0, 0))[0] else "right"]),
        lambda prompts: torch.tensor([vectors[prompt] for prompt in prompts]),
        {"left": ("left",), "right": ("right",)},
        rows,
        tmp_path,
    )
    assert metrics["single"] == metrics["ensemble"]
    scores = metrics["ensemble"]
    assert scores["top1"]["correct"] == 3
    assert scores["top3"]["accuracy"] == 1
    assert scores["confusion_matrix"] == {
        "left": {"left": 2, "right": 0},
        "right": {"left": 1, "right": 1},
    }
    assert scores["per_category"]["right"]["recall"] == 0.5
    assert scores["challenge"] == {"n": 1, "forced_top1_counts": {"left": 1, "right": 0}}
    assert private["ensemble"][0]["photo_id"] == rows[0]["photo_id"]
    assert scores["n"] == 4
    assert timing(elapsed)["n"] == 5


def test_stage_four_gate_cannot_score_a_sparse_cohort():
    with pytest.raises(ValueError, match="6–12 per category"):
        approved_rows([], tuple(PHOTO_CATEGORIES))
