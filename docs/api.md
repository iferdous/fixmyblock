# FixMyBlock API

From the SSK checkout, start the loopback service and open Swagger.
The [interactive API docs](http://127.0.0.1:8000/docs) show the request forms,
response schemas, and error codes. The machine-readable contract is available
at [OpenAPI JSON](http://127.0.0.1:8000/openapi.json).

```sh
. ./scripts/ssk-env.sh
.venv/bin/python -B -m backend.app
```

Set `DATABASE_URL` to a restored PostGIS snapshot using your shell or the
checkout's private `.env`. See the [snapshot restore instructions](311-history.md).
The SSK environment points to the verified zero-shot weights by default.
`MODEL_PATH` can point to another copy of the same checkpoint. The API checks
its SHA-256 before loading. `ALLOWED_ORIGINS` accepts comma-separated HTTP
origins and defaults to `http://localhost:5173`. `MAX_UPLOAD_MB` can lower the
10 MiB photo cap, `CLIP_THREADS` sets the CPU thread count,
`OFFICIAL_311_FORM_URL` sets the HTTPS Philly311 portal link-out URL (verified in
[link-out.md](link-out.md)), and `PILOT_LOG_PATH` sets an optional JSONL path for
anonymous Stage 11 pilot feedback (`docs/pilot/README.md`).

## Requests and response contracts

| Endpoint | Response | Main fields |
| --- | --- | --- |
| `POST /classify` | `ClassifyResponse` | Three ordered suggestions with Philly311 service names, portal category names, agencies, match scores, `report_url`, the top route's next step, the locked evaluation note and `eval_n`, and `requires_confirmation` |
| `POST /classify/text` | `ClassifyResponse` | Text-mode fallback (`match_mode: "text"`) matching a written description against all eight v1 routes using OpenCLIP text embeddings, returning `report_url` and the separate 20-description evaluation note (`eval_n=20`) without logging the submitted text |
| `GET /nearby` | `NearbyResponse` | Separate exact and related report lists, full bucket counts, the radius and window, and feed coverage |
| `GET /history` | `WaitTimeResponse` | ZIP median and `n`, citywide median and `citywide_n`, and snapshot dates |
| `GET /history/table` | `HistoryTableResponse` | Paginated eligible ZIP medians, each with its own `n` |
| `POST /pilot/feedback` | `PilotFeedbackResponse` | Anonymous Stage 11 usability check-in (`yes` / `no` / `not_sure`), optional `P01`–`P20` participant ID, `clicked_311`, `top3_saved`, and `persisted` status without logging coordinates, photos, or names |
| `GET /health` | `HealthResponse` | Model readiness, checkpoint and prompt version, and database connectivity |

For example, from a second terminal with the SSK environment sourced, use the
privately archived rehearsal photo and public Philadelphia query examples.

```sh
. ./scripts/ssk-env.sh
API=http://127.0.0.1:8000
DEMO_PHOTO="$FIXMYBLOCK_ROOT/data/stage7/hosted-input-v1/demo-pothole.jpg"
curl --fail-with-body -sS -F "photo=@${DEMO_PHOTO};type=image/jpeg" "$API/classify"
curl --fail-with-body -sS -G "$API/nearby" --data-urlencode category=pothole \
  --data-urlencode lat=39.945 --data-urlencode lon=-75.229
curl --fail-with-body -sS -G "$API/history" --data-urlencode category=pothole \
  --data-urlencode zip_code=19143
```

Classification accepts a JPEG or PNG and optional `lat` and `lon` multipart
fields. The image's signature must match its declared type. The limit is
10 MiB and 4000×4000 pixels by default. The API honors orientation, makes a
metadata-free RGB copy at up to 1024 px on its longer side, and releases the
multipart upload before inference. Both copies stay in memory. Classification
and location results use `Cache-Control: no-store`. The launch command disables
URL and client-address access logs and ignores forwarded client addresses.

The 200 m and 90-day nearby search returns up to 20 reports. The full total
includes cases beyond the returned list. Without both coordinates,
`available` is false with `reason: "no_location"`. Always check `available`
before interpreting counts, and show the feed cutoff when `coverage_complete`
is false. Nearby report positions and distances are rounded. No street address
is exposed. History uses 730 days, suppresses medians below ten eligible
closures, and caches for an hour per completed snapshot. `as_of` is the source
cutoff and `ingested_at` is the ingest completion time.

The service admits 30 classifications per client per minute and 120 combined
history and nearby requests per client per minute. A 429 has a `Retry-After`
header. Errors have a human-readable `detail` and stable `code`. The photo
model and ZIP history can fail independently. An unavailable dependency gives
503 on the affected endpoint and appears in the health response. Match scores
are relative rankings, and the resident completes any submission with the city.

## Verification

Tests stub OpenCLIP for upload, EXIF GPS, routing, rate-limit, and HTTP contract
checks. The live workflow runs the real API on Linux with the restored PostGIS
snapshot and on hosted Apple Silicon with the pinned CPU model. It stores
aggregate receipts and uses the sealed history and reviewed demo from the SSK.
[Measured results](measurements/api-benchmark-2026-12-05.md) ·
[Hosted verification workflow](../.github/workflows/api-benchmark.yml)
