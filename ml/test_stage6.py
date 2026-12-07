"""Guard training confirmations and saved checkpoint ranking."""

import json

import torch
from safetensors.torch import load_file, save_file

from ml.stage6 import CATEGORIES, _reviewed, predictions
from ml.train import clip_logits


def test_training_confirmation_applies_only_to_the_reviewed_study_and_flags(tmp_path):
    record = tmp_path / "review.json"
    record.write_text(
        json.dumps(
            {"study_sha256": "study-a", "confirmed": {"PUB-001": "Confirmed visible damage."}}
        )
    )
    flags = [{"photo_id": "PUB-001"}]
    assert _reviewed(flags, record, "study-a")
    assert not _reviewed(flags, record, "study-b")
    assert not _reviewed([*flags, {"photo_id": "PUB-002"}], record, "study-a")
    assert not _reviewed(flags, None, "study-a")


def test_saved_projection_reproduces_full_label_ranking_and_top_three(tmp_path):
    projection = torch.eye(len(CATEGORIES))
    checkpoint = tmp_path / "projection.safetensors"
    save_file({"projection": projection}, checkpoint)
    features = torch.tensor([[2.0, 1.0, 5.0, 3.0, 0.0, 1.0]])
    scale = torch.tensor(3.0)
    row = {"photo_id": "PUB-001", "category": "graffiti"}
    logits = clip_logits(features, load_file(checkpoint)["projection"], projection, scale)
    ranking = predictions([row], logits)[0]["ranking"]
    assert [label for label, _ in ranking[:3]] == ["graffiti", "illegal_dumping", "pothole"]
    torch.testing.assert_close(torch.tensor(sum(score for _, score in ranking)), torch.tensor(1.0))
