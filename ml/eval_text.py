"""Evaluate text-only category matching across 20 Philadelphia resident descriptions."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .clip import CHECKPOINT_SHA256, classify_text, encode_prompts, load_model
from .prompts import CLIP_MODEL, CLIP_PRETRAINED, TEXT_PROMPT_VERSIONS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CHECKPOINT = Path(
    "/Volumes/SSK/FixMyBlock/models/vit-b-32-laion2b-s34b-b79k/open_clip_model.safetensors"
)

# 20 realistic Philadelphia resident descriptions across all eight v1 categories,
# including four terse or ambiguous prompts (marked ambiguous=True).
TEXT_EVAL_CASES: tuple[dict, ...] = (
    {
        "id": "TXT-01",
        "category": "pothole",
        "ambiguous": False,
        "text": "There's a huge pothole in front of 1900 Woodland Ave, about a foot wide.",
    },
    {
        "id": "TXT-02",
        "category": "pothole",
        "ambiguous": False,
        "text": "Deep hole in the asphalt right in the bike lane on Spruce Street.",
    },
    {
        "id": "TXT-03",
        "category": "abandoned_vehicle",
        "ambiguous": False,
        "text": "A silver sedan with two flat tires and no plates has sat unmoved for a month.",
    },
    {
        "id": "TXT-04",
        "category": "abandoned_vehicle",
        "ambiguous": False,
        "text": "Someone left a wrecked car with smashed windows on our block.",
    },
    {
        "id": "TXT-05",
        "category": "graffiti",
        "ambiguous": False,
        "text": "Fresh black spray paint tags all over the brick side wall and utility box.",
    },
    {
        "id": "TXT-06",
        "category": "graffiti",
        "ambiguous": False,
        "text": "Someone spray-painted graffiti across the storefront metal shutter.",
    },
    {
        "id": "TXT-07",
        "category": "illegal_dumping",
        "ambiguous": False,
        "text": "Someone dumped an old mattress, a broken sofa, and drywall in the back alley.",
    },
    {
        "id": "TXT-08",
        "category": "illegal_dumping",
        "ambiguous": False,
        "text": "Pile of old tires and construction rubble dumped by the highway underpass.",
    },
    {
        "id": "TXT-09",
        "category": "streetlight",
        "ambiguous": False,
        "text": "The street light outside our corner has been completely dark for three nights.",
    },
    {
        "id": "TXT-10",
        "category": "streetlight",
        "ambiguous": False,
        "text": "The overhead streetlamp glass is shattered and hanging from the pole.",
    },
    {
        "id": "TXT-11",
        "category": "sidewalk",
        "ambiguous": False,
        "text": "Tree roots pushed up the concrete sidewalk slab creating a dangerous trip edge.",
    },
    {
        "id": "TXT-12",
        "category": "sidewalk",
        "ambiguous": False,
        "text": "Broken missing pavers and a deep hole in the pedestrian sidewalk.",
    },
    {
        "id": "TXT-13",
        "category": "missed_trash",
        "ambiguous": False,
        "text": "The garbage truck skipped our side of the block on Tuesday trash day.",
    },
    {
        "id": "TXT-14",
        "category": "missed_trash",
        "ambiguous": False,
        "text": (
            "Our household rubbish and recycling bins were put out on time but never picked up."
        ),
    },
    {
        "id": "TXT-15",
        "category": "vacant_lot",
        "ambiguous": False,
        "text": "The empty lot next door has waist-high weeds, rats, and blowing trash.",
    },
    {
        "id": "TXT-16",
        "category": "vacant_lot",
        "ambiguous": False,
        "text": "Overgrown vacant parcel between two rowhouses needs a lot cleanup.",
    },
    # Four terse / ambiguous resident descriptions
    {
        "id": "TXT-17",
        "category": "pothole",
        "ambiguous": True,
        "text": "The road is damaged right where cars turn onto the avenue.",
    },
    {
        "id": "TXT-18",
        "category": "sidewalk",
        "ambiguous": True,
        "text": "The concrete walkway in front of the corner store is cracked and buckled.",
    },
    {
        "id": "TXT-19",
        "category": "illegal_dumping",
        "ambiguous": True,
        "text": "Junk and contractor bags left beside the alley curb since last week.",
    },
    {
        "id": "TXT-20",
        "category": "streetlight",
        "ambiguous": True,
        "text": "It is pitch black on this stretch because two consecutive poles are unlit.",
    },
)

KEYWORD_BASELINE = {
    "pothole": ("pothole", "asphalt", "road"),
    "abandoned_vehicle": ("abandoned", "car", "sedan", "tires", "vehicle"),
    "graffiti": ("graffiti", "spray", "tags"),
    "illegal_dumping": ("dumped", "mattress", "rubble", "sofa", "alley"),
    "streetlight": ("street light", "streetlamp", "unlit", "dark", "pole"),
    "sidewalk": ("sidewalk", "walkway", "pavers", "slab"),
    "missed_trash": ("trash", "garbage", "rubbish", "recycling", "bins", "pickup"),
    "vacant_lot": ("vacant", "lot", "weeds", "parcel"),
}


def keyword_rank(description: str) -> list[tuple[str, float]]:
    lowered = description.lower()
    counts = {cat: sum(1 for kw in kws if kw in lowered) for cat, kws in KEYWORD_BASELINE.items()}
    total = sum(counts.values()) or 1
    scored = [(cat, count / total) for cat, count in counts.items()]
    return sorted(scored, key=lambda item: (-item[1], item[0]))


def evaluate_text_matcher(
    checkpoint: Path = DEFAULT_CHECKPOINT,
    *,
    temperature: float = 12.0,
) -> dict:
    model, _, tokenizer = load_model(CLIP_MODEL, CLIP_PRETRAINED, checkpoint=checkpoint)
    prompt_vectors = encode_prompts(model, tokenizer, TEXT_PROMPT_VERSIONS["v1"])

    clip_top1 = 0
    clip_top3 = 0
    kw_top1 = 0
    kw_top3 = 0
    rows = []

    for case in TEXT_EVAL_CASES:
        ranked = classify_text(
            model, tokenizer, case["text"], prompt_vectors, temperature=temperature
        )
        kw_ranked = keyword_rank(case["text"])
        expected = case["category"]

        c1 = ranked[0][0] == expected
        c3 = expected in [c for c, _ in ranked[:3]]
        k1 = kw_ranked[0][0] == expected
        k3 = expected in [c for c, _ in kw_ranked[:3]]
        clip_top1 += int(c1)
        clip_top3 += int(c3)
        kw_top1 += int(k1)
        kw_top3 += int(k3)

        rows.append(
            {
                "id": case["id"],
                "expected": expected,
                "ambiguous": case["ambiguous"],
                "clip_top1": ranked[0][0],
                "clip_top1_score": round(ranked[0][1], 4),
                "clip_top3": [[c, round(s, 4)] for c, s in ranked[:3]],
                "clip_hit_top1": c1,
                "clip_hit_top3": c3,
                "keyword_top1": kw_ranked[0][0],
                "keyword_hit_top1": k1,
            }
        )

    n = len(TEXT_EVAL_CASES)
    return {
        "measured_at": datetime.now(ZoneInfo("America/Chicago")).isoformat(timespec="seconds"),
        "model": CLIP_MODEL,
        "pretrained": CLIP_PRETRAINED,
        "checkpoint_sha256": CHECKPOINT_SHA256,
        "prompt_version": "text-v1",
        "temperature": temperature,
        "n": n,
        "clip_text": {
            "top1_correct": clip_top1,
            "top1_accuracy": round(clip_top1 / n, 4),
            "top3_correct": clip_top3,
            "top3_accuracy": round(clip_top3 / n, 4),
        },
        "keyword_baseline": {
            "top1_correct": kw_top1,
            "top1_accuracy": round(kw_top1 / n, 4),
            "top3_correct": kw_top3,
            "top3_accuracy": round(kw_top3 / n, 4),
        },
        "cases": rows,
    }


def format_markdown(receipt: dict) -> str:
    clip = receipt["clip_text"]
    kw = receipt["keyword_baseline"]
    lines = [
        "# Stage 9 text-only fallback evaluation",
        "",
        f"Measured {receipt['measured_at'][:10]} across **{receipt['n']} hand-written "
        "Philadelphia resident descriptions** covering all eight v1 routes (16 clear, 4 "
        "terse/ambiguous). This is a separate text-mode benchmark and is never combined "
        "with the photo classification metrics.",
        "",
        "## Matcher comparison",
        "",
        "| Matcher | Top-1 | Top-3 | Decision |",
        "| --- | ---: | ---: | --- |",
        f"| Option A · OpenCLIP text embeddings (`text-v1`, T={receipt['temperature']}) | "
        f"**{clip['top1_accuracy']:.1%} ({clip['top1_correct']}/{receipt['n']})** | "
        f"**{clip['top3_accuracy']:.1%} ({clip['top3_correct']}/{receipt['n']})** | Selected |",
        f"| Option B · Keyword rules baseline | "
        f"{kw['top1_accuracy']:.1%} ({kw['top1_correct']}/{receipt['n']}) | "
        f"{kw['top3_accuracy']:.1%} ({kw['top3_correct']}/{receipt['n']}) | Rejected |",
        "",
        "## Per-case results (OpenCLIP text)",
        "",
        "| ID | Expected | Ambiguous | Predicted Top-1 (score) | Top-3 hit | Keyword Top-1 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in receipt["cases"]:
        lines.append(
            f"| `{row['id']}` | `{row['expected']}` | {'yes' if row['ambiguous'] else 'no'} | "
            f"`{row['clip_top1']}` ({row['clip_top1_score']:.2f}) | "
            f"{'yes' if row['clip_hit_top3'] else 'no'} | `{row['keyword_top1']}` |"
        )
    lines.extend(["", "JSON receipt: [eval-text-2026-12-05.json](eval-text-2026-12-05.json)", ""])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument(
        "--json-out",
        type=Path,
        default=ROOT / "docs/measurements/eval-text-2026-12-05.json",
    )
    parser.add_argument(
        "--md-out",
        type=Path,
        default=ROOT / "docs/measurements/eval-text-2026-12-05.md",
    )
    args = parser.parse_args()

    receipt = evaluate_text_matcher(args.checkpoint)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    args.md_out.write_text(format_markdown(receipt), encoding="utf-8")
    print(
        f"CLIP text Top-1: {receipt['clip_text']['top1_correct']}/{receipt['n']} "
        f"({receipt['clip_text']['top1_accuracy']:.1%}), "
        f"Top-3: {receipt['clip_text']['top3_correct']}/{receipt['n']} "
        f"({receipt['clip_text']['top3_accuracy']:.1%})"
    )


if __name__ == "__main__":
    main()
