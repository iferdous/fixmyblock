# Stage 8 frontend verification and measurements

Measured December 5, 2026 on native Apple Silicon with local headless Google Chrome
against the production Vite build (`frontend/tests/smoke.mjs`).

## Architecture picks

- **Map library:** `maplibre-gl` (MapLibre GL JS) using free OpenFreeMap vector tiles
  (`https://tiles.openfreemap.org/styles/positron`), attributed to OpenFreeMap,
  OpenMapTiles, and OpenStreetMap contributors. Isolated solely inside
  [frontend/src/map.tsx](../../frontend/src/map.tsx).
- **Styling:** Plain CSS with portfolio design tokens in
  [frontend/src/style.css](../../frontend/src/style.css).

## Demo-photo checklist (6 of 6 verified)

Each committed file in `frontend/public/demo-photos/` passed visual review, EXIF/comment
verification (`ml.photo_privacy.checked_jpeg`), OpenCLIP ViT-B/32 Top-1 classification,
ZIP cohort threshold (`n >= 10`), and nearby public 311 match check (`total_count >= 1`).

| Case ID | Photo ID | Category | Top-1 score | ZIP | Median (n) | Nearby (200 m / 90 d) | Licence | EXIF / Privacy |
| --- | --- | --- | ---: | --- | ---: | ---: | --- | --- |
| `pothole-woodland` | `PUB-61002` | `pothole` | 0.9907 | `19143` | 24.14 d (`n=328`) | 1 | `CC-BY-SA-4.0` | Cleared, EXIF stripped |
| `abandoned-vehicle-south` | `PUB-42015` | `abandoned_vehicle` | 1.0000 | `19148` | 210.82 d (`n=317`) | 5 | `CC-BY-SA-4.0` | Plate masked, EXIF stripped |
| `graffiti-bella-vista` | `PUB-43016` | `graffiti` | 1.0000 | `19147` | 5.41 d (`n=1120`) | 1 | `CC-BY-SA-4.0` | Cleared, EXIF stripped |
| `illegal-dumping-kensington` | `PUB-44004` | `illegal_dumping` | 0.9999 | `19134` | 6.89 d (`n=2157`) | 4 | `CC-BY-SA-3.0` | Cleared, EXIF stripped |
| `streetlight-north-philly` | `PUB-45006` | `streetlight` | 1.0000 | `19122` | 89.95 d (`n=99`) | 1 | `CC-BY-4.0` | Cleared, EXIF stripped |
| `sidewalk-powelton` | `PUB-46004` | `sidewalk` | 0.9999 | `19104` | 16.67 d (`n=187`) | 2 | `CC-BY-SA-4.0` | Cleared, EXIF stripped |

## Timed Playwright runs (local Chrome, not CI)

| Mode | Badge rendered | First card load | 5-round click → answer (ms) | Mobile 375 px order |
| --- | --- | ---: | --- | --- |
| Saved demo (API offline) | `Saved demo only` | 1,694.35 ms | `738.7, 45.47, 63.03, 84.12, 110.4` | Answer (`y=1229`) above map (`y=2770`) |
| Live OpenCLIP API (`127.0.0.1:8000`) | `Live API: connected` | 2,126.82 ms | `851.54, 244.33, 240.97, 231.92, 292.78` | Answer (`y=1105`) above map (`y=2646`) |

- **Scope notes:** Live Playwright runs exercised the real Stage 7 OpenCLIP ViT-B/32
  classifier over HTTP while Docker/PostGIS was inactive locally (confirming the
  WaitTime card's independent fallback error state without hiding Top-3 or Routing).
  4G mobile network latency was not measured. Playwright ran locally on macOS Chrome
  and is not yet wired into GitHub Actions CI.
- **Machine-readable receipt:** [frontend-stage8-2026-12-05.json](frontend-stage8-2026-12-05.json)
