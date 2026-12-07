# Stage 6 model decision

**Keep zero-shot OpenCLIP with resident confirmation.** The frozen model
scored **90.0% Top-1 (27/30)** and **100% Top-3 (30/30)** on the new locked
test. The 95% Wilson interval for Top-1 is 74.4–96.5% in this curated cohort.
[Aggregate receipt and checkpoint hashes](train-report-2026-12-05.json) ·
[Hosted study](https://github.com/iferdous/FixMyBlock-311/actions/runs/47571249469)

## Validation and training

The independently reviewed Wikimedia Commons cohort contains 67 supported
scenes and nine unsupported controls. With seed 42, training used 19 scenes,
validation used 18 plus four controls, and the locked test used 30 plus five
controls. One training photo was flagged at the 0.05 own-label score threshold
and kept after visual confirmation of a missing streetlight fixture. Zero
photos were relabeled or excluded at the quality gate.
[Split and fit methodology](../model-study.md)

| Method | Validation Top-1 | Validation Top-3 | Hosted wall time |
| --- | ---: | ---: | ---: |
| Frozen OpenCLIP ViT-B/32, prompts v1 | 94.4% (17/18) | 100% (18/18) | — |
| L2 linear probe, C=1 | 83.3% (15/18) | 100% (18/18) | 0.008 s |
| Final visual projection, ProLIP-style | 94.4% (17/18) | 100% (18/18) | 4.527 s |

The probe added two dumping-to-vehicle errors. The projection fit retained
the baseline's one pothole-to-vehicle error throughout four epochs despite
lower training loss. Epoch 1 was the best checkpoint under the earlier-epoch
tie rule. The reported time includes augmented feature extraction for the
projection rung. Both fitted checkpoints are archived privately on the SSK.

The validation gate required at least +5 percentage points, which meant
18/18 on this split. Neither fit advanced to the locked test or the Stage 4
preservation check. The independent cohort supplied three or four training
examples per category, so supervised work stopped after the two low-capacity
fits. Two-stage encoder tuning, LoRA, and the CNN fallback were deferred.
The frozen model's Stage 4 reference is 96.7% Top-1 (58/60) and 100% Top-3
(60/60). [Stage 4 receipt](eval-zero-shot-2026-12-04.md)

## Locked test by category

| Actual category | n | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Pothole Repair | 5 | 80.0% | 80.0% | 80.0% |
| Abandoned Vehicle | 5 | 100% | 80.0% | 88.9% |
| Graffiti Removal | 5 | 100% | 100% | 100% |
| Illegal Dumping | 5 | 100% | 100% | 100% |
| Street Light Outage | 5 | 100% | 80.0% | 88.9% |
| Dangerous Sidewalk | 5 | 71.4% | 100% | 83.3% |

Rows below are actual categories and columns are Top-1 predictions.

| Actual / predicted | Pothole | Vehicle | Graffiti | Dumping | Streetlight | Sidewalk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pothole | 4 | 0 | 0 | 0 | 0 | 1 |
| Vehicle | 1 | 4 | 0 | 0 | 0 | 0 |
| Graffiti | 0 | 0 | 5 | 0 | 0 | 0 |
| Dumping | 0 | 0 | 0 | 5 | 0 | 0 |
| Streetlight | 0 | 0 | 0 | 0 | 4 | 1 |
| Sidewalk | 0 | 0 | 0 | 0 | 0 | 5 |

The mistakes involved a curbside pothole beside prominent pedestrian paving,
a rusted vehicle small in a landscape, and a missing streetlight head in a
wide street scene. The mean highest match score was 93.7%, 3.7 points above
the observed accuracy. These relative scores have no validated probability
interpretation.

## Unsupported inputs

A cutoff on match score alone missed the validation criteria. The chosen
cosine-contrast rule kept 14/18 supported validation photos, all correct, and
accepted 0/4 controls. On the locked test it kept 23/30 supported photos with
22 correct and accepted 1/5 controls. The accepted control showed an operating
bus terminal at night with a pair of lamp heads that appears dark. A still
image leaves their operating status unresolved. The retained wrong supported
prediction independently failed the rule's accuracy requirement. Stage 7 can
use the locked rankings with resident confirmation required for every
suggestion.
