# FixMyBlock Philly — Stage 12 Operations & Deployment Guide

> **Deployment status:** Deployment configs, Dockerfile, weekly refresh automation, cost verification, and pre-deploy verification tests are complete in the repository. Live cloud provisioning awaits owner account login and billing sign-off (`docs/budget.md`).

## 1. Architecture & approved hosting choices (Step 12.1)

| Component | Chosen option | Fallback / alternative documented | Key tradeoff |
| --- | --- | --- | --- |
| **Frontend** | **Vercel Hobby** (`vercel.json`) | **GitHub Pages** (`.github/workflows/pages.yml`) | Vercel gives per-PR preview URLs on non-commercial hobby tier; GitHub Pages requires zero extra account billing (`VITE_BASE_PATH=/FixMyBlock-311/`). |
| **API** | **Fly.io** (`fly.toml`, `backend/Dockerfile`) | Render Starter / Standard | OpenCLIP ViT-B/32 (~350 MB weights) + PyTorch CPU needs ~1 GB RAM (`shared-cpu-1x` 1 GB + 512 MB swap); Render's 512 MB tiers are too tight. |
| **Database** | **Co-located Postgres + PostGIS** (`deploy/docker-compose.yml`, Fly volume) | Neon Free (`$0`, 1 GB limit) | Sharing the Fly VM keeps Postgres+PostGIS at `$0` extra compute, with the explicit tradeoff that a single VM crash takes both API and DB down. |

## 2. Verified monthly cost table (checked December 5, 2026)

| Service | Provider | Plan / config | Verified cost / month | Verified on & source | What happens if it grows / exceeds free limits |
| --- | --- | --- | --- | --- | --- |
| **Frontend (primary)** | Vercel | Hobby (personal, non-commercial) | **$0 / month** | Dec 5, 2026 ([vercel.com/pricing](https://vercel.com/pricing)) | 100 GB bandwidth / 1M edge requests / 4h active CPU; pauses/throttles until next 30-day cycle or upgrade to Pro ($20/mo). Commercial use requires Pro. |
| **Frontend (fallback)** | GitHub Pages | Free (public repo) | **$0 / month** | Dec 5, 2026 ([docs.github.com/en/pages](https://docs.github.com/en/pages)) | 1 GB site limit / 100 GB soft bandwidth/mo; no per-PR preview URLs. |
| **API + Co-located DB** | Fly.io | `shared-cpu-1x`, 1 GB RAM, 512 MB swap (`ewr`) | **~$6.70 / month** continuous | Dec 5, 2026 ([fly.io/docs/about/pricing](https://fly.io/docs/about/pricing/)) | Extra RAM costs $6.00/GB/mo; higher CPU (`shared-cpu-4x` 1 GB) is ~$8.78/mo; egress $0.02/GB NA/EU. |
| **Persistent Volume** | Fly.io Volumes | `fixmyblock_data` (~10 GB for HF cache + PostGIS + pilot JSONL) | **~$1.50 / month** ($0.15/GB/mo) | Dec 5, 2026 ([fly.io/docs/about/pricing](https://fly.io/docs/about/pricing/)) | Expand volume size at $0.15/GB/mo (`>=` 1 GB min). Never commits weights or logs to git. |
| **Alternative separate DB** | Neon *(not chosen)* | Free tier (1 GB storage, 100 CU-h/mo, PostGIS included) | **$0 / month** | Dec 5, 2026 ([neon.com/pricing](https://neon.com/pricing)) | Scales to zero after 5 min idle; our compressed snapshot is 31 MB (~3% of 1 GB limit). Beyond 1 GB requires paid usage ($0.35/GB-mo). |
| **Uptime Monitor** | UptimeRobot | Free (HTTP GET `/health`, 5-min interval, email alerts) | **$0 / month** | Dec 5, 2026 ([uptimerobot.com/pricing](https://uptimerobot.com/pricing/)) | Up to 50 monitors; 60-second check intervals require paid tiers. |
| **Total (chosen stack)** | **Vercel + Fly.io (`ewr`)** | Single-VM API + Postgres+PostGIS + 10 GB volume | **~$8.20 / month** *(within $0–$10/mo target)* | Dec 5, 2026 | Exceeds $10/mo only if upgraded to >1 GB RAM (`+$6/GB`) or high egress. **Requires owner billing approval before creation.** |

*Reference comparisons verified Dec 5, 2026: Fly Managed Postgres Basic starts at $38/mo (excluded as over budget); Render Free web service sleeps after 15 min (~1 min wake-up) with 512 MB RAM and Render Free Postgres expires in 30 days (paid Postgres Starter $6/mo).*

## 3. Container & local pre-flight test

Verify the exact Docker image locally before provisioning Fly.io (`Docker` desktop daemon must be running):

```bash
docker compose -f deploy/docker-compose.yml up --build -d
curl -fsS http://127.0.0.1:8000/health
docker compose -f deploy/docker-compose.yml down
```

Note on model weights: `backend/Dockerfile` installs CPU-only PyTorch wheels (`https://download.pytorch.org/whl/cpu`) and **never copies weights or `data/` into the image**. With `ALLOW_MODEL_DOWNLOAD=true` and `HF_HOME=/data/hf_cache`, the container downloads and SHA-256-verifies `laion/CLIP-ViT-B-32-laion2B-s34b-b79k` (`open_clip_model.safetensors`) once on startup onto the mounted volume.

## 4. Deploy workflow (once accounts are authenticated)

1. **Fly.io API + co-located PostGIS volume:**
   ```bash
   fly auth login
   fly apps create fixmyblock-philly-api
   fly volumes create fixmyblock_data --region ewr --size 10 --yes
   # Provision PostGIS sidecar/process or Neon Free, load pipeline/schema.sql and SSK dump,
   # then set DATABASE_URL as a Fly secret:
   fly secrets set DATABASE_URL="postgresql://..." ALLOWED_ORIGINS="https://<your-vercel-app>.vercel.app"
   fly deploy
   ```
   Remember: `ALLOWED_ORIGINS` must list explicit `https://` origins (never `*`).

2. **Frontend — Vercel (primary) or GitHub Pages (fallback):**
   - **Vercel:** Connect `iferdous/FixMyBlock-311` in Vercel (`vercel.json` sets `npm --prefix frontend run build` and `frontend/dist`), set `VITE_API_BASE_URL=https://fixmyblock-philly-api.fly.dev`, and deploy. Pull requests automatically receive Vercel preview URLs — use those PR preview links when testing Stage 11 UI fixes before merging.
   - **GitHub Pages (fallback):** Enable Pages (GitHub Actions source) in repository settings and trigger:
     ```bash
     gh workflow run pages.yml -f api_base_url="https://fixmyblock-philly-api.fly.dev"
     ```

3. **Live post-deploy verification checklist (required before Stage 12 gate):**
   ```bash
   .venv/bin/python scripts/verify_live_deploy.py \
     --api-url https://fixmyblock-philly-api.fly.dev \
     --frontend-origin https://<your-vercel-app>.vercel.app \
     --output docs/measurements/live-deploy-YYYY-MM-DD.json
   ```
   - Open the live frontend on desktop + mobile viewport and confirm demo photo → 4 cards loads in `< 10 s` with zero browser CORS console errors.
   - Temporarily stop or disconnect the API (`fly machine stop ...`), reload the live frontend, and verify the **"Saved demo only"** badge + 6 seeded demo photos still work cleanly.

## 5. Weekly 311 refresh & monitoring

- **Automated weekly refresh:** [`.github/workflows/weekly-refresh.yml`](../.github/workflows/weekly-refresh.yml) runs every Sunday at `06:00 UTC` (`0 6 * * 0`). Configure the `DATABASE_URL` repository secret cleanly before enabling live refreshes. Wait-time medians are computed on read directly from `service_requests` + `routing`, and the job runs `scripts/build_median_table.py` + `scripts/record_refresh.py` to generate a weekly receipt (`docs/measurements/refresh-<date>.md`). GitHub's built-in workflow failure email notifies the owner on errors.
- **One-command manual 311 refresh:**
  ```bash
  DATABASE_URL="postgresql://..." .venv/bin/python -m pipeline.refresh_311 --output-dir /tmp/fixmyblock-refresh
  ```
- **API logs (one command, no PII/coordinates/forwarded IPs):**
  ```bash
  fly logs -a fixmyblock-philly-api
  ```
- **Uptime monitor:** Add an HTTP `GET` check on `https://fixmyblock-philly-api.fly.dev/health` in UptimeRobot Free (5-minute interval, email alert if unreachable for >1 hour), and record the public status page/monitor details once active.
