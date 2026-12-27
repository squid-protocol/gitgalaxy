"""Python keyword-family rules after the #8863 validity pass: each family counts what its contract names."""

import pytest

from gitgalaxy.core.python_import_aliases import alias_hits
from gitgalaxy.standards.language_standards.languages import python as py_lang


def _rule(key):
    for obj in vars(py_lang).values():
        if isinstance(obj, dict):
            for v in [obj, *[x for x in obj.values() if isinstance(x, dict)]]:
                if key in v and "telemetry" in v:
                    return v[key]
    raise AssertionError(f"python {key} rule not found")


POSITIVE = {
    "high_risk_execution": ["exit(1)", "sys.exit(2)"],
    "telemetry": ["self.log.info('x')", "self._log.warning('x')", "LOG.debug('x')", "logger.error('x')"],
    "thread_sleeps": ["time.sleep(1)", "await anyio.sleep(1)", "sleep(0.5)", "asyncio.sleep(1)"],
    "time_date_logic": [
        "timezone.utcnow()",
        "dt_util.now()",
        "t = gmtime(x)",
        "d.isoformat()",
        "time.time()",
    ],
    # #12170: creating a lock (`threading.Lock()`, `Condition()`) is not a site (owner ruling 2026-12-26)
    "sync_locks": ["with self._lock:", "self.acquire()", "self.release()", "cond.notify_all()"],
    "io": [
        "open(p)",
        "f.read(4)",
        "out.write(b)",
        "p.mkdir()",
        "requests.get(u)",
        "sys.stdout",
        "reader = open",
        "folder = pathlib",
        "plug = socket",
    ],
    "concurrency": ["async def f():", "await x", "asyncio.run(m())"],
    "comprehensions": ["[x for x in y]", "(a for a, b in z)", "map(f, xs)", "reduce(f, xs)"],
    "bitwise_ops": ["x = a | b", "m |= 3", "y = a & mask", "z = a << 2"],
}
NEGATIVE = {
    "high_risk_execution": ["self.exit(1)", "platform.system()"],
    "thread_sleeps": ["x = sleeper"],
    "time_date_logic": ["time.sleep(1)", "parts = time.split()"],
    "sync_locks": [
        "lock = threading.Lock()",
        "class Event(BaseModel):",
        "x.release(code)",
        'log.warn("Bus Lock Detected")',
    ],
    "io": [
        "self.open = True",
        "pool['open']",
        "self.requests = []",
        "self.requests[-1].x",
        "self.socket = s",
        "socket = s",
        "import socket",
        "from pathlib import Path",
        "x = 'open'",
        "f(open=True)",
    ],
    "comprehensions": ['log("for the schedule runtime")', 'error(pos, "for-from loop (x)")'],
    "bitwise_ops": [
        "def f(a: int | str) -> None:",
        "    a: A | B,",
        "    | Foo = Default(x),",
        "def f() -> X | Y:",
        "x: int | None = None",
        'get("/?a=1&b=2")',
        'code.putln("&%s")',
        ">>> print(x)",
    ],
}


@pytest.mark.parametrize(
    ("key", "line"), [(k, line) for k, lines in POSITIVE.items() for line in lines], ids=lambda v: str(v)[:30]
)
def test_contract_forms_count(key, line):
    assert _rule(key).search(line)


@pytest.mark.parametrize(
    ("key", "line"), [(k, line) for k, lines in NEGATIVE.items() for line in lines], ids=lambda v: str(v)[:30]
)
def test_other_constructs_do_not_count(key, line):
    assert not _rule(key).search(line)


def test_embedded_python_log_receiver_counts():
    from gitgalaxy.standards.language_standards.languages import embedded_python as emb

    rx = emb.DEFINITION["rules"]["telemetry"]
    assert rx.search('log.info("ACT", "x")') and rx.search("self._log.warn(m)")
    assert not rx.search("catalog.info = 1")


# #9595: a type-only mention is a reference, not a time_date_logic site.
TIME_SITES = [
    ("def f(born: datetime.date, at: datetime.datetime) -> datetime.timedelta:", 0),
    ("label: datetime.timedelta = None", 0),
    ("wait: Optional[timedelta] = None", 0),
    ("rows: list[datetime.datetime] = []", 0),
    ("cal: calendar.Calendar", 0),
    ("isinstance(x, (datetime.datetime, timedelta))", 0),
    ("class Stamp(datetime.datetime):", 0),
    ("class Month(calendar.HTMLCalendar):", 0),
    ("from datetime import date, datetime, timedelta", 0),
    ("import calendar", 0),
    ("Interval = None | str | timedelta", 0),
    ("{datetime.timedelta: handler}", 0),
    ("self.calendar.refresh()", 0),
    ("x.__class__ is timedelta.__class__", 0),
    ("d = timedelta(days=1)", 1),
    ("d = datetime.timedelta(days=1)", 1),
    ("d = datetime.datetime(2020, 1, 1)", 1),
    ("d = datetime.datetime.now()", 1),
    ("d = datetime.datetime.combine(a, b)", 1),
    ("d = datetime.datetime.min", 1),
    ("d = timedelta.max", 1),
    ("leap = calendar.isleap(year)", 1),
    ("days = calendar.mdays[month]", 1),
]


@pytest.mark.parametrize(("text", "count"), TIME_SITES)
def test_time_date_logic_counts_uses_not_type_mentions(text, count):
    assert len(_rule("time_date_logic").findall(text)) == count, text


@pytest.mark.parametrize(
    "code",
    [
        "from datetime import timedelta as td\ntd(days=2)",
        "from datetime import datetime as D\nD(2020, 1, 1)",
        "from datetime import datetime as D\nD.now()",
        "from datetime import date as day\nday.today()",
        "import datetime as dt\ndt.timezone(offset)",
        "from time import time\ntime()",
        "from time import monotonic_ns as clock\nclock()",
        "import calendar as cal\ncal.monthrange(2020, 1)",
    ],
)
def test_time_date_logic_reads_import_bound_calls(code):
    assert len(alias_hits(code).get("time_date_logic", [])) == 1, code


@pytest.mark.parametrize(
    "code",
    [
        "from datetime import timedelta as td\nx: td = None",
        "from arrow import now as clock\nclock()",
        "from time import sleep as nap\nnap(1)",
        "from datetime import timedelta as td\ndef td(x): return x",
    ],
)
def test_time_date_logic_alias_references_are_not_sites(code):
    assert alias_hits(code).get("time_date_logic", []) == [], code
