# Closure history and nearby public reports

## Closure-time cohorts

Each closure cohort is selected by the resident-facing category mapped through
`routing.category_id` to its verified CARTO service-name and subtype pairs. The default
window is 730 elapsed days ending at the source coverage date of the completed import.
The receipt distinguishes source coverage, source update time, and ingest completion time.

The metric is the median number of elapsed days between the request and its recorded
closure. PostgreSQL's continuous median averages the two middle durations for an even
sample. It is less sensitive to exceptionally slow closures than the arithmetic mean.
An open case stays in the cohort's total and open count. Only cases marked Closed with a
valid, observed closure contribute to `n`. Same-time closures count as zero days. A
negative duration is excluded and counted separately.

Closed-case history can favor requests that close quickly, especially near the end of
the window. A recorded closure can reflect administrative handling. Show it as historical
time to close. [How Philly311 handles cases](https://www.phila.gov/departments/philly311/our-process/) · [PostgreSQL ordered-set aggregates](https://www.postgresql.org/docs/current/functions-aggregate.html)

Show a ZIP figure at `n >= 10`. A sparser ZIP returns its sample size and a citywide
fallback for the same category and window. Suppress the citywide median too if its
sample is sparse. The grouped table computes category, ZIP, and citywide cohorts in one
query. Its overall cohort covers the supported categories.

The on-demand ZIP and citywide summaries cache for up to one hour inside a
`History` instance. Build a new instance after a completed database refresh so its
cache and coverage metadata share a snapshot. Uncached reads raise `HistoryUnavailable`
during an active or interrupted ingest, or if the database has a newer completed run
than the instance holds. Cache hits can still return their original snapshot with its
original coverage dates. The SQL logs duration without logging the requested ZIP or the
resident's coordinates. A p75 can be added later if people need a slower-end benchmark
alongside the median.

## Nearby public reports

The default search uses a 200 m radius and the last 90 days from the request timestamp.
It checks only the portion covered by the imported public feed and exposes that cutoff.
A missing location or a date window outside the stored snapshot gets its own unavailable
result. A successful covered search can return zero matches. A stale source leaves the
remaining part of the date window unknown.

PostGIS uses exact geography distance to select and sort reports. Exact category matches
come first, then the configured related subtypes. A pothole search can include cave-ins,
road depressions, and ditch repairs as related reports. The combined list returns up to
20 entries and preserves the full bucket counts. There is no match-level conclusion
about whether two residents saw the same issue. [PostGIS geography distance](https://postgis.net/docs/ST_DWithin.html)

Coordinates supplied by a resident are used only in the bound query parameters. The
result carries approximate points for public reports, with distance rounded to 10 m.
The measurement receipts contain aggregate statistics and counts. See the
[photo and location controls](privacy.md).

## Run the measurements and restore the archive

GitHub's manual History snapshot workflow uses a disposable Ubuntu runner and PostGIS.
It creates a two-year case history, runs the refresh, restores a full dump into a separate
database, and compares case, route, and journal counts. It encrypts the archive before
transfer. The SSK holds the durable copy and the separate age identity. Save the encrypted
archive and checksum to the SSK and confirm the checksum before removing the GitHub
transfer artifact. Use a separate authorized machine for the following restore and queries.

```sh
shasum -a 256 -c history.tar.age.sha256
age --decrypt --identity "$SSK_IDENTITY" history.tar.age | tar -xf - -C "$PRIVATE_WORK_DIR"
pg_restore --exit-on-error --no-owner --no-privileges \
  --dbname "$DATABASE_URL" "$PRIVATE_WORK_DIR/history.dump"
python -m scripts.build_median_table --output-dir "$MEASUREMENTS" \
  --reference-at '2026-12-04T20:00:00-06:00' --revision "$(git rev-parse HEAD)"
```

Restore into an empty Postgres database with PostGIS available. Store private working
files on the SSK and use a database with the expected server version. The build command
writes measured ZIP cohorts, three demo cases, one worked location and ZIP, and timed
uncached, cached, and nearby queries. Timings are nearest-rank p95 from 20 sequential
calls with the runner and source timestamp recorded. Run the same command on the
actual host before using local measurements as a deployment latency claim.

## December 4 verification

The restore contained 426,261 cases, 39 route rules, 807 committed day windows, and two
completed ingest runs. The source covers November 1, 2024 through November 3, 2026. The
default closure cohort uses the final 730 days. The encrypted archive checksum passed on
the SSK and the temporary GitHub transfer copy was removed. [Snapshot and restore run](https://github.com/iferdous/FixMyBlock-311/actions/runs/47465788562)

- The grouped query took **613.22 ms** and returned **359 eligible** and **18 sparse**
  category/ZIP groups. The overall median across the supported cohort was **5.65 days
  (n=148,841)**. The full restored database had **zero negative closure durations** among
  **357,627 closed records**. [Median table](measurements/median-table.json)
- **Pothole Repair in 19143** had a **24.14-day median (n=328)** versus **12.04 days
  citywide (n=8,988)**. The saved examples also include a vacant-lot median of **52.02
  days (n=10)** in 19149 and a sparse 19127 cohort **(n=8)** that falls back to **37.70
  days citywide (n=10,531)**. [Demo cases](measurements/demo-cases.json)
- For pothole-related requests near **Woodland Avenue and South 54th Street**, 200 m / 90
  days returned zero matches in the covered period. At 500 m / 90 days, four related
  reports appeared. At 500 m / 180 days, the count rose to 12, including one exact
  category match. Keep **200 m / 90 days** as the initial default and show the latest
  source date. [City intersection lookup](https://api.phila.gov/ais/v1/search/WOODLAND%20AVE%20%26%20S%2054TH%20ST)
- On the restored Ubuntu PostGIS database, p95 was **1.20 ms uncached**, **0.009 ms
  cached**, and **2.82 ms nearby**, from 20 calls each over an existing database connection.
  The actual nearby query plan used the geography GiST index. The worked medians and
  nearby counts matched independent CARTO queries. [Performance and cross-check receipt](measurements/history-benchmark.json)
