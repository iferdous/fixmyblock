# Architecture

The Stage 0 scaffold establishes the repository boundaries and checks the FastAPI and React
entry points. The following data flows describe the planned application.

```mermaid
flowchart LR
    Carto[Philadelphia CARTO] --> Ingest[311 ingest and refresh]
    Ingest --> DB[(Postgres and PostGIS)]
    Phone[Resident photo] --> React[React]
    React --> API[FastAPI]
    API --> Model[OpenCLIP category suggestions]
    API --> DB
    React --> City[Official Philly311 reporting]
```

- `pipeline/` will audit, filter, and refresh city source data.
- `ml/` will own the photo manifest, model evaluation, and optional training.
- `backend/` will join a resident-confirmed category with historical and nearby reports.
- `frontend/` will render the reporting guide and open the official city page.
- `docs/measurements/` will hold reproducible, publishable summaries. Raw datasets, model
  weights, and individual run artifacts belong in private storage on the SSK.

PostGIS will represent location and calculate distances in metres. Closure summaries will state the
request cohort, the data coverage date, and the number of eligible closed cases. The exact route
taxonomy belongs to the 311 data and official guidance. The photo model supplies suggestions.

Stage 1 records the source schema and adds the history ingest, route map, and update-aware
refresh. Its [ingest runbook](311-ingest.md) explains the service filter, audit receipts, and
freshness fields used by later stages.

Stage 2 adds the closure-time cohorts and indexed nearby-report queries. The
[history runbook](311-history.md) defines the date windows, sample thresholds,
cache refresh, and encrypted snapshot workflow.

Stage 3 freezes the six photo classes while retaining eight verified civic routes. The
[photo data plan](photo-data-plan.md) ties those classes to measured history and defines
scene-disjoint supervised splits, a held-out public baseline, and the private test lock.

Stage 4 measures the frozen [zero-shot baseline](zero-shot.md) on held-out public
photos. Stage 5 prepares the [private field intake](field-collection.md) for optional
contributions. The field and public cohorts use separate storage and receipts.

Stage 8 builds the mobile-first React frontend (`frontend/src/`) on top of the Stage 7 API:

- **Map library (MapLibre GL JS):** Picked `maplibre-gl` over Leaflet because it renders
  vector tiles over WebGL2 with dynamic browser styling for same-category vs. related and
  open vs. closed markers, using free hosted OpenFreeMap vector tiles
  (`https://tiles.openfreemap.org/styles/positron`, attributed to OpenFreeMap, OpenMapTiles,
  and OpenStreetMap contributors). Leaflet remains the documented fallback for devices
  without WebGL. All map-library imports stay isolated inside `frontend/src/map.tsx`, and
  no ZIP polygon boundary is drawn without an official boundary dataset.
- **Styling (plain CSS tokens):** Picked plain CSS with variables in `frontend/src/style.css`
  over Tailwind CSS to avoid extra build-time tooling and keep the design tokens explicit.
- **Demo-first landing flow:** Displays six privacy-cleared, EXIF-stripped demo photos first
  alongside upload and mobile camera inputs, falling back to `frontend/src/demo-data.json`
  with an explicit status badge whenever the live API is unavailable.
