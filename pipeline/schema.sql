-- Philadelphia CARTO service history. Coordinates stay in the private database.
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS service_requests (
    service_request_id text PRIMARY KEY,            -- Stable city case identifier
    service_name text NOT NULL,                      -- Broad CARTO service group
    service_type text,                               -- Subtype, such as Pothole Repair
    service_code text,                               -- City's published code where available
    agency_responsible text,                         -- Historical agency as published
    status text NOT NULL,                            -- City's current case state
    requested_datetime timestamptz NOT NULL,          -- Creation time and cohort boundary
    updated_datetime timestamptz,                     -- Source version for stale-write protection
    closed_datetime timestamptz,                      -- Recorded administrative closure, when present
    zip_code text CHECK (zip_code ~ '^[0-9]{5}$'),      -- Normalized from CARTO's zipcode
    lat double precision,                            -- WGS84 latitude for verified pairs
    lon double precision,                            -- WGS84 longitude for verified pairs
    geom geography(Point, 4326) GENERATED ALWAYS AS (
        CASE WHEN lon IS NOT NULL THEN ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography END
    ) STORED,                                        -- Geography distances are in metres
    source_row_hash text NOT NULL,                    -- Hash of all retained normalized source fields
    ingested_at timestamptz NOT NULL DEFAULT now(),    -- First committed load
    updated_at timestamptz NOT NULL DEFAULT now(),     -- Last committed content change
    CHECK ((lat IS NULL) = (lon IS NULL)),
    CHECK (lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180)
);

CREATE INDEX IF NOT EXISTS idx_service_requests_geom
    ON service_requests USING gist (geom) WHERE geom IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_service_requests_service_zip
    ON service_requests (service_name, service_type, zip_code, requested_datetime);
CREATE INDEX IF NOT EXISTS idx_service_requests_requested
    ON service_requests (requested_datetime);
CREATE INDEX IF NOT EXISTS idx_service_requests_closed
    ON service_requests (closed_datetime) WHERE closed_datetime IS NOT NULL;

-- Remember source versions for previously admitted cases reclassified as information requests.
CREATE TABLE IF NOT EXISTS information_reclassifications (
    service_request_id text PRIMARY KEY,
    updated_datetime timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS routing (
    service_name text NOT NULL,                       -- Broad group in CARTO
    service_type text NOT NULL,                       -- Exact subtype, or '' for an audit-only exclusion
    category_id text,                                 -- Stable product category shared by equivalent subtypes
    category text,                                    -- Resident-facing and portal label
    agency text,                                      -- Current route supported by city guidance
    what_happens_next text,                           -- Plain-language route description
    in_scope boolean NOT NULL,                        -- Serving eligibility
    reason text NOT NULL,                             -- Why this route or explicit exclusion exists
    source_url text,                                  -- Official guidance supporting the route
    PRIMARY KEY (service_name, service_type),
    CHECK (
        NOT in_scope OR (
            service_type <> '' AND category_id IS NOT NULL AND category IS NOT NULL
            AND agency IS NOT NULL AND what_happens_next IS NOT NULL AND source_url IS NOT NULL
        )
    )
);

CREATE TABLE IF NOT EXISTS ingest_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- Resume and receipt identifier
    mode text NOT NULL CHECK (mode IN ('backfill', 'refresh')),
    source_url text NOT NULL,                             -- Sanitized public endpoint for this plan
    plan jsonb NOT NULL,                                  -- Immutable date windows and source snapshot
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz                               -- Set after all planned windows commit
);
ALTER TABLE ingest_runs ADD COLUMN IF NOT EXISTS receipt jsonb;

CREATE TABLE IF NOT EXISTS ingest_windows (
    run_id bigint NOT NULL REFERENCES ingest_runs (id),
    kind text NOT NULL CHECK (kind IN ('created', 'recheck', 'updated')),
    calendar_day date NOT NULL,                       -- Local day in America/New_York
    counts jsonb NOT NULL,                            -- Per-window audit totals saved with the rows
    rejects jsonb NOT NULL,                           -- Private case IDs and validation reason codes
    PRIMARY KEY (run_id, kind, calendar_day)
);
