"""Check the real pinned checkpoint and a CPU forward pass on a synthetic tensor."""

import argparse
import json
import platform
from pathlib import Path
from time import perf_counter

import torch
from torch.nn import functional as F

from .clip import CHECKPOINT_SHA256, encode_prompts, load_model, rank_photo
from .evaluate import timing
from .prompts import CLIP_MODEL, CLIP_PRETRAINED, PROMPT_V1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    started = perf_counter()
    model, _, tokenizer = load_model(CLIP_MODEL, CLIP_PRETRAINED, checkpoint=args.checkpoint)
    load_seconds = perf_counter() - started
    prompt_embeddings = encode_prompts(model, tokenizer, PROMPT_V1)
    elapsed = []
    image = torch.zeros(1, 3, 224, 224)
    with torch.inference_mode():
        for _ in range(10):
            start = perf_counter()
            vector = F.normalize(model.encode_image(image).float(), dim=-1).squeeze(0)
            ranking = rank_photo(model, vector, prompt_embeddings)
            elapsed.append((perf_counter() - start) * 1000)
    if len(ranking) != len(PROMPT_V1) or not torch.isfinite(vector).all():
        raise RuntimeError("OpenCLIP did not return one finite ranking for the test tensor.")
    report = {
        "model": CLIP_MODEL,
        "pretrained": CLIP_PRETRAINED,
        "checkpoint_sha256": CHECKPOINT_SHA256,
        "architecture": platform.machine(),
        "system": platform.system(),
        "torch": torch.__version__,
        "torch_threads": torch.get_num_threads(),
        "model_load_seconds": round(load_seconds, 3),
        "synthetic_tensor_forward_and_ranking": timing(elapsed),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print("Loaded the verified checkpoint and completed the CPU forward-pass check.")


if __name__ == "__main__":
    main()
