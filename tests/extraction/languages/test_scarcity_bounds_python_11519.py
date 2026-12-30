"""Strict extraction tests for Python scarcity bounds (#11519)."""

import time

import pytest

from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def test_python_dialect_declared_at_top_level():
    py_def = LANGUAGE_DEFINITIONS["python"]
    assert py_def.get("scarcity_bounds_dialect") == "python"
    assert "scarcity_bounds_dialect" not in py_def["rules"]


def test_python_all_six_bound_kinds_numeric_and_units():
    code = """import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from queue import Queue

MAX_ITERATIONS = 100

async def run():
    pool = ThreadPoolExecutor(max_workers=4)
    sem = asyncio.Semaphore(8)
    q = Queue(maxsize=64)
    await asyncio.wait_for(work(), timeout=30)
    await asyncio.sleep(0.5)
    fetch(url, timeout=timedelta(seconds=15), max_retries=3)
    monitor(poll_interval=5)
"""
    bounds = extract_scarcity_bounds("python", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("iteration", "MAX_ITERATIONS", "100", None, False) in summary
    assert ("pool", "ThreadPoolExecutor", "4", None, False) in summary
    assert ("pool", "asyncio.Semaphore", "8", None, False) in summary
    assert ("queue", "Queue", "64", None, False) in summary
    assert ("timeout", "asyncio.wait_for", "30", None, False) in summary
    assert ("timeout", "asyncio.sleep", "0.5", None, False) in summary
    assert ("timeout", "timeout", "timedelta(seconds=15)", "seconds", False) in summary
    assert ("retry", "max_retries", "3", None, False) in summary
    assert ("interval", "poll_interval", "5", None, False) in summary


def test_python_symbolic_bounds():
    code = """import os
from concurrent.futures import ThreadPoolExecutor

workers = os.cpu_count()
pool = ThreadPoolExecutor(max_workers=workers)
max_retries = int(os.getenv("MAX_RETRIES", "3"))
q = asyncio.Queue(cfg.queue_limit)
"""
    bounds = extract_scarcity_bounds("python", code)
    by_construct = {b["construct"]: b for b in bounds}
    assert by_construct["ThreadPoolExecutor"]["literal"] == "workers"
    assert by_construct["ThreadPoolExecutor"]["symbolic"] is True
    assert by_construct["max_retries"]["literal"] == 'int(os.getenv("MAX_RETRIES", "3"))'
    assert by_construct["max_retries"]["symbolic"] is True
    assert by_construct["asyncio.Queue"]["literal"] == "cfg.queue_limit"
    assert by_construct["asyncio.Queue"]["symbolic"] is True


def test_python_exclusions_strings_comments_none_and_annotations():
    code = '''# ThreadPoolExecutor(max_workers=4)
"""
Queue(maxsize=64)
max_retries = 3
"""
def f(timeout: int, max_retries: int | None = None):
    x = 3
    q = Queue()
    p = ThreadPoolExecutor()
    msg = "asyncio.sleep(5) max_retries=3"
    if max_retries == 3 or timeout >= 10:
        return None
    fetch(timeout=None)
'''
    assert extract_scarcity_bounds("python", code) == []


_INTERVAL_STEMS = (
    "poll",
    "heartbeat",
    "refresh",
    "tick",
    "sync",
    "check",
    "flush",
    "update",
    "scan",
    "ping",
    "keepalive",
)


@pytest.mark.parametrize("stem", _INTERVAL_STEMS)
def test_python_interval_names_are_read_in_both_spellings_12580(stem):
    code = f"{stem.upper()}_INTERVAL = timedelta(seconds=30)\nrun(\n    {stem}_interval=5,\n)\n"
    rows = [(r["bound_kind"], r["construct"], r["unit"], r["line"]) for r in extract_scarcity_bounds("python", code)]
    assert rows == [
        ("interval", f"{stem.upper()}_INTERVAL", "seconds", 1),
        ("interval", f"{stem}_interval", None, 3),
    ]


@pytest.mark.parametrize(
    "code",
    [
        "DQN(target_update_interval=10000)\n",  # training steps, not time
        "Trainer(val_check_interval=1.0)\n",  # a share of an epoch
        "Coordinator(update_interval=None)\n",  # updates are pushed: no period
        "if update_interval == 5:\n    pass\n",
        '"""update_interval = 5"""\n# SCAN_INTERVAL = 30\n',
    ],
    ids=["step_count", "epoch_share", "none", "comparison", "docstring_and_comment"],
)
def test_python_interval_lookalikes_are_not_periods_12580(code):
    assert extract_scarcity_bounds("python", code) == []


@pytest.mark.parametrize(
    "payload",
    [
        "ThreadPoolExecutor(max_workers=" + "1" * 20_000 + ")",
        "max_retries = " + " " * 20_000 + "3",
        "asyncio.wait_for(" + "(" * 5_000,
    ],
    ids=["long_digits", "long_spaces", "unclosed_parens"],
)
def test_python_redos_linear_scaling(payload):
    t0 = time.process_time()
    extract_scarcity_bounds("python", payload)
    assert time.process_time() - t0 < 0.25
