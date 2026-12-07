# FixMyBlock zero-shot baseline

Measured 2026-12-04 with `ViT-B-32` and `laion2b_s34b_b79k` using prompts `v1`.

The baseline contains **60 Wikimedia Commons photos** from 60 scenes, ten per
category. Codex completed a visual review against the project label guide and
recorded the evidence before scoring. The private manifest preserves each file's
credit and checked licence. Four photographs have masked identifying regions.
The [JSON receipt](eval-zero-shot-2026-12-04.json) records the exact checkpoint
and cohort hashes. [Hosted evaluation](https://github.com/iferdous/FixMyBlock-311/actions/runs/47475920921)

Of the 28 documented exclusions, nine lacked clear evidence for a label.
[Exclusion audit](eval-zero-shot-exclusions.json)

| Method | Top-1 | Top-3 |
| --- | ---: | ---: |
| Single prompt | 96.7% (58/60) | 100.0% (60/60) |
| Ensemble | 96.7% (58/60) | 100.0% (60/60) |

## Ensemble by category

| Actual category | n | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Pothole Repair | 10 | 100.0% | 90.0% | 94.7% |
| Abandoned Vehicle | 10 | 90.9% | 100.0% | 95.2% |
| Graffiti Removal | 10 | 100.0% | 100.0% | 100.0% |
| Illegal Dumping | 10 | 100.0% | 90.0% | 94.7% |
| Street Light Outage | 10 | 100.0% | 100.0% | 100.0% |
| Dangerous Sidewalk | 10 | 90.9% | 100.0% | 95.2% |

## Ensemble confusion matrix

Rows are actual categories. Columns are Top-1 predictions.

| Actual / predicted | Pothole Repair | Abandoned Vehicle | Graffiti Removal | Illegal Dumping | Street Light Outage | Dangerous Sidewalk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pothole Repair | 9 | 0 | 0 | 0 | 0 | 1 |
| Abandoned Vehicle | 0 | 10 | 0 | 0 | 0 | 0 |
| Graffiti Removal | 0 | 0 | 10 | 0 | 0 | 0 |
| Illegal Dumping | 0 | 1 | 0 | 9 | 0 | 0 |
| Street Light Outage | 0 | 0 | 0 | 0 | 10 | 0 |
| Dangerous Sidewalk | 0 | 0 | 0 | 0 | 0 | 10 |

## Visual review of the two Top-1 errors

- **Pothole → dangerous sidewalk.** The close crop shows a rubble-filled road cavity
  and broad, fractured paving. There is little visual indication of a travel lane
  or curb, which helps explain the sidewalk prediction. The source describes the
  photographed surface as part of the street.
- **Illegal dumping → abandoned vehicle.** Vehicle parts and exposed wiring
  dominate the photograph. The land manager describes illegal dumping on public
  land. The photo shows separated debris in an outdoor clearing.

Both methods made the same two Top-1 mistakes and ranked the true category
second in each case. The ensemble assigned a 0.991 match score to abandoned
vehicle in the dumping photo.

## Unsupported controls

The ensemble forced a supported label for each of 6 unsupported controls (Street Light Outage 3, Dangerous Sidewalk 3). These results are outside the accuracy denominator.

Five of the six controls received an ensemble Top-1 match score of at least
0.87. The control results expose how often a high relative score can accompany
a forced label on examples outside the supported set.

## CPU latency

On x86_64 Linux with 2 Torch threads, checkpoint verification and model load took 1.86 s. First-photo inference took 65.0 ms. After prompt encoding, image preparation, encoding, and ensemble ranking averaged 55.3 ms per photo, with p95 61.4 ms (n=66).

## Stage 6 decision

Keep the frozen ensemble as the reference. It cleared the Stage 4 targets of
60% Top-1 and 80% Top-3, and the single-prompt run tied it on this cohort.
The first and final runs returned identical aggregate results after a privacy
mask correction. [First run](https://github.com/iferdous/FixMyBlock-311/actions/runs/47475732101)

This was a small, curated public cohort with one visual reviewer. The streetlight
examples primarily show damaged fixtures. Capture and operating conditions in
Philadelphia reports may be different, and overlap with CLIP's pretraining data
is unknown. A held-out cohort with harder and unsupported inputs gives Stage 6 a
stronger basis for judging a change in model size, fine-tuning, or abstention.
Display classifier outputs as uncalibrated match scores.
