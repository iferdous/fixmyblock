"""Tests for CARTO case filtering, routing, and day-window integrity."""

import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from pipeline.carto import SOURCE_FIELDS, WINDOW_COUNT, CartoSource, SourceError, Window
from pipeline.ingest_311 import backfill_plan, planned_windows, prepare_tickets
from pipeline.refresh_311 import refresh_plan
from pipeline.seed_routing import read_routes

ROOT = Path(__file__).resolve().parents[2]
OCTOBER = date(2026, 10, 1)
NOVEMBER = date(2026, 11, 1)


def sample_row(request_id=100, **updates) -> dict:
    row = dict.fromkeys(SOURCE_FIELDS)
    row.update(
        service_request_id=request_id,
        service_name="Street Defect",
        service_code="SR-ST01",
        service_type="Pothole Repair",
        agency_responsible="Streets Department",
        status="Open",
        requested_datetime="2026-10-01T12:00:00Z",
        updated_datetime="2026-10-01T12:01:00Z",
        zipcode="19107",
        lat=39.952257,
        lon=-75.163341,
    )
    return row | updates


def snapshot(**updates) -> dict:
    return {
        "source_row_count": 10,
        "latest_created": "2026-11-03T07:46:45Z",
        "latest_updated": "2026-11-03T09:01:19Z",
    } | updates


def test_filters_information_and_retains_records_with_missing_location():
    rows = [
        sample_row(1),
        sample_row(2, lat=None, lon=None, zipcode="wrong"),
        sample_row(3, service_code="SR-IR01", service_name="Information Request"),
        sample_row(4, service_code=None, service_name="Directory Assistance"),
        sample_row(5, service_type="Information Request"),
    ]
    tickets, counts, rejects, info_updates = prepare_tickets(rows)
    assert not rejects
    assert [ticket.service_request_id for ticket in tickets] == ["1", "2"]
    assert tickets[1].zip_code is None and tickets[1].lat is None and tickets[1].lon is None
    assert counts["rows_skipped_info_requests"] == 3
    assert [request_id for request_id, _ in info_updates] == ["3", "4", "5"]
    assert counts["rows_without_zip"] == counts["rows_without_location"] == 1


def test_rejects_use_safe_reason_codes():
    rows = [
        sample_row("invalid"),
        sample_row(2, requested_datetime="invalid"),
        sample_row(3, lat=0),
        sample_row(4, lon="NaN"),
    ]
    tickets, counts, rejects, info_updates = prepare_tickets(rows)
    assert not tickets
    assert not info_updates
    assert counts["rows_failed"] == 4
    assert rejects == [
        ("", "invalid_service_request_id"),
        ("2", "invalid_requested_datetime"),
        ("3", "invalid_lat"),
        ("4", "invalid_lon"),
    ]


def test_duplicate_source_id_refuses_an_incomplete_window():
    with pytest.raises(SourceError, match="more than one row"):
        prepare_tickets([sample_row(), sample_row()])


def test_windows_use_philadelphia_midnight_on_dst_boundary():
    where = Window("created", date(2026, 11, 1)).where(OCTOBER, NOVEMBER)
    assert "2026-11-01T00:00:00-04:00" in where
    assert "2026-11-02T00:00:00-05:00" in where


def test_refresh_catches_up_gaps_and_uses_an_update_watermark():
    previous = backfill_plan(snapshot(), OCTOBER, NOVEMBER, 14)
    latest = snapshot(
        latest_created="2027-02-01T15:00:00Z",
        latest_updated="2027-02-02T15:00:00Z",
    )
    plan = refresh_plan(previous, latest)
    windows = list(planned_windows(plan))
    assert windows[0] == Window("created", NOVEMBER)
    assert Window("updated", date(2026, 10, 5)) in windows
    assert windows[-1] == Window("updated", date(2027, 2, 2))
    where = windows[-1].where(OCTOBER, date(2027, 2, 2))
    assert "updated_datetime >=" in where
    assert "requested_datetime >= TIMESTAMPTZ '2026-10-01" in where


@pytest.mark.parametrize("field", ["latest_created", "latest_updated"])
def test_refresh_refuses_an_earlier_watermark_even_on_the_same_day(field):
    previous = backfill_plan(snapshot(), OCTOBER, NOVEMBER, 14)
    regressed = snapshot(**{field: "2026-11-03T07:45:00Z"})
    with pytest.raises(ValueError, match="freshness moved backwards"):
        refresh_plan(previous, regressed)


def test_refresh_orders_repeated_dst_hour_by_instant():
    older = snapshot(latest_created="2026-11-01T05:55:00Z", latest_updated="2026-11-01T05:55:00Z")
    newer = snapshot(latest_created="2026-11-01T06:05:00Z", latest_updated="2026-11-01T06:05:00Z")
    previous = backfill_plan(older, OCTOBER, NOVEMBER, 0)
    assert refresh_plan(previous, newer)["source"] == newer


def test_source_retries_rate_limit_and_falls_back_on_truncated_csv(monkeypatch):
    monkeypatch.setattr("pipeline.carto.time.sleep", lambda _: None)
    row = sample_row() | {WINDOW_COUNT: 1}
    seen = []

    def response(request):
        seen.append(request.url.params["format"])
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        if len(seen) == 2:
            header = ",".join((*SOURCE_FIELDS, WINDOW_COUNT))
            truncated = ",".join(["100"] * len(SOURCE_FIELDS) + ["2"])
            return httpx.Response(200, text=f"{header}\n{truncated}\n")
        return httpx.Response(200, json={"rows": [row], "total_rows": 1})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        source = CartoSource(client)
        assert source.fetch_window(Window("created", OCTOBER), OCTOBER, NOVEMBER) == [row]
    assert source.activity == {"http_retries": 1, "rate_limits": 1, "csv_fallbacks": 1}
    assert seen == ["csv", "csv", "json"]


@pytest.mark.parametrize("rows", [[], [sample_row() | {WINDOW_COUNT: 1}]])
def test_source_confirms_header_only_csv_with_json(monkeypatch, rows):
    monkeypatch.setattr("pipeline.carto.time.sleep", lambda _: None)
    formats = []

    def response(request):
        formats.append(request.url.params["format"])
        if formats[-1] == "csv":
            return httpx.Response(200, text=",".join((*SOURCE_FIELDS, WINDOW_COUNT)) + "\n")
        return httpx.Response(200, json={"rows": rows, "total_rows": len(rows)})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        source = CartoSource(client)
        assert source.fetch_window(Window("created", OCTOBER), OCTOBER, NOVEMBER) == rows
        assert source.activity["csv_fallbacks"] == 1
    assert formats == ["csv", "json"]


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [snapshot(), snapshot()],
        [snapshot(source_row_count=0)],
        [snapshot(latest_updated=None)],
        [snapshot(latest_created="2026-11-03T07:46:45")],
    ],
)
def test_source_rejects_unusable_snapshot_metadata(rows):
    def response(_request):
        return httpx.Response(200, json={"rows": rows, "total_rows": len(rows)})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        with pytest.raises(SourceError, match="unusable source counts or timestamps"):
            CartoSource(client).snapshot()


def test_routing_covers_every_audited_top_name_and_keeps_subtypes_distinct():
    routes = read_routes(ROOT / "pipeline" / "routing.csv")
    audit_path = ROOT / "docs" / "measurements" / "carto-source-audit.json"
    names = {row["service_name"] for row in json.loads(audit_path.read_text())["top_service_names"]}
    assert names <= {row[0] for row in routes}
    active = {(row[0], row[1]): row[2] for row in routes if row[6]}
    assert len(set(active.values())) == 8
    assert active[("Street Defect", "Pothole Repair")] == "pothole"
    assert ("Street Defect", "Cave-In Repair") not in active
    assert active[("Illegal Dumping", "Short Dumping")] == "illegal_dumping"
