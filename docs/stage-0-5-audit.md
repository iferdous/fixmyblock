# Stages 0–5 audit

Reviewed December 5, 2026. Stages 0–4 have evidence for their current
implementation. Stage 5 intake, review and split preparation are ready.
The optional field gate still requires a real cohort.

## Stage 0 · Environment and repository

The mounted SSK checkout is the project workspace (`scripts/ssk-env.sh`, with
`$FIXMYBLOCK_ROOT/cache/toolchain/uv/bin/uv` when bootstrapping Python 3.11). Python
3.11.18, Torch 2.15.0 and OpenCLIP 4.2.2 imported on arm64. Node 24.14.0 passed the
frontend test and production build. The repo excludes secrets, raw photos, data,
weights, and individual run artifacts. Private inputs and outputs have separate paths
on the SSK. Hosted runners supply PostGIS and Linux evaluation compute.
[Setup and environment](../README.md#try-it-yourself)

## Stage 1 · Philadelphia 311 ingest

The CARTO aggregate returned **5,989,519** source rows on December 5. Its newest
creation and update were still **November 3, 2026**. The refresh now guards
the full timestamps, including a regression on the same calendar date, and
orders them correctly across Philadelphia's repeated daylight-saving hour.

The hosted October rerun inserted **11,870** tickets, wrote **zero changes**
on replay, and inserted **679** on refresh for **12,549** stored tickets. All
three runs recorded zero rejects. The audit receipts are on the SSK. The
restore-tested two-year archive remains the initial history snapshot.
[City dataset](https://opendataphilly.org/datasets/311-service-and-information-requests/) ·
[Hosted benchmark](https://github.com/iferdous/FixMyBlock-311/actions/runs/47568607451) ·
[Ingest runbook](311-ingest.md)

## Stage 2 · Closure time and nearby reports

The encrypted history archive passed its checksum check. Its published
receipt records **426,261** service tickets and **359** usable category/ZIP
cohorts. The rerun passed **11 PostGIS integration tests** covering ingest,
partial refresh handling, median fallbacks and spatial queries. The published
latencies are from the recorded restore benchmark revision. Leave the
November 3 coverage limit visible to users. [History methodology and results](311-history.md)

## Stage 3 · Labels, privacy, and split design

The six labels match verified Philly311 routes. The other two routes use
resident-supplied context. Seed 42 gives reproducible, scene-disjoint
partitions. New locks cover the four partitions, the scene sidecar, and the
counts receipt. Existing lock versions are still readable. Private field
intake adds verification of each eligible file's bytes and recorded consent.
[Photo data plan](photo-data-plan.md) · [Privacy checks](privacy.md)

## Stage 4 · Frozen public baseline

The SSK checkpoint, manifest, and encrypted transfer matched their published
hashes. Both prompt methods scored **58/60 Top-1** and **60/60 Top-3** on 60
Wikimedia Commons photos. All six unsupported controls still received a
supported label. The exclusion audit accounts for 28 exclusions, including
**nine** for ambiguous label evidence. Measurements use a hosted Linux CPU.
Field performance, especially for ambiguous inputs and operational lamp
outages, remains open. [Zero-shot report](measurements/eval-zero-shot-2026-12-04.md) ·
[Exclusion audit](measurements/eval-zero-shot-exclusions.json)

## Stage 5 · Optional field cohort

The private SSK workspace has a collection plan and blank templates.
A synthetic cohort of 200 cleared photos exercised the intake, blind review,
and a **140/30/30** split. Tests also cover missing or withdrawn approval,
duplicate bytes, stale review hashes, weak agreement, and changed split files.

The real gate still needs 200 eligible photos, at least 20 per label,
contributor permission, at least 27 agreements from 30 independent scene
reviews, and a ten-photo privacy spot check. The field receipt is generated
when those inputs exist. The Stage 5 field gate remains optional for the
zero-shot path. [Collection runbook](field-collection.md)

## Stage 6 handoff

Keep the Stage 4 cohort, its other crops, and related scenes as evaluation data.
Use a separate, scene-disjoint cohort for fitting or tuning any challenger.
Compare the challenger and the frozen CLIP baseline on the same locked test
photos. The zero-shot path can proceed with the existing baseline while field
collection is deferred.
