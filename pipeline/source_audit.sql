-- Run each read-only statement separately through the public CARTO SQL API.

-- Exact field metadata without case rows
SELECT * FROM public_cases_fc LIMIT 0;

-- Whole-table scope, published keys, and freshness
SELECT
    count(*) AS total,
    count(DISTINCT service_request_id) AS distinct_request_ids,
    count(*) FILTER (WHERE service_code = 'SR-IR01'
        AND service_name = 'Information Request'
        AND service_type = 'Information Request') AS information_requests,
    count(*) FILTER (WHERE
        (service_code IS NOT DISTINCT FROM 'SR-IR01'
            OR service_name IS NOT DISTINCT FROM 'Information Request'
            OR service_type IS NOT DISTINCT FROM 'Information Request')
        AND (service_code IS DISTINCT FROM 'SR-IR01'
            OR service_name IS DISTINCT FROM 'Information Request'
            OR service_type IS DISTINCT FROM 'Information Request')
    ) AS information_conflicts,
    min(requested_datetime) AS earliest_created,
    max(requested_datetime) AS latest_created,
    max(updated_datetime) AS latest_updated,
    count(*) FILTER (WHERE updated_datetime IS NULL) AS missing_update_time
FROM public_cases_fc;

-- The first 30 broad service names and the source status breakdown
SELECT service_name, count(*) AS n
FROM public_cases_fc
GROUP BY service_name
ORDER BY n DESC, service_name
LIMIT 30;

SELECT status, count(*) AS n
FROM public_cases_fc
GROUP BY status
ORDER BY n DESC, status;

-- Test the geographic sanity bounds and missing values
SELECT
    count(*) FILTER (WHERE lat IS NULL OR lon IS NULL) AS missing_either,
    count(*) FILTER (WHERE (lat IS NULL) <> (lon IS NULL)) AS partial_pairs,
    count(*) FILTER (WHERE zipcode IS NULL OR zipcode !~ '^[0-9]{5}$')
        AS missing_or_invalid_zip,
    min(lat) AS min_lat, max(lat) AS max_lat,
    min(lon) AS min_lon, max(lon) AS max_lon,
    count(*) FILTER (WHERE lat NOT BETWEEN 39.8 AND 40.2
        OR lon NOT BETWEEN -75.35 AND -74.9) AS outside_guardrails,
    date_trunc('day', max(requested_datetime)) AS most_recent_day
FROM public_cases_fc
WHERE service_code IS DISTINCT FROM 'SR-IR01';

-- Information filter, historical census, and independently counted complement
SELECT
    count(*) FILTER (WHERE service_code = 'SR-IR01'
        OR service_name IN ('Information Request', 'Directory Assistance')
        OR service_type IN ('Information Request', 'Directory Assistance - IR')) AS info_total,
    count(*) FILTER (WHERE service_name = 'Directory Assistance'
        OR service_type = 'Directory Assistance - IR') AS directory_total,
    count(*) FILTER (WHERE service_type = 'Information Request'
        AND service_name IS DISTINCT FROM 'Information Request'
        AND service_code IS DISTINCT FROM 'SR-IR01') AS type_only_info,
    count(*) FILTER (WHERE service_code IS DISTINCT FROM 'SR-IR01'
        AND service_name NOT IN ('Information Request', 'Directory Assistance')
        AND (service_type IS NULL
            OR service_type NOT IN ('Information Request', 'Directory Assistance - IR')))
        AS complementary_count
FROM public_cases_fc;

-- Rows older than the requested-date overlap that would be missed by a creation-only refresh
WITH max_time AS (SELECT max(updated_datetime) AS latest FROM public_cases_fc)
SELECT count(*) FILTER (WHERE requested_datetime < max_time.latest - INTERVAL '30 days')
    AS older_requests_updated
FROM public_cases_fc, max_time
WHERE updated_datetime >= max_time.latest - INTERVAL '7 days';

-- Exact source counts for benchmark and candidate history ranges
WITH windows(name, since) AS (
SELECT * FROM (VALUES
('october_sample', DATE '2026-10-01'),
('two_year_history', DATE '2024-11-04'),
('published_history', DATE '2014-12-08')
) AS starts(name, since)
)
SELECT w.name, w.since AS start_local, CASE WHEN w.name='october_sample' THEN '2026-11-01' ELSE '2026-11-04' END AS end_exclusive_local,
 count(*) AS rows,
 count(*) FILTER (WHERE c.service_code='SR-IR01' OR c.service_name IN ('Information Request','Directory Assistance') OR c.service_type IN ('Information Request','Directory Assistance - IR')) AS information_requests
FROM windows w
JOIN public_cases_fc c ON c.requested_datetime >= w.since::timestamp AT TIME ZONE 'America/New_York'
 AND c.requested_datetime < (CASE WHEN w.name='october_sample' THEN DATE '2026-11-01' ELSE DATE '2026-11-04' END)::timestamp AT TIME ZONE 'America/New_York'
GROUP BY w.name,w.since ORDER BY w.since DESC;

-- Requested-day samples with case ID, addresses, precise coordinates, and free text omitted
WITH cases AS (
SELECT service_name, service_type, service_code, agency_responsible, status,
       (requested_datetime AT TIME ZONE 'America/New_York')::date AS requested_day,
       (closed_datetime AT TIME ZONE 'America/New_York')::date AS closed_day,
       lat IS NOT NULL AND lon IS NOT NULL AS has_coordinate_pair,
       CASE WHEN service_code = 'SR-IR01' OR service_name IN ('Information Request', 'Directory Assistance')
                 OR service_type IN ('Information Request', 'Directory Assistance - IR')
            THEN 'information' ELSE 'service' END AS sample_group,
       service_request_id
FROM public_cases_fc WHERE requested_datetime >= TIMESTAMPTZ '2026-10-15T00:00:00-04:00'
  AND requested_datetime < TIMESTAMPTZ '2026-10-16T00:00:00-04:00'
), ranked AS (
SELECT *, row_number() OVER (PARTITION BY sample_group ORDER BY service_request_id) AS sample_number FROM cases
)
SELECT sample_group, sample_number, service_name, service_type, service_code, agency_responsible,
       status, requested_day, closed_day, has_coordinate_pair
FROM ranked WHERE sample_number <= 3 ORDER BY sample_group, sample_number;

-- Dates older than the published coverage statement
SELECT
    CASE WHEN requested_datetime < '2014-12-08' THEN 'before documented coverage'
        ELSE 'documented coverage' END AS scope,
    count(*) AS total,
    count(*) FILTER (WHERE service_code = 'SR-IR01') AS info
FROM public_cases_fc
GROUP BY 1
ORDER BY 1;

-- Candidate routes and observed source agency variants
SELECT service_name, service_type, service_code, agency_responsible, count(*) AS n
FROM public_cases_fc
WHERE requested_datetime >= '2024-11-04'
  AND (
      service_name IN (
          'Street Defect', 'Abandoned Vehicle', 'Graffiti Removal', 'Illegal Dumping',
          'Street Light Outage', 'Dangerous Sidewalk', 'Rubbish/Recyclable Material Collection'
      )
      OR (service_name = 'Maintenance Complaint' AND service_type = 'Vacant Lot')
  )
GROUP BY 1, 2, 3, 4
ORDER BY n DESC, service_name, service_type
LIMIT 95;

-- Stage 2 independent checks for the source snapshot through November 3, 2026.
-- Only aggregate records leave CARTO. The benchmark compares these with restored PostGIS.

-- Snapshot service case, closure, and rejection counts
WITH recent AS (
  SELECT * FROM public_cases_fc
  WHERE requested_datetime >= TIMESTAMPTZ '2024-11-01T00:00:00-04:00'
    AND requested_datetime < TIMESTAMPTZ '2026-11-04T00:00:00-05:00'
), typed AS (
  SELECT *,
    coalesce(service_code='SR-IR01' OR service_name IN ('Information Request','Directory Assistance')
      OR service_type IN ('Information Request','Directory Assistance - IR'),false) AS is_information,
    coalesce(lat NOT BETWEEN 39.8 AND 40.2 OR lon NOT BETWEEN -75.35 AND -74.9,false) AS bad_coordinate
  FROM recent
)
SELECT count(*) AS raw_rows, count(*) FILTER (WHERE is_information) AS information_requests,
       count(*) FILTER (WHERE NOT is_information AND bad_coordinate) AS coordinate_rejects,
       count(*) FILTER (WHERE NOT is_information AND NOT bad_coordinate) AS service_tickets,
       count(*) FILTER (WHERE NOT is_information AND NOT bad_coordinate AND status='Closed') AS closed_tickets,
       count(*) FILTER (WHERE NOT is_information AND NOT bad_coordinate AND status='Closed'
         AND closed_datetime < requested_datetime) AS negative_closures
FROM typed;

-- Pothole closure times in 19143 and citywide on the same 730-day window
WITH source AS (
    SELECT zipcode, status, requested_datetime, closed_datetime
    FROM public_cases_fc
    WHERE service_name='Street Defect' AND service_type='Pothole Repair'
      AND requested_datetime BETWEEN TIMESTAMPTZ '2026-11-03T07:46:45Z' - INTERVAL '17520 hours'
      AND TIMESTAMPTZ '2026-11-03T07:46:45Z'
), closed AS (
    SELECT * FROM source WHERE status='Closed' AND closed_datetime BETWEEN requested_datetime
      AND TIMESTAMPTZ '2026-11-03T09:01:19Z'
)
SELECT coalesce(zipcode,'citywide') AS scope, count(*) AS n,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM closed_datetime-requested_datetime)/86400)::numeric,2) AS median_days
FROM closed GROUP BY ROLLUP(zipcode)
HAVING GROUPING(zipcode)=1 OR zipcode='19143' ORDER BY scope;

-- Public intersection comparison for coverage-aware nearby defaults and alternatives
WITH windows(radius_m, days) AS (VALUES (200,90),(500,90),(500,180)),
point AS (SELECT ST_SetSRID(ST_MakePoint(-75.21898440902527,39.936370501200926),4326)::geography AS geom)
SELECT radius_m, days, count(t.service_request_id) FILTER (WHERE t.service_type='Pothole Repair') AS same,
count(t.service_request_id) FILTER (WHERE t.service_type IN ('Cave-In Repair','Depression','Ditch Repair')) AS related
FROM windows CROSS JOIN point LEFT JOIN public_cases_fc t ON
  t.service_name='Street Defect' AND t.requested_datetime BETWEEN
  TIMESTAMPTZ '2026-12-04T20:00:00-06:00' - days * INTERVAL '24 hours'
  AND TIMESTAMPTZ '2026-11-03T07:46:45Z'
  AND ST_DWithin(t.the_geom::geography,point.geom,radius_m)
GROUP BY radius_m,days ORDER BY radius_m,days;
