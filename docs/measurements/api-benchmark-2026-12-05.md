# Stage 7 API verification

The real zero-shot API and restored Philly311 snapshot passed the hosted
end-to-end test. The reviewed demo photo returned Pothole Repair, mapped to
the city's Street Defect service. The response included the Stage 6 locked
Top-1 result of 90.0% with `eval_n=30` and required resident confirmation.
[Hosted run](https://github.com/iferdous/FixMyBlock-311/actions/runs/47577985856) ·
[API and curl examples](../api.md)

## Latency

| Endpoint | Hosted CPU | Requests | p50 | p95 |
| --- | --- | ---: | ---: | ---: |
| Classify | Linux x86-64 | 20 | 64.2 ms | 65.2 ms |
| Classify | Apple M1 virtual runner | 20 | 117.2 ms | 204.2 ms |
| Nearby | Linux x86-64 and PostGIS | 20 | 29.2 ms | 30.3 ms |
| History, cached | Linux x86-64 and PostGIS | 20 | 6.8 ms | 7.3 ms |

The targets were under 2 s p50 and 5 s p95 for classification, and under
500 ms p95 for each history endpoint. All four measurements cleared their
targets. One model load took **3.65 s on Linux** and **11.00 s on Apple Silicon**.
The requests were sequential loopback HTTP calls using one reviewed photo and
one completed database snapshot. The Apple measurement used a virtual M1.
[Linux receipt](api-benchmark-linux-2026-12-05.json) ·
[Apple Silicon receipt](api-benchmark-apple-silicon-2026-12-05.json)

## Data and privacy checks

- For potholes in ZIP 19143, the API returned **24.14 days (n=328)** and a
  citywide median of **12.04 days (n=8,988)**. The live test also verified the
  sparse ZIP fallback and pagination across 359 eligible ZIP cohorts.
- The nearby sample returned two reports within 200 m, one exact and one
  related. The API marked the 90-day window as partially covered and exposed
  the November 3, 2026 feed cutoff. A request without a location returned
  HTTP 200 with `available: false` and `reason: "no_location"`.
- The request tests confirmed a 429 with `Retry-After` on the 31st upload.
  They also confirmed that a GPS-tagged JPEG above the default disk spool
  threshold stays in memory. Orientation survives as pixels, and GPS EXIF
  and PNG text are absent from the image passed to the classifier.
- Swagger rendered the five operations and their schemas in Chrome on
  loopback. The private benchmark input and generated receipts are on the SSK.
