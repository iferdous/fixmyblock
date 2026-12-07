"""Consistency checks tying README measurements, docs/scoreboard.md, and JSON receipts together."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCOREBOARD = ROOT / "docs/scoreboard.md"
README = ROOT / "README.md"
MEASUREMENTS = ROOT / "docs/measurements"


def _section(text: str, heading: str) -> str:
    pattern = rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)"
    match = re.search(pattern, text, flags=re.MULTILINE | re.DOTALL)
    assert match is not None, f"Missing section: {heading}"
    return match.group(1)


def test_scoreboard_receipts_exist_and_match_json_values():
    board = SCOREBOARD.read_text(encoding="utf-8")

    # Every receipt referenced under measurements/ must exist on disk.
    referenced = set(re.findall(r"measurements/([A-Za-z0-9_.-]+\.(?:json|md))", board))
    assert len(referenced) >= 10
    for name in referenced:
        assert (MEASUREMENTS / name).is_file(), f"Missing scoreboard receipt: {name}"

    zs = json.loads((MEASUREMENTS / "eval-zero-shot-2026-12-04.json").read_text())
    tr = json.loads((MEASUREMENTS / "train-report-2026-12-05.json").read_text())
    tx = json.loads((MEASUREMENTS / "eval-text-2026-12-05.json").read_text())
    mt = json.loads((MEASUREMENTS / "median-table.json").read_text())
    hb = json.loads((MEASUREMENTS / "history-benchmark.json").read_text())
    cs = json.loads((MEASUREMENTS / "carto-source-audit.json").read_text())
    zc = json.loads((MEASUREMENTS / "zip-coverage-2026-12-05.json").read_text())
    ap_linux = json.loads((MEASUREMENTS / "api-benchmark-linux-2026-12-05.json").read_text())
    ap_apple = json.loads(
        (MEASUREMENTS / "api-benchmark-apple-silicon-2026-12-05.json").read_text()
    )
    fe = json.loads((MEASUREMENTS / "frontend-stage8-2026-12-05.json").read_text())

    # Model scores
    ens = zs["results"]["ensemble"]
    assert f"{ens['top1']['accuracy']:.1%} ({ens['top1']['correct']}/{ens['n']})" in board
    t_zs = tr["test_zero_shot"]
    assert f"{t_zs['top1']['accuracy']:.1%} ({t_zs['top1']['correct']}/{t_zs['n']})" in board
    assert f"{t_zs['per_category']['sidewalk']['precision']:.1%}" in board
    assert (
        f"{tx['clip_text']['top1_accuracy']:.1%} ({tx['clip_text']['top1_correct']}/{tx['n']})"
        in board
    )

    # History, CARTO audit, and 10-ZIP coverage
    assert f"{cs['source_counts']['total']:,}" in board
    assert f"{cs['filter_counts']['info_total']:,}" in board
    assert f"{hb['quality']['stored_tickets']:,}" in board
    assert str(mt["eligible_zip_groups"]) in board
    assert str(mt["sparse_zip_groups"]) in board
    assert f"{hb['worked_median']['zip']['median_days']} days" in board
    assert f"n={hb['worked_median']['zip']['n']}" in board
    assert f"{zc['usable_pairs']} of {zc['total_pairs']}" in board
    assert f"{zc['coverage_ratio']:.1%}" in board

    # Latency receipts
    assert f"{ap_linux['classify']['p50_ms']:.1f} ms" in board
    assert f"{ap_linux['classify']['p95_ms']:.1f} ms" in board
    assert f"{ap_apple['classify']['p50_ms']:.1f} ms" in board
    assert f"{ap_apple['classify']['p95_ms']:.1f} ms" in board
    assert f"{fe['playwright_smoke_saved_demo']['first_card_ms']:,.2f} ms" in board
    assert f"{fe['playwright_smoke_live_classify']['first_card_ms']:,.2f} ms" in board


def test_every_readme_measurement_number_appears_in_scoreboard():
    board = SCOREBOARD.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    measured = _section(readme, "What has been measured")

    # Inspect every table row in README's "What has been measured" section.
    table_rows = [
        line
        for line in measured.splitlines()
        if line.startswith("|")
        and not line.startswith("| Evidence")
        and not line.startswith("| ---")
    ]
    assert len(table_rows) >= 8
    for row in table_rows:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        result_cell = cells[1]
        for token in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?%?", result_cell):
            assert token in board, f"README measurement token {token!r} missing from scoreboard"


def test_every_median_row_in_scoreboard_includes_sample_size_n():
    board = SCOREBOARD.read_text(encoding="utf-8")
    wait_section = _section(
        board, "5. Wait-time medians and 10-ZIP coverage (730-day window, through Nov 3, 2026)"
    )
    table_rows = [
        line
        for line in wait_section.splitlines()
        if line.startswith("|") and not line.startswith("| Cohort") and not line.startswith("| ---")
    ]
    assert len(table_rows) >= 10
    for row in table_rows:
        if re.search(r"\d+\.\d+ days", row):
            assert re.search(r"n=[0-9,]+", row), f"Median row missing sample size n: {row}"
