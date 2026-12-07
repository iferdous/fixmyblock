# FixMyBlock Philly — Evaluation Scoreboard

Single source of truth for all measured metrics in `README.md`. Every number below traces to
a checked-in receipt under `docs/measurements/` with its sample size `n`, date, dataset scope,
and reproduction command. On-demand re-measurement is used in v1; a lightweight 20-photo CI
smoke eval is planned for Stage 13 hardening.

## 1. Receipt inventory

| Receipt | Stage | Date | Proves | Command |
| --- | --- | --- | --- | --- |
| [ingest-311.json](measurements/ingest-311.json) | Stage 1 | 2026-12-05 | Ingest counts, zero rejects, refresh idempotency | `python -m pipeline.ingest_311 --start 2026-10-01 --end 2026-11-01` |
| [carto-source-audit.json](measurements/carto-source-audit.json) | Stage 1 | 2026-12-05 | 5,989,519 CARTO rows, 3,410,200 info requests (56.94%) | `python -m pipeline.ingest_311 --audit-only` |
| [median-table.json](measurements/median-table.json) | Stage 2 | 2026-12-05 | 359 eligible ZIP cohorts, citywide medians, overall cohort | `python -m scripts.build_median_table --output-dir docs/measurements` |
| [history-benchmark.json](measurements/history-benchmark.json) | Stage 2 | 2026-12-05 | PostGIS query p95, CARTO cross-checks, worked Woodland Ave radius checks | `python -m scripts.build_median_table --output-dir docs/measurements` |
| [zip-coverage-2026-12-05.json](measurements/zip-coverage-2026-12-05.json) | Stage 10 | 2026-12-05 | 10-ZIP random cohort coverage (`n >= 10` vs sparse) | `python -m scripts.measure_zip_coverage` |
| [eval-zero-shot-2026-12-04.json](measurements/eval-zero-shot-2026-12-04.json) | Stage 4 | 2026-12-04 | Zero-shot baseline on 60 Commons photos + 6 controls | `python -m ml.evaluate --prompts v1 --model ViT-B-32` |
| [eval-zero-shot-exclusions.json](measurements/eval-zero-shot-exclusions.json) | Stage 4 | 2026-12-05 | Breakdown of 28 excluded Stage 4 candidates | Visual review audit |
| [train-report-2026-12-05.json](measurements/train-report-2026-12-05.json) | Stage 6 | 2026-12-05 | Probe/projection ladder (`n=18`), locked test (`n=30`), rejection study (`n=5` controls) | `python -m ml.model_study` |
| [api-benchmark-linux-2026-12-05.json](measurements/api-benchmark-linux-2026-12-05.json) | Stage 7 | 2026-12-05 | Linux FastAPI + PostGIS HTTP latency (`n=20`) | `python -m scripts.benchmark_api --photo ... --nearby ...` |
| [api-benchmark-apple-silicon-2026-12-05.json](measurements/api-benchmark-apple-silicon-2026-12-05.json) | Stage 7 | 2026-12-05 | Apple M1 virtual runner `/classify` latency (`n=20`) | `python -m scripts.benchmark_api --photo ...` |
| [frontend-stage8-2026-12-05.json](measurements/frontend-stage8-2026-12-05.json) | Stage 8 | 2026-12-05 | Headless Chrome cold load & 5-round click latency | `npm --prefix frontend run smoke -- --rounds 5` |
| [eval-text-2026-12-05.json](measurements/eval-text-2026-12-05.json) | Stage 9 | 2026-12-05 | OpenCLIP text-mode (`text-v1`) vs keyword rules on 20 descriptions | `python -m ml.eval_text` |

Note: No separate `eval-finetuned-*.json` receipt was emitted because neither Stage 6 candidate
cleared the `+5` percentage-point validation gate (`18/18` required), so `train-report-2026-12-05.json`
records both the candidate validation scores and the locked-test score for the shipped zero-shot model.

## 2. Model performance

| Model / matcher | Top-1 | Top-3 | Eval `n` & cohort | Date | Command |
| --- | --- | --- | --- | --- | --- |
| OpenCLIP `ViT-B-32` (`laion2b_s34b_b79k`), photo prompts `v1` | **96.7% (58/60)** | **100.0% (60/60)** | `n=60` public Commons (10/class) | 2026-12-04 | `python -m ml.evaluate --prompts v1 --model ViT-B-32` |
| OpenCLIP `ViT-B-32`, photo prompts `v1` (validation) | **94.4% (17/18)** | **100.0% (18/18)** | `n=18` Commons val (3/class) | 2026-12-05 | `python -m ml.model_study` |
| L2 linear probe (`C=1`, rejected) | **83.3% (15/18)** | **100.0% (18/18)** | `n=18` Commons val (3/class) | 2026-12-05 | `python -m ml.model_study` |
| ProLIP-style visual projection (rejected) | **94.4% (17/18)** | **100.0% (18/18)** | `n=18` Commons val (3/class) | 2026-12-05 | `python -m ml.model_study` |
| **OpenCLIP `ViT-B-32`, photo prompts `v1` (shipped v1)** | **90.0% (27/30)** (95% Wilson CI **74.4–96.5%**) | **100.0% (30/30)** | `n=30` locked Commons test (5/class) | 2026-12-05 | `python -m ml.model_study` |
| **OpenCLIP `ViT-B-32`, text prompts `text-v1` (T=12.0, Stage 9)** | **100.0% (20/20)** (vs **95.0% (19/20)** keyword rules) | **100.0% (20/20)** | `n=20` hand-written descriptions (8 v1 routes) | 2026-12-05 | `python -m ml.eval_text` |

## 3. Locked test confusion matrix (`n=30`, Stage 6 zero-shot)

Rows are actual categories (`n=5` each); columns are Top-1 predictions
([train-report-2026-12-05.json](measurements/train-report-2026-12-05.json)).

| Actual / Predicted | `pothole` | `abandoned_vehicle` | `graffiti` | `illegal_dumping` | `streetlight` | `sidewalk` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `pothole` (`n=5`) | **4** | 0 | 0 | 0 | 0 | 1 |
| `abandoned_vehicle` (`n=5`) | 1 | **4** | 0 | 0 | 0 | 0 |
| `graffiti` (`n=5`) | 0 | 0 | **5** | 0 | 0 | 0 |
| `illegal_dumping` (`n=5`) | 0 | 0 | 0 | **5** | 0 | 0 |
| `streetlight` (`n=5`) | 0 | 0 | 0 | 0 | **4** | 1 |
| `sidewalk` (`n=5`) | 0 | 0 | 0 | 0 | 0 | **5** |

Worst confusion: **Dangerous Sidewalk false positives** — 2 of the 3 locked-test mistakes
(`pothole -> sidewalk` and `streetlight -> sidewalk`) pulled `sidewalk` precision down to **71.4%**
when prominent concrete paving or wide street framing outweighed the curbside defect.

## 4. Per-category precision, recall, and F1 (locked test, `n=30`)

| Category | Locked test `n` | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| `pothole` (`Pothole Repair`) | 5 | **80.0%** | **80.0%** | **80.0%** |
| `abandoned_vehicle` (`Abandoned Vehicle`) | 5 | **100.0%** | **80.0%** | **88.9%** |
| `graffiti` (`Graffiti Removal`) | 5 | **100.0%** | **100.0%** | **100.0%** |
| `illegal_dumping` (`Illegal Dumping`) | 5 | **100.0%** | **100.0%** | **100.0%** |
| `streetlight` (`Street Light Outage`) | 5 | **100.0%** | **80.0%** | **88.9%** |
| `sidewalk` (`Dangerous Sidewalk`) | 5 | **71.4%** | **100.0%** | **83.3%** |

## 5. Wait-time medians and 10-ZIP coverage (730-day window, through Nov 3, 2026)

All figures below come from the **5,989,519**-row CARTO source audit (`56.94%` / `3,410,200`
filtered information requests, [carto-source-audit.json](measurements/carto-source-audit.json))
and the restored **426,261-ticket** two-year snapshot (`ingested_at: 2026-12-05T02:23:31Z`,
window `2024-11-03` to `2026-11-03`, [median-table.json](measurements/median-table.json) and
[demo-cases.json](measurements/demo-cases.json)).

| Cohort | Category | Median days | `n` (closed) | Status |
| --- | --- | ---: | ---: | --- |
| Overall supported cohort | All 8 v1 routes | **5.65 days** | `n=148,841` | `ok` |
| Citywide | `abandoned_vehicle` | **150.02 days** | `n=18,821` | `ok` |
| Citywide | `graffiti` | **4.96 days** | `n=12,756` | `ok` |
| Citywide | `illegal_dumping` | **3.80 days** | `n=36,270` | `ok` |
| Citywide | `missed_trash` | **3.57 days** | `n=46,297` | `ok` |
| Citywide | `pothole` | **12.04 days** | `n=8,988` | `ok` |
| Citywide | `sidewalk` | **6.07 days** | `n=5,269` | `ok` |
| Citywide | `streetlight` | **36.24 days** | `n=9,909` | `ok` |
| Citywide | `vacant_lot` | **37.70 days** | `n=10,531` | `ok` |
| Worked ZIP `19143` | `pothole` | **24.14 days** | `n=328` | `ok` |
| Worked ZIP `19149` | `vacant_lot` | **52.02 days** | `n=10` | `ok` |
| Sparse ZIP `19127` | `vacant_lot` | *Not enough data* | `n=8` | `not_enough_data` (citywide **37.70 days**, `n=10,531`) |

### Unflagged 10-ZIP coverage check (Step 10.4)

Measured **2026-12-05** across 10 randomly sampled Philadelphia ZIPs (`seed=42`: `19103`, `19111`,
`19114`, `19115`, `19116`, `19123`, `19124`, `19126`, `19143`, `19149`) over all 8 v1 categories
([zip-coverage-2026-12-05.json](measurements/zip-coverage-2026-12-05.json)):

- **Coverage:** **78 of 80** `(category, ZIP)` pairs (**97.5%**) have `n >= 10` eligible closures.
- **Sparse pairs (`n < 10`, suppressed):** `19103 / abandoned_vehicle` (`n=5`) and `19115 / vacant_lot` (`n=7`).
- **Full snapshot across all Philadelphia ZIPs:** **359** eligible cohorts vs **18** sparse cohorts (`median-table.json`). Sparse cohorts remain suppressed (`n < 10`) and fall back to the citywide median with both `n` values displayed; wider time windows (e.g. 3–5 years) would fill remaining sparse cells at the cost of older operational baselines.

## 6. Latency

| Component / endpoint | Machine | Sample | Result | Date |
| --- | --- | --- | --- | --- |
| Zero-shot CLIP CPU inference | Hosted Linux x86-64 (2 threads) | `n=66` | Load **1.86 s**; **55.27 ms** mean / **61.37 ms** p95 | 2026-12-04 |
| PostGIS uncached / cached / nearby | Hosted Linux + Postgres 16.16 / PostGIS 3.7.0 | `n=20` | **1.20 ms** / **0.009 ms** / **2.82 ms** p95; grouped **613.22 ms** | 2026-12-05 |
| API `POST /classify` | Hosted Linux x86-64 | `n=20` | **64.2 ms** p50 / **65.2 ms** p95 (load **3.65 s**) | 2026-12-05 |
| API `POST /classify` | Apple M1 virtual runner | `n=20` | **117.2 ms** p50 / **204.2 ms** p95 (load **11.00 s**) | 2026-12-05 |
| API `GET /nearby` & `GET /history` (cached) | Hosted Linux x86-64 + PostGIS | `n=20` | Nearby **29.2 ms** p50 / **30.3 ms** p95; History **6.8 ms** p50 / **7.3 ms** p95 | 2026-12-05 |
| Frontend saved demo / live OpenCLIP click → answer | Local Apple Silicon macOS headless Chrome | `n=5` | Saved cold **1,694.35 ms** (`45.47–738.7 ms`); live cold **2,126.82 ms** (`231.92–851.54 ms`) | 2026-12-05 |

## 7. What is NOT measured yet

- **Precision / recall on real Philadelphia resident photos** — Stage 5 field collection is deferred (Ismam cannot self-collect in Philly right now); v1 photo metrics use curated Wikimedia Commons cohorts (`n=60` and `n=30`), where CLIP pretraining overlap and capture differences remain unknown.
- **Pilot routing accuracy (`# correctly routed`)** — Stage 11 (10–20 Philly users over 2 weeks), not started.
- **4G cellular end-to-end latency** — not measured yet (Stage 8 measured on local loopback/Wi-Fi only).
- **Hosted deployment cost, memory, and uptime** — Stage 12, not started.
- **Lightweight CI 20-photo smoke evaluation** — planned for Stage 13 hardening.
- **Unsupported-input abstention rule** — experimental cosine-contrast rule admitted `1/5` locked-test unsupported controls (`train-report-2026-12-05.json`), so abstention is disabled in v1 and resident confirmation is mandatory.

## 8. What the model gets wrong

1. **Pothole vs. Dangerous Sidewalk (`eval-zero-shot-2026-12-04.md`, `train-report-2026-12-05.md`):** Close crops or curbside potholes next to broad pedestrian concrete lose travel-lane context and are misclassified as `sidewalk` (lowering locked-test `sidewalk` precision to **71.4%**).
2. **Illegal Dumping vs. Abandoned Vehicle (`eval-zero-shot-2026-12-04.md`):** Dumped vehicle parts and exposed wiring in a clearing triggered a **0.991** match score for `abandoned_vehicle` instead of `illegal_dumping` (true class ranked #2).
3. **Wide-scene streetlight outages & small vehicles (`train-report-2026-12-05.md`):** A missing lamp head or small rusted vehicle in a wide street scene dropped below dominant street/sidewalk visual cues; additionally, all **6** Stage 4 controls and **5** locked-test controls received forced supported labels (e.g., an operating night bus terminal with unlit-looking lamps).
