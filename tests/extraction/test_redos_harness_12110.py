"""The ReDoS harnesses must fail when they did not time the thing under test (#12110).

A text-rewrite adapter without `finditer` killed the chamber child, and the dead child counted as a pass; on a slow
runner the child's imports were also timed as part of the regex. Both harnesses are checked.
"""

import os
import re
import sys
import time
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
for _dir in (str(_HERE), str(_HERE / "languages")):
    if _dir not in sys.path:
        sys.path.insert(0, _dir)

import _extraction_harness  # noqa: E402 # type: ignore
import _strict_harness  # noqa: E402 # type: ignore

_CAP_S = 3.0  # the patched hang cap: the real one is 10 s or more
_SLOW_LOAD_S = 4.0  # longer than the patched cap


def _raises(_text):
    raise ValueError("boom in the rewrite")


def _exits(_text):
    os._exit(3)  # the child dies without a word, as a MemoryError or a segfault would leave it


def _records(text):
    raise LookupError(f"called with {text}")


class _SearchOnly:
    def search(self, _text):
        return None


class _SlowToLoad:
    """Stands for an adapter whose module takes long to import in the child."""

    def __getstate__(self):
        return {"slow": True}

    def __setstate__(self, state):
        time.sleep(_SLOW_LOAD_S)
        self.__dict__.update(state)

    def finditer(self, _text):
        return iter(())


@pytest.fixture(params=[_extraction_harness, _strict_harness], ids=["extraction", "strict"])
def harness(request, monkeypatch):
    monkeypatch.setattr(request.param, "_hang_cap", lambda _timeout_sec: _CAP_S)
    return request.param


def _still_works(harness):
    harness.assert_redos_immune(re.compile("a+"), "aaaa")


def test_an_adapter_without_finditer_is_rejected(harness):
    with pytest.raises(TypeError, match="finditer"):
        harness.assert_redos_immune(_SearchOnly(), "x")


def test_a_disabled_rule_passes(harness):
    harness.assert_redos_immune(None, "x")


def test_a_rewrite_that_raises_fails_with_its_error(harness):
    with pytest.raises(AssertionError, match="ValueError: boom in the rewrite"):
        harness.assert_redos_immune(_extraction_harness.RewriteProbe(_raises), "x")
    _still_works(harness)


def test_the_probe_calls_its_function_on_the_payload(harness):
    with pytest.raises(AssertionError, match="called with payload-7"):
        harness.assert_redos_immune(_extraction_harness.RewriteProbe(_records), "payload-7")


def test_a_child_that_dies_fails(harness):
    with pytest.raises(AssertionError, match="the ReDoS child died"):
        harness.assert_redos_immune(_extraction_harness.RewriteProbe(_exits), "x")
    _still_works(harness)


@pytest.mark.parametrize(
    "stuck",
    [re.compile("(a+)+$"), _extraction_harness.RewriteProbe(re.compile("(a+)+$").search)],
    ids=["pattern", "rewrite"],
)
def test_a_run_that_never_ends_fails_as_redos(harness, stuck):
    with pytest.raises(AssertionError, match="ReDoS TRIGGERED"):
        harness.assert_redos_immune(stuck, "a" * 40 + "!")
    _still_works(harness)


def test_loading_the_adapter_is_not_timed_by_the_hang_cap(harness):
    harness.assert_redos_immune(_SlowToLoad(), "x")


def test_the_grouped_sweep_names_a_rewrite_that_dies():
    with pytest.raises(AssertionError, match=r"died on payload .* for RewriteProbe"):
        _strict_harness.assert_redos_immune_all([(_extraction_harness.RewriteProbe(_exits), "x")])
