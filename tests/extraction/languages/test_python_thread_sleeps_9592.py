"""#9592: Python thread_sleeps counts timed waits and timer deferral."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

RULE = LANGUAGE_DEFINITIONS["python"]["rules"]["thread_sleeps"]


def _n(src):
    return len(RULE.findall(src))


def test_issue_reproduction():
    src = (
        "import threading\n\ndef wait_for(event):\n    return event.wait(timeout=2.0)\n\n"
        "def later(cb):\n    threading.Timer(3.0, cb).start()\n"
    )
    assert _n(src) == 2


@pytest.mark.parametrize(
    "src",
    [
        "ev.wait(timeout=1)",
        "cond.wait_for(pred, timeout=5)",
        "t.join(timeout=2)",
        "lock.acquire(timeout=1)",
        "fut.result(timeout=3)",
        "await asyncio.wait_for(c, timeout=1)",
        "ev.wait(2.0)",
        "t.join(2)",
        "Timer(1, f).start()",
        "threading.Timer(1, f)",
        "loop.call_later(1, f)",
        "loop.call_at(t, f)",
        "ev.wait (timeout = 1)",
    ],
)
def test_positive_forms_count_once(src):
    assert _n(src) == 1


@pytest.mark.parametrize(
    "src",
    [
        "class Timer(Base):",
        "x = metrics.Timer(name)",
        "os.wait()",
        "ev.wait()",
        'x = ",".join(xs)',
        "timeout = 5",
        "r = requests.get(url, timeout=5)",
        "x.waiter(timeout=1)",
        'msg = "waiting"',
        "x = obj.call_later_than",
    ],
)
def test_decoys_do_not_count(src):
    assert _n(src) == 0


def test_existing_forms_count_once():
    assert _n("time.sleep(1)") == 1
    assert _n("Thread.join(t)") == 1
    assert _n("t.join(timeout=1)") == 1
    assert _n("sleep(1)") == 1
