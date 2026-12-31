#!/usr/bin/env python3
"""
The ONLY sanctioned way to update tests/golden_master_audit/ or
tests/golden_master_zero_dep_audit/ (#330). Since #3384 each fixture is a
directory of per-section files written by tests/golden_store.py -- the
sanitized scan output (golden_diff.load_and_sanitize) is what gets stored, so
volatile run metadata (timestamps, scan duration, commit hash) never churns
the fixture and re-blessing unchanged output is byte-identical.

golden_diff.py failing means GitGalaxy's output actually changed. That's
either a bug (fix the engine, don't touch this file) or an intentional
improvement (regenerate the fixture -- but deliberately, not by reflexively
copying new output over the old baseline). This script exists so that
second case always goes through one clearly-named, auditable path instead
of `cp new_output.json golden_master.json`, and so the person running it
sees exactly what they're about to bless before it happens.

Usage:
    python tests/tools/update_golden_master.py [--yes]

Requires the language-crucible corpus checked out locally (same resolution
as tests/test_golden_crucible.py): set LANGUAGE_CRUCIBLE_PATH, or have it
as a sibling directory of this repo checkout.

Updates whichever fixture matches the CURRENT environment (full-precision
if tiktoken is installed, zero-dependency-mode
otherwise) -- run it once per mode if both fixtures need updating.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import golden_diff
import golden_movement
import golden_store
import golden_timeout_guard
from _crucible_pin import PINNED_TAG, pin_mismatch

from gitgalaxy.galaxyscope import HAS_PYYAML, HAS_TIKTOKEN

REPO_ROOT = Path(__file__).parent.parent.parent
CRUCIBLE_DATA_PATH = Path(os.environ.get("LANGUAGE_CRUCIBLE_PATH", REPO_ROOT.parent / "language-crucible")) / "data"
# Match the check path (test_golden_crucible.py): a generous, override-able cap on
# the full-corpus scan. It guards against a hung scan, not slowness -- the #3246
# bless hit the old 180s on a loaded machine. Override via GITGALAXY_GOLDEN_SCAN_TIMEOUT.
GOLDEN_SCAN_TIMEOUT = int(os.environ.get("GITGALAXY_GOLDEN_SCAN_TIMEOUT", "600"))


def zero_dependency_mode() -> bool:
    return not (HAS_TIKTOKEN and HAS_PYYAML)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip the interactive confirmation prompt (the diff summary is still printed either way).",
    )
    parser.add_argument(
        "--allow-timeouts",
        action="store_true",
        help="Bless even though a regex timeout excluded files in this run (#4247). Deliberate use only.",
    )
    args = parser.parse_args()

    if not CRUCIBLE_DATA_PATH.exists():
        print(f"❌ language-crucible corpus not found at {CRUCIBLE_DATA_PATH}.")
        print(f"   Clone squid-protocol/language-crucible (pinned to {PINNED_TAG}) as a sibling directory,")
        print("   or set LANGUAGE_CRUCIBLE_PATH, then re-run.")
        sys.exit(1)

    # Blessing against an off-pin corpus bakes its drift into the committed masters (#3386).
    mismatch = pin_mismatch(CRUCIBLE_DATA_PATH.parent)
    if mismatch:
        print(f"❌ {mismatch}")
        sys.exit(1)

    zero_dep = zero_dependency_mode()
    mode_name = "zero-dependency" if zero_dep else "full-precision"
    golden_master_path = REPO_ROOT / (golden_store.ZERO_DEPENDENCY if zero_dep else golden_store.FULL_PRECISION)

    print(f"=== Regenerating {golden_master_path.name} ({mode_name} mode) ===\n")

    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp) / "telemetry_out"
        output_dir.mkdir()

        print(f"Running galaxyscope against {CRUCIBLE_DATA_PATH}...")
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
                # #3005: this script disagreed with test_golden_crucible.py's own
                # comparison by ~8500 unrelated git-history-derived leaves (Architect/
                # Authorship Centralization/Raw Churn Frequency/Instability & Volatility
                # Exposure) for files nobody's PR ever touched. Root cause: this env var
                # was added to test_golden_crucible.py for #2976 (the golden masters pin
                # a corpus whose git history isn't part of the measured structure) but
                # never propagated here, so a bless run with a full local clone of the
                # corpus (unlike the historyless/shallow states the fixtures were
                # actually generated against) picked up real git-log data the check path
                # never sees and would then disagree with on every subsequent check.
                "GITGALAXY_DISABLE_GIT_HISTORY": "1",
            },
        )

        new_output_path = output_dir / "data_galaxy_audit.json"
        if not new_output_path.exists():
            print(f"❌ galaxyscope did not produce the expected artifact at {new_output_path}")
            sys.exit(1)

        old_data = golden_diff.load_and_sanitize(str(golden_master_path)) if golden_master_path.exists() else {}
        new_data = golden_diff.load_and_sanitize(str(new_output_path))

        # #4247: refuse to bless load-induced phantom diffs.
        timed_out = golden_timeout_guard.timeout_exclusions(new_data)
        if timed_out:
            message = golden_timeout_guard.refusal_message(timed_out, "bless")
            if not (args.allow_timeouts or golden_timeout_guard.forced()):
                print(f"❌ {message}")
                sys.exit(1)
            print(f"⚠️  FORCED past a timeout exclusion:\n{message}")

        if golden_master_path.exists() and golden_diff.generate_deterministic_hash(
            old_data
        ) == golden_diff.generate_deterministic_hash(new_data):
            golden_movement.write(golden_master_path.name, [])
            print(f"\n✅ No drift detected -- {golden_master_path.name} already matches current output. Nothing to do.")
            return

        diffs = golden_diff.deep_compare(old_data, new_data)
        golden_movement.write(golden_master_path.name, map(golden_movement.golden_key, diffs))
        print(f"\n--- {len(diffs)} difference(s) about to be baked into {golden_master_path.name} ---\n")
        for diff in diffs[:50]:
            print(diff)
        if len(diffs) > 50:
            print(f"... and {len(diffs) - 50} more.")

        if not args.yes:
            answer = input(
                f"\nBless this as the new {mode_name} golden master? This will overwrite "
                f"{golden_master_path.relative_to(REPO_ROOT)}. [y/N] "
            )
            if answer.strip().lower() != "y":
                print("Aborted -- golden master left unchanged.")
                sys.exit(1)

        golden_store.write(new_data, golden_master_path)

    print(f"\n✅ Updated {golden_master_path.relative_to(REPO_ROOT)}.")
    print("   Commit it as part of this PR, and explain in the PR description WHY the output")
    print('   changed (e.g. "improved X parser, now correctly detects Y") -- see CONTRIBUTING.md.')


if __name__ == "__main__":
    main()
