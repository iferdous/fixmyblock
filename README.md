# FixMyBlock Philly

> Photograph a problem on your block — a pothole, dumped trash, graffiti — and get the right Philly 311
> category, how long it usually takes to close in your ZIP, and whether that block was already reported.
> You confirm the category; the city does the fixing.

**Status** · Stage 12 deploy configs ready — `backend/Dockerfile`, `fly.toml` + co-located PostGIS
Compose, `vercel.json` + GitHub Pages workflow, weekly 311 refresh workflow, and [ops/cost guide](docs/ops.md)
verified (live cloud provisioning pending owner billing/login sign-off). Pre-release.

[![CI](https://github.com/iferdous/FixMyBlock-311/actions/workflows/ci.yml/badge.svg)](https://github.com/iferdous/FixMyBlock-311/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue)
![Node](https://img.shields.io/badge/node-24_LTS-green)
![License](https://img.shields.io/badge/license-MIT-green)
![Zero-shot Top-1](https://img.shields.io/badge/zero--shot_Top--1-96.7%25-brightgreen)
![Locked test Top-1](https://img.shields.io/badge/locked_test_Top--1-90.0%25-brightgreen)

**Try it locally — 2 commands, no dataset login, no model key:**

```bash
npm --prefix frontend run dev
# + in a second terminal, with the Python env active:
# .venv/bin/python -B -m backend.app
```

[Local demo instructions →](#try-it-yourself)

Live demo: not yet deployed — the app runs locally with the seeded demo dataset (6 photos) and the
live API on `localhost:8000`. See [Try it yourself](#try-it-yourself).

![Pothole on Woodland Ave — classified as Pothole Repair, median 24.14 days in ZIP 19143 (n=328)](frontend/public/demo-photos/pothole-woodland.jpg)

*A resident photographs a pothole on Woodland Ave. FixMyBlock suggests **Pothole Repair → Department of
Streets (Street Defect)**, median **24.14 days** to close in ZIP 19143 (**n=328**) vs **12.04 days**
citywide (**n=8,988**), with similar reports nearby. The resident confirms the category and finishes
the report through the city's own service.*

## What it does — in 30 seconds

- **Classifies the photo** — OpenCLIP ViT-B/32 suggests the Top-3 Philly 311 categories with match
  scores ([classify.py](backend/app/classify.py)). The resident confirms one; the model never files
  anything on its own.
- **Routes it correctly** — the confirmed category maps to the exact 311 service type and city
  department, with what happens next ([routing.csv](pipeline/routing.csv)).
- **Shows the wait + the neighbours** — **730-day** median time-to-close for that category in your
  ZIP (always with `n`, suppressed below **10**), plus similar public reports within **200 m** in the
  last **90 days** on a map ([history.py](backend/app/history.py)).

## The example that proves it — Woodland Ave

| Step | What happens |
| --- | --- |
| **1. Photo** | A resident photographs a vehicle on Woodland Avenue. |
| **2. Suggest** | FixMyBlock suggests **Abandoned Vehicle** from the Top-3 (resident confirms it). |
| **3. Route** | Route to the **Philadelphia Police Department** — [reporting guidance](https://www.phila.gov/services/streets-sidewalks-alleys/report-a-problem-on-a-city-street-sidewalk-or-alley/report-an-abandoned-vehicle/) |
| **4. Wait** | Median time to close for comparable cases with `n` — e.g., potholes in ZIP 19143 take **24.14 days (n=328)** vs **12.04 days citywide (n=8,988)** ([median-table.json](docs/measurements/median-table.json)). |
| **5. Nearby** | Similar public reports within **200 m** over **90 days**, plotted on the MapLibre map. |
| **6. Finish** | The resident finishes the report through the city's own service. FixMyBlock does not file it. |

## What has been measured

Every number below comes directly from [the evaluation scoreboard](docs/scoreboard.md) and its
checked-in JSON receipts.

| Evidence | Measured result | Scope |
| --- | --- | --- |
| 311 history snapshot | **426,261 service tickets** through Nov 3, 2026; **359** eligible vs **18** sparse ZIP cohorts (`n >= 10`) | Service tickets only (**56.94%** / `3,410,200` of `5,989,519` CARTO rows are info requests) ([scoreboard](docs/scoreboard.md#5-wait-time-medians-and-10-zip-coverage-730-day-window-through-nov-3-2026)) |
| 10-ZIP random coverage | **78/80 (97.5%)** `(category, ZIP)` pairs have `n >= 10` | 10 unflagged Philadelphia ZIPs (`seed=42`, 2 sparse: `19103/abandoned_vehicle` `n=5`, `19115/vacant_lot` `n=7`) ([zip-coverage-2026-12-05.json](docs/measurements/zip-coverage-2026-12-05.json)) |
| Wait time — potholes, ZIP 19143 | **24.14 days median (n=328)** vs **12.04 days citywide (n=8,988)** | Median, not mean; 730-day window ([median-table.json](docs/measurements/median-table.json)) |
| Zero-shot baseline | **96.7% Top-1 (58/60)**, **100.0% Top-3 (60/60)** | Curated Wikimedia Commons cohort, `n=60` (10/category), prompts `v1` ([eval-zero-shot-2026-12-04.md](docs/measurements/eval-zero-shot-2026-12-04.md)) |
| Locked independent test | **90.0% Top-1 (27/30)**, **100.0% Top-3 (30/30)**; Wilson 95% CI **74.4–96.5%** | Separate locked Commons test, `n=30` (5/category); weakest precision **71.4%** (`sidewalk`) ([train-report-2026-12-05.md](docs/measurements/train-report-2026-12-05.md)) |
| Model selection | Linear probe **83.3% Top-1 (15/18)**; projection **94.4% (17/18)** — neither qualified | Validation gate required +5 points (`18/18`); two-stage/LoRA/CNN deferred ([model-study.md](docs/model-study.md)) |
| API latency | Classify **64.2 ms p50** / **65.2 ms p95** (Linux); Nearby **29.2 ms p50**; History **6.8 ms p50** | Sequential loopback, `n=20`/endpoint; load **3.65 s** Linux / **11.00 s** Apple M1 ([api-benchmark-2026-12-05.md](docs/measurements/api-benchmark-2026-12-05.md)) |
| Zero-shot CPU latency | Load **1.86 s**; inference **55.27 ms mean** / **61.37 ms p95** | Hosted Linux CPU, `n=66` ([eval-zero-shot-2026-12-04.md](docs/measurements/eval-zero-shot-2026-12-04.md)) |
| Frontend smoke (local Chrome) | Saved demo **1,694.35 ms** first card; live OpenCLIP clicks **231.92–851.54 ms** (`n=5`) | Local Apple Silicon macOS headless Chrome; 4G not measured ([frontend-stage8-2026-12-05.md](docs/measurements/frontend-stage8-2026-12-05.md)) |
| Text-only fallback (Stage 9) | **100.0% Top-1 (20/20)**, **100.0% Top-3 (20/20)** vs **95.0% (19/20)** keyword baseline | Separate text-mode benchmark, `n=20` descriptions across 8 v1 routes ([eval-text-2026-12-05.md](docs/measurements/eval-text-2026-12-05.md)) |

*Worst confusion & scope:* On the `n=30` locked test, 2 of 3 errors confused `pothole` or
`streetlight` with `sidewalk` (`71.4%` sidewalk precision; see [the full confusion matrix](docs/scoreboard.md#3-locked-test-confusion-matrix-n30-stage-6-zero-shot)).
The **96.7%** and **90.0%** are on small, curated Wikimedia Commons cohorts (**60** and **30**
photos) — not accuracy on real Philadelphia reports. Match scores are uncalibrated.

<details>
<summary>How to reproduce the measurements (3 commands)</summary>

```sh
python -m ml.evaluate --manifest "$FROZEN_DATASET/public_eval.csv" --images "$FROZEN_DATASET/images" --prompts v1 --model ViT-B-32 --output docs/measurements/eval-zero-shot.json
python -m pipeline.ingest_311 --start 2026-10-01 --end 2026-11-01 --output-dir "$PRIVATE_OUTPUT"
python -m scripts.benchmark_api --photo "$DEMO_PHOTO" --log "$API_LOG" --output docs/measurements/api-benchmark.json --nearby 39.934 -75.231
```

</details>

[Full evaluation scoreboard](docs/scoreboard.md) ·
[Results and errors](docs/measurements/eval-zero-shot-2026-12-04.md) ·
[Evaluation method](docs/zero-shot.md) ·
[Stage 6 measurements](docs/measurements/train-report-2026-12-05.md) ·
[Study protocol](docs/model-study.md) ·
[Measured median table](docs/measurements/median-table.json) ·
[Backend measurements](docs/measurements/api-benchmark-2026-12-05.md) ·
[Stage 8 frontend measurements](docs/measurements/frontend-stage8-2026-12-05.md) ·
[Stage 9 text evaluation](docs/measurements/eval-text-2026-12-05.md)

## How it works

```mermaid
flowchart LR
    A[Photo / ZIP] --> B[OpenCLIP<br/>Top-3 suggestions]
    B --> C[Resident confirms<br/>one category]
    C --> D[Routing<br/>311 service + dept]
    D --> E[PostGIS<br/>median + nearby]
    E --> F[React + MapLibre<br/>cards + map]
    A -.-> G[CARTO 311 history<br/>426,261 tickets]
    G --> E
```

- **Classify** (`backend/app/classify.py`, `ml/`) — OpenCLIP ViT-B/32, prompts `v1`, relative
  match scores. The model suggests; the resident decides.
- **Route** (`backend/app/routing.py`) — confirmed category → exact 311 service type + department.
- **History** (`backend/app/history.py`, `pipeline/`) — PostGIS medians by category/ZIP with `n`,
  nearby **200 m / 90 days**. Snapshot through Nov 3, 2026.
- **API** (`backend/app/main.py`) — FastAPI, `POST /classify`, `POST /classify/text`, `GET /nearby`,
  `GET /history`, `429` with `Retry-After`, EXIF stripped in memory.
- **Frontend** (`frontend/src/`) — React + TypeScript + Vite + MapLibre GL JS, 6 demo photos,
  `"Report to Philly 311 →"` + `"Copy category name"`, text-only fallback, `"Saved demo only"` badge
  when the live API is down.

[Architecture choices](docs/architecture.md)

## Try it yourself

No dataset login and no model key are needed for the saved demo — the seeded demo dataset (6 photos
in [demo-data.json](frontend/src/demo-data.json)) runs from the repo alone. Full history medians
and nearby queries use the documented PostGIS ingest/restore path (see
[docs/311-history.md](docs/311-history.md)), and the public 311 feed snapshot ends on **November 3,
2026**, so nearby results disclose partial coverage whenever the requested window extends past it.

```bash
git clone https://github.com/iferdous/FixMyBlock-311.git
cd FixMyBlock-311
python3.11 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
```

<details>
<summary>Run the checks, the API, and the frontend</summary>

```sh
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest -q
npm --prefix frontend test
npm --prefix frontend run build
```

Run the API with `.venv/bin/python -B -m backend.app` (local [Swagger UI](http://127.0.0.1:8000/docs)
at `http://127.0.0.1:8000/docs` when running; see [API runbook](docs/api.md) for `MODEL_PATH` and
`DATABASE_URL` setup). Run the frontend dev server with `npm --prefix frontend run dev`.

See also the [architecture overview](docs/architecture.md), the
[311 ingest runbook](docs/311-ingest.md), the
[history methodology and restore instructions](docs/311-history.md), and
[workflow reliability and reruns](docs/actions.md). Ubuntu CI uses the CPU builds of the same
pinned Torch and Torchvision releases in [ci.yml](.github/workflows/ci.yml).

</details>

<details>
<summary>Environment — verified versions</summary>

Verified on native Apple Silicon on December 4, 2026.

| Tool | Verified version |
| --- | --- |
| Python | 3.11.18 (arm64) |
| Node / npm | 24.14.0 (arm64) / 11.9.0 |
| Git | 2.39.5 |
| PyTorch / OpenCLIP | 2.15.0 / 4.2.2 |
| Docker | CLI 29.5.2 installed, daemon inactive |

CI checks Python 3.11 and Node 24 on Ubuntu and macOS. Node 24 is the supported LTS line selected
for this scaffold. [Node.js release schedule](https://nodejs.org/en/about/previous-releases)

</details>

## What it doesn't do — yet

- **No real Philadelphia report photos in v1.** The baseline is **60** licence-checked Wikimedia
  Commons photos (internet photos), not Philly reports. Field collection (Stage 5) is deferred —
  Ismam cannot self-collect right now. See [docs/photo-data-plan.md](docs/photo-data-plan.md),
  [docs/field-collection.md](docs/field-collection.md), and
  [docs/stage-0-5-audit.md](docs/stage-0-5-audit.md).
- **CARTO `media_url` attachments exist in the schema but are not yet audited or used** —
  decision pending on whether Stage 4 switches to them.
- **No precision / false-positive rate on real reports.** The **96.7%** and **90.0%** are on small
  curated Commons cohorts (**60** / **30** photos); weakest locked-test precision is **71.4%**
  (`sidewalk`, due to `pothole`/`streetlight -> sidewalk` confusions). Real-report conditions may
  differ, and overlap with CLIP's pretraining data is unknown
  ([scoreboard](docs/scoreboard.md#8-what-the-model-gets-wrong)).
- **Sparse ZIPs (`n < 10`), text-mode limits, and unmeasured items.** **18** ZIP cohorts across the
  citywide snapshot (and **2 of 80** pairs in the 10-ZIP sample) lack 10 closed cases and fall back
  to citywide medians; text-only matching (`n=20`) uses hand-written prompts and is separate from
  photo accuracy; Stage 11 pilot routing, 4G cellular latency, and Stage 12 hosting cost are **not
  yet measured** ([scoreboard](docs/scoreboard.md#7-what-is-not-measured-yet)).
- **The rejection rule is disabled for v1.** The experimental rule admitted **1 of 5** unsupported
  test photos, so it is off — residents must confirm every suggestion
  ([train-report-2026-12-05.md](docs/measurements/train-report-2026-12-05.md)). All **6**
  unsupported controls in the baseline received a forced supported label.
- **Match scores are not probabilities.** They are uncalibrated cosine-similarity scores. The UI
  shows them as match scores, never as `"71% sure"`.
- **No filing on your behalf.** FixMyBlock routes and links out to
  [the official Philly311 portal](docs/link-out.md) with a copy-category button. It does not submit
  a report for you.
- **No live public demo yet.** The app runs locally via `npm --prefix frontend run dev` and
  `.venv/bin/python -B -m backend.app`.
- **The city rebuilt its own 311 app.** FixMyBlock is not a 311 replacement — the edge is
  classifier + routing + wait time + duplicates only.

## Tech stack

| Layer | Tool |
| --- | --- |
| Data | Philadelphia CARTO SQL API and PostgreSQL with PostGIS |
| Classification | PyTorch and OpenCLIP ViT-B/32 with LAION-2B weights (`laion2b_s34b_b79k`) |
| API | Python 3.11, FastAPI, and Pydantic |
| Frontend | React 19, TypeScript, Vite, and MapLibre GL JS |
| Verification | Ruff, pytest, Vitest, Playwright smoke, and GitHub Actions |

[Photo plan](docs/photo-data-plan.md) ·
[Labelling guide](ml/LABELLING.md) ·
[Privacy rules](docs/privacy.md) ·
[Project budget](docs/budget.md) ·
[Operations & deploy guide](docs/ops.md)

## Deployment & monthly cost (verified Dec 5, 2026)

Hosting configs are ready for **Vercel Hobby** (primary static frontend + per-PR preview URLs) and
**GitHub Pages** (fallback), paired with **Fly.io** (`shared-cpu-1x`, 1 GB RAM + 512 MB swap)
running the containerized FastAPI + OpenCLIP service alongside a co-located Postgres + PostGIS
instance. Full commands, `fly logs`, UptimeRobot 5-minute `/health` setup, and the weekly 311
refresh runbook live in [docs/ops.md](docs/ops.md).

| Service | Provider | Plan | Cost / month (verified Dec 5, 2026) | If it grows |
| --- | --- | --- | --- | --- |
| Frontend (primary) | Vercel | Hobby (personal, non-commercial) | **$0** | 100 GB bandwidth / 1M edge reqs; Pro is $20/mo |
| Frontend (fallback) | GitHub Pages | Free (`.github/workflows/pages.yml`) | **$0** | 1 GB site / 100 GB soft bandwidth; no PR previews |
| API + Co-located DB | Fly.io (`ewr`) | `shared-cpu-1x`, 1 GB RAM + 512 MB swap | **~$6.70** | Extra RAM +$6.00/GB/mo; shared VM crash affects both API & DB |
| Persistent cache & DB volume | Fly.io Volumes | 10 GB (`fixmyblock_data`, $0.15/GB/mo) | **~$1.50** | Expand at $0.15/GB/mo; HF weights stay off git |
| Uptime monitor | UptimeRobot | Free (5-min `/health` ping, email alert) | **$0** | 60-sec interval requires paid tier |
| **Total (planned)** | | **Within $0–$10/mo target** | **~$8.20 / mo** | Pending owner billing approval before provisioning |

**One-command manual 311 refresh** (automated every Sunday `06:00 UTC` by
[weekly-refresh.yml](.github/workflows/weekly-refresh.yml)):

```bash
DATABASE_URL="postgresql://..." .venv/bin/python -m pipeline.refresh_311 --output-dir /tmp/fixmyblock-refresh
```

## Project structure

```text
backend/app/        # FastAPI: classify, routing, history, uploads, limits
pipeline/           # 311 ingest → PostGIS
ml/                 # CLIP prompts, eval harness, labelling guide
frontend/src/       # React + TypeScript + Vite + MapLibre
scripts/            # Benchmark, eval, ingest, demo-seeding tooling
docs/               # Architecture, measurements, runbooks, Stage 11 pilot templates
docs/measurements/  # Receipts — every number in "What has been measured" comes from here
```

## Tests

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest -q
npm --prefix frontend test
npm --prefix frontend run build
```

See [docs/actions.md](docs/actions.md) for workflow reliability and reruns. On the latest checks,
pytest passes **163** unit/contract tests (`12` integration tests require PostGIS/network) and
Vitest passes **23** frontend tests across **5** files.

<details>
<summary>Name check — why "FixMyBlock Philly"</summary>

**FixMyBlock Philly** follows the name of the GitHub repository created for this project. The city
qualifier helps distinguish it from existing projects. The GitHub name scan was run on December 4,
2026. The frontend package is private.

| Candidate | Exact repository name found in GitHub search | Decision |
| --- | --- | --- |
| FixMyBlock | Yes, including civic projects | Keep with the Philly qualifier |
| fixmyblock-philly | None in the search results | Use as the basis for the private frontend package name |
| PhillyFix | None in the search results | Alternative |
| BlockReport | Yes, including unrelated software | Alternative |
| 311Lens | Yes, for NYC 311 analytics | Alternative |
| PotholeLens | None in the search results | Too narrow for the proposed categories |

</details>

## License

MIT — see [LICENSE](LICENSE).
