"""
Golden Crucible regression test (#329).

Pytest-native replacement for what used to be a bare CI shell invocation of
golden_diff.py. Runs the real `gitgalaxy scan` CLI entry point against the
language-crucible corpus and diffs the result against the committed golden
master fixture that matches whatever engines happen to be installed in the
current environment (full-precision vs Zero-Dependency Mode).

Opt-in via the `golden_crucible` marker (excluded from the default
`pytest tests/` run, see pyproject.toml's addopts) because it needs the
language-crucible corpus checked out locally and takes real wall-clock time
-- CI invokes it explicitly with `pytest -m golden_crucible`.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.galaxyscope import HAS_PYYAML, HAS_TIKTOKEN

sys.path.insert(0, str(Path(__file__).parent))
import golden_diff
import golden_movement
import golden_store
import golden_timeout_guard
from _crucible_pin import PINNED_TAG, pin_mismatch

pytestmark = pytest.mark.golden_crucible

REPO_ROOT = Path(__file__).parent.parent
CRUCIBLE_DATA_PATH = Path(os.environ.get("LANGUAGE_CRUCIBLE_PATH", REPO_ROOT.parent / "language-crucible")) / "data"
# The full-corpus scan grows with the corpus and can exceed a tight cap on a
# loaded machine or a slow runner (the #3246 bless hit the old 180s). This is a
# hung-scan guard, not a perf gate (a hang is unbounded, so a generous cap still
# catches it); override with GITGALAXY_GOLDEN_SCAN_TIMEOUT when a host needs more.
GOLDEN_SCAN_TIMEOUT = int(os.environ.get("GITGALAXY_GOLDEN_SCAN_TIMEOUT", "600"))


def _zero_dependency_mode() -> bool:
    # Same condition galaxyscope.py itself uses to decide which mode it ran in.
    return not (HAS_TIKTOKEN and HAS_PYYAML)


_requires_crucible = pytest.mark.skipif(
    not CRUCIBLE_DATA_PATH.exists(),
    reason=(
        f"language-crucible corpus not found at {CRUCIBLE_DATA_PATH} -- clone "
        f"squid-protocol/language-crucible (pinned to {PINNED_TAG}) as a sibling directory, "
        "or set LANGUAGE_CRUCIBLE_PATH, to run this test."
    ),
)


@pytest.fixture(scope="module")
def crucible_audit(tmp_path_factory):
    """One galaxyscope run over the crucible, shared by every test here: the
    golden-master diff and the archetype drift report read the same audit."""
    # Fail fast, before a multi-minute scan, on the corpus drift that otherwise shows up
    # as thousands of phantom diffs (#3386).
    mismatch = pin_mismatch(CRUCIBLE_DATA_PATH.parent)
    if mismatch:
        pytest.fail(mismatch, pytrace=False)

    output_dir = tmp_path_factory.mktemp("telemetry_out")
    subprocess.run(
        [
            "gitgalaxy",
            "scan",
            str(CRUCIBLE_DATA_PATH),
            "--output",
            str(output_dir) + os.sep,
            "--file-speed",
            "--splicing-speed",
            "--emit-gpu",
        ],
        check=True,
        timeout=GOLDEN_SCAN_TIMEOUT,
        env={
            **os.environ,
            "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER",
            # #2976: the golden masters pin a corpus whose git history is not part
            # of the measured structure. Before the chronometer's subdir fix they
            # got temporal neutrality by accident (the scan root data/ has no .git);
            # this makes the same neutrality explicit and deterministic.
            "GITGALAXY_DISABLE_GIT_HISTORY": "1",
        },
    )

    actual_path = output_dir / "data_galaxy_audit.json"
    assert actual_path.exists(), f"galaxyscope did not produce the expected artifact at {actual_path}"
    return actual_path


@_requires_crucible
def test_golden_crucible_matches_baseline(crucible_audit):
    zero_dep = _zero_dependency_mode()
    golden_master_path = REPO_ROOT / (golden_store.ZERO_DEPENDENCY if zero_dep else golden_store.FULL_PRECISION)

    golden_data = golden_diff.load_and_sanitize(str(golden_master_path))
    actual_data = golden_diff.load_and_sanitize(str(crucible_audit))

    # #4247: a timeout exclusion fakes thousands of diffs; name the files, not the diffs.
    timed_out = golden_timeout_guard.timeout_exclusions(actual_data)
    if timed_out:
        pytest.fail(golden_timeout_guard.refusal_message(timed_out, "check"), pytrace=False)

    record = golden_master_path.name
    if golden_diff.generate_deterministic_hash(golden_data) == golden_diff.generate_deterministic_hash(actual_data):
        golden_movement.write(record, [])
        return

    diffs = golden_diff.deep_compare(golden_data, actual_data)
    golden_movement.write(record, map(golden_movement.golden_key, diffs))
    if not diffs:
        # Hash mismatched but every leaf compared equal under tolerance --
        # e.g. sub-epsilon float noise the hash-time rounding didn't fully absorb.
        return

    message = (
        f"Structural drift detected against {golden_master_path.name} "
        f"({len(diffs)} difference{'s' if len(diffs) != 1 else ''}):\n"
    )
    message += "\n".join(diffs[:50])
    if len(diffs) > 50:
        message += f"\n... and {len(diffs) - 50} more."
    message += "\n\nIf this change is intentional (e.g. you improved a parser), regenerate the golden master."
    pytest.fail(message, pytrace=False)


@_requires_crucible
def test_archetype_drift_report(crucible_audit):
    """Report-only (#4100): how far this change moves the archetype labels from
    the brains' trained state, against what main last recorded. Writes the
    report to the CI job summary; never fails on drift -- the push-to-main
    archetype-validation workflow records it and opens a retrain issue. It does
    fail when the harness itself cannot measure (missing baseline, wrong corpus),
    so a broken harness cannot pass silently."""
    sys.path.insert(0, str(Path(__file__).parent / "tools"))
    import archetype_drift

    args = ["measure", "--audit", str(crucible_audit)]
    # Archetype labels are identical in both modes; one leg's summary is enough.
    if os.environ.get("GITHUB_STEP_SUMMARY") and not _zero_dependency_mode():
        args += ["--summary-md", os.environ["GITHUB_STEP_SUMMARY"]]
    assert archetype_drift.main(args) == 0
