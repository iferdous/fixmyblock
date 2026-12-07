"""Load a verified OpenCLIP checkpoint and compute zero-shot matches."""

import hashlib
from pathlib import Path

import torch
from PIL import Image, ImageOps
from torch.nn import functional as F

from .prompts import CLIP_MODEL, CLIP_PRETRAINED

CHECKPOINT_REPO = "laion/CLIP-ViT-B-32-laion2B-s34B-b79K"
CHECKPOINT_REVISION = "1a25a446712ba5ee05982a381eed697ef9b435cf"
CHECKPOINT_NAME = "open_clip_model.safetensors"
CHECKPOINT_SHA256 = "ac4f8c4b88af6d963118cbf40ad93176d092abbedfcb752601ae1866352656e6"


def load_model(model_id: str, pretrained: str, *, checkpoint: Path | None = None, device="cpu"):
    import open_clip

    if (model_id, pretrained) == (CLIP_MODEL, CLIP_PRETRAINED):
        if checkpoint is None:
            from huggingface_hub import hf_hub_download

            checkpoint = Path(
                hf_hub_download(CHECKPOINT_REPO, CHECKPOINT_NAME, revision=CHECKPOINT_REVISION)
            )
        with checkpoint.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if digest != CHECKPOINT_SHA256:
            raise ValueError("The baseline checkpoint does not match the pinned SHA-256.")
    model, _, preprocess = open_clip.create_model_and_transforms(
        model_id,
        pretrained=str(checkpoint) if checkpoint is not None else pretrained,
        device=device,
    )
    return model.eval(), preprocess, open_clip.get_tokenizer(model_id)


@torch.inference_mode()
def encode_prompts(model, tokenizer, prompt_lists: dict[str, tuple[str, ...]]) -> dict:
    device = model.logit_scale.device
    prompts = [prompt for texts in prompt_lists.values() for prompt in texts]
    encoded = F.normalize(model.encode_text(tokenizer(prompts).to(device)).float(), dim=-1)
    chunks = encoded.split([len(texts) for texts in prompt_lists.values()])
    return {
        category: F.normalize(embeddings.mean(dim=0), dim=0)
        for category, embeddings in zip(prompt_lists, chunks, strict=True)
    }


@torch.inference_mode()
def photo_batch(model, preprocess, image_path: Path | Image.Image, *, augment=None) -> torch.Tensor:
    if isinstance(image_path, Image.Image):
        upright = ImageOps.exif_transpose(image_path).convert("RGB")
    else:
        with Image.open(image_path) as photo:
            upright = ImageOps.exif_transpose(photo).convert("RGB")
    image = preprocess(augment(upright) if augment is not None else upright)
    return image.unsqueeze(0).to(model.logit_scale.device)


@torch.inference_mode()
def encode_photo(model, preprocess, image_path: Path | Image.Image) -> torch.Tensor:
    image = model.encode_image(photo_batch(model, preprocess, image_path))
    return F.normalize(image.float(), dim=-1).squeeze(0)


@torch.inference_mode()
def rank_photo(model, feature: torch.Tensor, text_embeddings: dict) -> list[tuple[str, float]]:
    categories = tuple(text_embeddings)
    logits = torch.stack(tuple(text_embeddings.values())) @ feature
    # These relative softmax scores depend on the chosen classes and are uncalibrated.
    scores = (logits * model.logit_scale.float().exp()).softmax(dim=0).tolist()
    return sorted(zip(categories, scores, strict=True), key=lambda match: (-match[1], match[0]))


def classify_photo(model, preprocess, image_path: Path, text_embeddings: dict):
    return rank_photo(model, encode_photo(model, preprocess, image_path), text_embeddings)


@torch.inference_mode()
def classify_text(
    model,
    tokenizer,
    description: str,
    text_embeddings: dict,
    *,
    temperature: float = 12.0,
) -> list[tuple[str, float]]:
    """Rank resident text descriptions against pre-encoded text-mode category prompts."""
    device = model.logit_scale.device
    feature = F.normalize(model.encode_text(tokenizer([description]).to(device)).float(), dim=-1)
    categories = tuple(text_embeddings)
    logits = torch.stack(tuple(text_embeddings.values())) @ feature.squeeze(0)
    # Text-to-text cosine similarities are denser than image-text cosines, so use a
    # gentle fixed softmax temperature rather than the ~100 image-text logit scale.
    scores = (logits * temperature).softmax(dim=0).tolist()
    return sorted(zip(categories, scores, strict=True), key=lambda match: (-match[1], match[0]))
