"""A/B parity test for cobolrt fast paths (#4717, #8423).

Verifies that the fast-path numeric codecs and charset tables produce byte-identical
results to the BigInteger/String reference implementation across 5,000 fuzzed fields,
without asserting on wall-clock timing.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cobolrt_bench


def test_cobolrt_codec_fast_path_parity():
    res = cobolrt_bench.run(mode="parity", fuzz=5000)
    if res.returncode != 0:
        raise AssertionError(res.stderr or res.stdout)
    if "PARITY OK: 5000 fuzzed cases + charset tables" not in res.stdout:
        raise AssertionError(res.stdout)


def test_cobolrt_compare_and_batch_bench_modes():
    comp = cobolrt_bench.run(mode="compare", iters=1000, fuzz=0)
    if comp.returncode != 0:
        raise AssertionError(comp.stderr or comp.stdout)
    if "COMPARE packed_add_store" not in comp.stdout or "COMPARE compare_figurative_spaces" not in comp.stdout:
        raise AssertionError(comp.stdout)

    batch = cobolrt_bench.run(mode="batch", iters=1000, fuzz=0)
    if batch.returncode != 0:
        raise AssertionError(batch.stderr or batch.stdout)
    if "BATCH   posttran_loop" not in batch.stdout or "BATCH   intcalc_loop" not in batch.stdout:
        raise AssertionError(batch.stdout)

    prof = cobolrt_bench.run(mode="profile", iters=1000, fuzz=0)
    if prof.returncode != 0:
        raise AssertionError(prof.stderr or prof.stdout)
    if "BENCH compare_field_string" not in prof.stdout or "BENCH edit_currency_format" not in prof.stdout:
        raise AssertionError(prof.stdout)
