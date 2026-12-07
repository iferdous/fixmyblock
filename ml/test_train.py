"""Exercise Stage 6 fitters with synthetic embeddings and an in-memory photo."""

import pytest
import torch
from PIL import Image

from ml.train import augment_photo, clip_logits, fit_probe, fit_projection, probe_logits


@pytest.fixture
def linearly_separable():
    features = torch.eye(3).repeat(2, 1)
    labels = torch.arange(3).repeat(2)
    threads = torch.get_num_threads()
    torch.set_num_threads(2)
    yield features, labels
    torch.set_num_threads(threads)


def test_probe_learns_class_order_without_changing_embeddings(linearly_separable):
    features, labels = linearly_separable
    original = features.clone()
    weights = fit_probe(features, labels, n_classes=3)
    assert torch.equal(probe_logits(features, weights).argmax(dim=1), labels)
    assert torch.equal(features, original)
    assert all(not tensor.requires_grad for tensor in weights.values())


def test_projection_freezes_reference_and_stops_after_validation_plateau(linearly_separable):
    features, labels = linearly_separable
    original = torch.eye(3)
    text = torch.eye(3)
    scale = torch.tensor(2.0)
    weights, epochs, best = fit_projection(
        (features, labels), (features, labels), original, text, scale, patience=2
    )
    assert best == 1
    assert [row["val_top1"] for row in epochs] == [1.0, 1.0, 1.0]
    assert set(weights) == {"projection"}
    assert not torch.equal(weights["projection"], original)
    assert torch.equal(original, torch.eye(3))
    assert torch.equal(text, torch.eye(3))
    assert torch.equal(clip_logits(features, weights["projection"], text, scale).argmax(1), labels)


def test_pixel_augmentation_preserves_dimensions_and_rgb_mode():
    photo = Image.new("RGB", (96, 64), "red")
    result = augment_photo(photo)
    assert result.size == photo.size
    assert result.mode == "RGB"
