"""The viewer reads the engine's current scan format: metrics by name, functions on their own file, and the
architecture names the shipped model really uses."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.standards.analysis_lens import GENERAL_FILE_INFERENCE_MODEL, RECORDING_SCHEMAS

SITE = Path(__file__).resolve().parents[2] / "site"
COLORS = (SITE / "config" / "colors.js").read_text(encoding="utf-8")
SCAN_FORMAT = SITE / "js" / "core" / "scan-format.js"
node = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")


def test_architecture_groups_match_the_shipped_model() -> None:
    block = COLORS[COLORS.index("groups: [") : COLORS.index("staticColor")]
    groups = re.findall(r'\["([^"]+)", "(#[0-9A-F]{6})"\]', block)
    assert [name for name, _ in groups] == GENERAL_FILE_INFERENCE_MODEL["cluster_names"]
    assert len({color for _, color in groups}) == len(groups), "two groups share a color"


def test_every_engine_metric_has_a_color_mode_and_a_scale() -> None:
    modes = SCAN_FORMAT.read_text(encoding="utf-8").split("METRIC_MODES = {")[1].split("}")[0]
    for metric in RECORDING_SCHEMAS["RISK_SCHEMA"]:
        assert re.search(rf"\b{metric}: \d+", modes), metric
        assert re.search(rf'\b{metric}: {{ title: "[^"]*Exposure"', COLORS), metric


def test_no_metric_is_called_a_risk() -> None:
    assert not re.search(r'title: "[^"]*risk', COLORS, re.IGNORECASE)
    for page in (SITE / "index.html", SITE / "js" / "core" / "metavisualizer.html"):
        assert not re.search(r">[^<>{}=]*\brisk\b[^<>{}=]*<", page.read_text(encoding="utf-8"), re.IGNORECASE), page


def _normalize(scan: dict) -> dict:
    script = (
        f"import {{ normalizeScan, functionRange }} from {json.dumps(SCAN_FORMAT.as_uri())};"
        f"const raw = normalizeScan(normalizeScan({json.dumps(scan)}));"
        "raw.ranges = raw.galaxy.names.map((_, i) => functionRange(raw.galaxy, i));"
        "console.log(JSON.stringify(raw));"
    )
    done = subprocess.run(  # noqa: S603
        [shutil.which("node"), "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout)


def _scan(rows: list[list[int]], offsets: list[int]) -> dict:
    names = ["spec_match", "stability", "churn", "documentation", "secrets_risk"]
    return {
        "meta": {"schemas": {"risk_vector_x1000": names}},
        "galaxy": {
            "names": [f"f{i}" for i in range(len(rows))],
            "risks_flat": [value for row in rows for value in row],
            "satellite_offsets": offsets,
            "satellite_data_flat": [0] * 10 * offsets[-1],
        },
    }


@node
def test_scan_is_normalized_once_and_by_name() -> None:
    raw = _normalize(_scan([[0, 1000, 0, 0, 0], [0, 250, 10, 700, 900], [-10, -10, -10, -10, -10]], [0, 0, 3, 3]))
    assert raw["meta"]["schemas"]["risk_vector_x1000"] == ["stability", "churn", "documentation", "secrets_risk"]
    assert raw["galaxy"]["risks_flat"] == [
        *(0, 0, -10, 0),  # oldest file: no instability; no functions: documentation is not measured
        *(750, 10, 700, 900),
        *(-10, -10, -10, -10),
    ]
    assert raw["ranges"] == [[0, 0], [0, 3], [3, 3]]


@node
def test_history_metrics_are_left_out_without_git_history() -> None:
    rows = [[0, 500, 0, 0, 0]] * 20 + [[0, 0, 0, 0, 0]]  # a stray file or two can carry a date
    raw = _normalize(_scan(rows, list(range(22))))
    assert raw["meta"]["schemas"]["risk_vector_x1000"] == ["documentation", "secrets_risk"]
