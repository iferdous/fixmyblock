# Stage 4 zero-shot baseline

The Stage 4 comparator uses OpenCLIP ViT-B/32 with LAION-2B
`laion2b_s34b_b79k`. The runner verifies the exact
`open_clip_model.safetensors` SHA-256 before loading it. The project uses its
built-in architecture and 224 px evaluation transform, the checkpoint's learned
logit scale, and [the five v1 prompts per category](../ml/prompts.py).
[CLIP paper](https://proceedings.mlr.press/v139/radford21a.html) ·
[OpenCLIP implementation](https://github.com/mlfoundations/open_clip) ·
[Pinned checkpoint](https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K/tree/1a25a446712ba5ee05982a381eed697ef9b435cf)

The first description for each label supplies the single-prompt classifier.
The ensemble averages the L2-normalized descriptions within a category and
normalizes the result. Both methods share the same normalized image embeddings
and scoring set. The relative match scores change with the available labels.
The unsupported controls show the behavior of this closed-set classifier
before an abstention rule is developed.

## Collection and review

The six-class baseline needs 50–100 real photographs and 6–12 per class.
The [label guide](../ml/LABELLING.md) defines the visible evidence before scoring.
Source and provenance checks follow the [public photo guide](../ml/PUBLIC_PHOTOS.md).

Open Images is a useful discovery source for ordinary cars and other controls.
Its object labels leave the road defect, sidewalk elevation, or lamp
operating context to be verified separately. The initial collection queries
Commons categories with more direct coverage of the civic issues. MediaWiki
metadata provides candidate credit and rights fields. The file-page context and
the actual photo supply the admission evidence. A source category is a lead.
[Open Images V7](https://storage.googleapis.com/openimages/web/download_v7.html) ·
[Commons reuse guidance](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) ·
[Action API Imageinfo](https://www.mediawiki.org/wiki/API:Imageinfo)

The collector requests standard 960 px thumbnails through the Action API to
reduce media transfer. It normalizes orientation and exports resized copies
without embedded EXIF. The private review checks visible identifying details,
excludes scenes with unresolved rights or label ambiguity, and keeps one photo
per distinct scene for the scored baseline.
[Wikimedia thumbnail sizes](https://www.mediawiki.org/wiki/Common_thumbnail_sizes) ·
[Wikimedia robot policy](https://wikitech.wikimedia.org/wiki/Robot_policy)

## Reproduce a measurement

The GitHub Actions collector stores its data in temporary runner storage and
returns an encrypted review archive to the SSK. The review records each
accepted source asset, licence, reviewed copy hash, and a short observation.
The workflow takes an encrypted draft release asset containing the approval
and the exact reviewed copies. Any licence or byte mismatch stops the run
before model setup. [Sealed input instructions](actions.md#dispatch-with-sealed-ssk-inputs)
If a reviewer marks an identifying region, the runner masks those pixel
coordinates before evaluation and hashes the masked image for the final manifest.
Afterwards, keep the private review and encrypted artifacts on the SSK and
remove the temporary draft release and decryption secret.

```sh
python -m scripts.build_stage4_review --catalogue "$CANDIDATE_CSV" \
  --decisions "$VISUAL_DECISIONS_TSV" --output "$APPROVED_REVIEW"
python -m ml.freeze_public --review "$APPROVED_REVIEW" --copies "$REVIEWED_COPIES" \
  --output "$FROZEN_DATASET"
python -m ml.evaluate --manifest "$FROZEN_DATASET/public_eval.csv" \
  --images "$FROZEN_DATASET/images" --prompts v1 --model ViT-B-32 \
  --checkpoint "$CHECKPOINT" --output "$AGGREGATES" --private-output "$PREDICTIONS"
```

The aggregate receipts include both methods, confusion counts, per-class metrics,
source counts, and CPU latency. Individual predictions and image manifests are
encrypted for transfer. The first-photo and mean/p95 timings identify the actual
runner CPU and include image preparation after text embeddings are cached.
`ml.clip_smoke` can verify the pinned weights and time a synthetic forward pass
while the image cohort is being reviewed.

On December 4, 2026, an x86-64 Linux runner using two Torch CPU threads verified
and loaded the checkpoint in 1.98 s. Ten synthetic forward passes and rankings
averaged 49.60 ms with p95 51.86 ms. These timings describe the model forward path
and ranking on the hosted CPU. [Smoke receipt](measurements/clip-model-smoke-2026-12-04.json) ·
[Hosted run](https://github.com/iferdous/FixMyBlock-311/actions/runs/47474501463)
