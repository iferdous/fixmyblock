# Photo data plan

## Category decision

Freeze six photo labels under `philly-photo-v1`. The ID in the first column goes in the
photo manifest and matches `routing.category_id`. The city labels and agencies come
from the verified routing CSV. The counts use the Stage 2 two-year request cohort
through November 3, 2026. Closed n is the eligible sample for the citywide closure
median. [Philly311 routes](../pipeline/routing.csv) · [Measured closure cohorts](measurements/median-table.json)

| Photo label ID | Philly311 label | Route agency | Requests | Closed n |
| --- | --- | --- | ---: | ---: |
| `pothole` | Pothole Repair | Department of Streets | 9,294 | 8,988 |
| `abandoned_vehicle` | Abandoned Vehicle | Philadelphia Police Department | 42,721 | 18,821 |
| `graffiti` | Graffiti Removal | Community Life Improvement Program | 12,872 | 12,756 |
| `illegal_dumping` | Illegal Dumping | Department of Sanitation | 36,468 | 36,270 |
| `streetlight` | Street Light Outage | Department of Streets | 10,659 | 9,909 |
| `sidewalk` | Dangerous Sidewalk | Department of Streets | 5,439 | 5,269 |

The eight-label option had two additional well-supported civic routes. Rubbish Collection
had 46,535 requests and 46,297 eligible closures. Vacant Lot had 11,785 requests and 10,531
eligible closures. Keep both available as civic routes for users who can supply context.
A missed pickup requires the collection schedule and timing. A photo of trash or weeds
typically leaves vacancy and the lot-maintenance route uncertain. Six labels let the baseline
concentrate on the visible issue and reserve those two decisions for resident input.

Abandonment, outage, authorization of graffiti, and dumping still depend on context.
The model supplies a shortlist of possible routes. The guide records which evidence is
enough for an evaluation label, when to ask the resident, and when to set a photo aside.

## Public baseline and optional supervised data

Stage 4 froze 60 labelled internet photos, with 10 per label, and six unsupported
controls. Nine reviewed photos were excluded for ambiguous label evidence.
Source selection, evidence, grouping, and privacy review follow the
[public photo guide](../ml/PUBLIC_PHOTOS.md). [Results](measurements/eval-zero-shot-2026-12-04.md) ·
[Exclusion audit](measurements/eval-zero-shot-exclusions.json)

The optional later supervised split starts at 200 eligible photos, with at least 20
per label and at least three independent scenes per label. One scene may contain
several photos or labels. Keep its examples together and report any difference
between the target and actual counts.

| Eligible photos | Train | Validation | Locked test |
| ---: | ---: | ---: | ---: |
| 200 | 140 | 30 | 30 |
| 350 | 245 | 52 | 53 |
| 500 | 350 | 75 | 75 |

The target ratios are 70/15/15 with seed **42**. The splitter first balances integer
category quotas against the global targets. It assigns larger scene groups first,
tracking remaining scenes so each label can still appear in every partition.
Indivisible scenes take precedence over exact percentages. Ambiguous rows are
retained separately and receive no supervised split. Prompt changes, model
selection, and hyperparameters use validation or a separate development pool.
The locked test is used for reporting after those choices are fixed.
Follow the [field collection and review gate](field-collection.md) when private
contributions arrive.

## Use the private templates

Store the filled [label sheet](../ml/labelling_template.csv) and
[scene groups](../ml/scene_groups_template.csv) on the SSK. Run the actual split
on approved off-Mac compute with access to private project storage.

```sh
python -m ml.photo_split split --manifest "$PRIVATE_LABELS" \
  --scene-groups "$PRIVATE_SCENES" --output "$NEW_SPLIT_BUNDLE"
python -m ml.photo_split verify "$NEW_SPLIT_BUNDLE"
```

The output bundle contains train, validation, test, ambiguous rows, a scene manifest,
and a counts-only receipt. New bundles lock the four photo manifests, the scene
manifest, and the receipt with private SHA-256 hashes. For a justified removal, append the photo ID,
reason, and date to the private `test-exclusions.csv`. The verifier checks the bundle
and exclusion log and prints the remaining eligible test sample size. A new cohort
needs a new version and a separately reported result. Keep Stage 4's public baseline
scenes separate from later training, tuning, and demo scenes. [Public set validation](../ml/PUBLIC_PHOTOS.md#validate-the-reviewed-set)

## Stage 3 verification

- Six connected photo routes and two context-only routes are pinned to the measured
  Stage 2 citywide cohorts. The [plan receipt](measurements/photo-plan.json) regenerates
  with `python -m scripts.build_photo_plan`.
- The labelled-photo formats, ambiguous-row handling, cross-label scene grouping,
  and exact single-photo-scene target sizes were verified with synthetic data.
  Tests also verified split-file tamper detection, concurrent publication, and retry
  after a failed write.
- The [privacy checklist](privacy.md) records the controls in place and the per-image,
  demo, and pilot checks to carry out when the assets exist. Stage 3 defines the
  dataset contract. Real image counts, reviewer agreement, and accuracy are measured
  in their respective later stages.
