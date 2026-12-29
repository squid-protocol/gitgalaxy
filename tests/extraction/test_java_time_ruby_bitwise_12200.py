"""Java `time_date_logic` reads time arithmetic on a time value only, and Ruby `bitwise_ops` leaves array operations alone (#12205, #12200).

Each snippet runs through the real pipeline: the Java rule names the receiver's type, which only the detector's `typed_receiver` filter checks.
The parser oracle that scores the cells is held to the same readings.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from tests.tools.family_planted_runner import run_snippet

JAVA = [
    # a declared time value, by parameter, local, field and `var`
    ("Instant f(Instant start, long ms) { return start.plus(ms, unit); }", 1),
    ("long f() { Duration wait = conf.wait(); return wait.toMillis(); }", 1),
    ("private final Duration ttl;\n  Object f(int n) { return this.ttl.multipliedBy(n); }", 1),
    ("String f(LocalDateTime at, DateTimeFormatter iso) { return at.format(iso); }", 1),
    ("Object f() { var now = Instant.now(); return now.minus(x, unit); }", 2),
    # names only a date type has, on any receiver
    ("boolean f(Loan a, Loan b) { return a.getDueDate().isBefore(b.getDueDate()); }", 1),
    ("Object f() { return getDate().withDayOfMonth(1).atStartOfDay(); }", 2),
    # the argument or the clock read before it says it is time
    ("Object f() { return due().plus(Period.ofDays(3)); }", 2),
    ("Object f() { return clock().now().plus(ttl); }", 1),
    # qualified constructors, time zones, formatters
    ("Object f(java.util.Date d) { return new java.sql.Date(d.getTime()); }", 1),
    ('Object f() { return TimeZone.getTimeZone("UTC"); }', 1),
    ("Object f() { return DateFormat.getDateInstance(DateFormat.SHORT); }", 1),
    # another type's `plus` / `minus` / `format` / `until`, and a class literal
    ("Money f(Money total, Money fee) { return total.plus(fee).minus(getPaid(currency)); }", 0),
    ("Money f(Money total) { return total.multipliedBy(3).dividedBy(2); }", 0),
    ("String f(Object x) { return String.format(fmt, x) + messages.format(x); }", 0),
    ("void f() { driver.until(ready); json.parse(text); }", 0),
    ("Object f() { return LocalDate.class; }", 0),
    ('String f(Duration ttl) { return "ttl.toMillis() a.isBefore(b)"; }', 0),
]
RUBY = [
    ("mask = flags | READ_BIT", 1),
    ("bit = regs[0] & mask", 1),
    ("keys = options.keys & [:prefix, :suffix]", 0),
    ("tags = Array(names) | [name]", 0),
]


def _java(code: str) -> str:
    return f"class A {{\n  {code}\n}}\n"


@pytest.mark.parametrize(("code", "sites"), JAVA)
def test_java_time_rule(code: str, sites: int) -> None:
    found = run_snippet("java", "time_date_logic", _java(code))
    assert found >= sites if sites else found == 0, f"{found} hits"


@pytest.mark.parametrize(("code", "sites"), RUBY)
def test_ruby_bitwise_rule(code: str, sites: int) -> None:
    assert run_snippet("ruby", "bitwise_ops", f"def f\n  {code}\nend\n") == sites


def _oracle(lang: str, key: str, src: str) -> int:
    pytest.importorskip("tree_sitter_language_pack")
    import family_oracle_ts as ts

    oracle = ts.get_oracle(lang)
    node = next(n for (name, _line), n in oracle.index(src).items() if name == "f")
    return oracle.count(node)[0].get(key, 0)


@pytest.mark.parametrize(("code", "sites"), JAVA)
def test_java_time_oracle(code: str, sites: int) -> None:
    assert (_oracle("java", "time", _java(code)) > 0) == (sites > 0)


@pytest.mark.parametrize(
    ("code", "sites"), [*RUBY, ("1 << (limit * 8 - 1)", 1), ("list << item", 0), ("kept = keys & %i[a b]", 0)]
)
def test_ruby_bitwise_oracle(code: str, sites: int) -> None:
    assert _oracle("ruby", "bitwise", f"def f\n  {code}\nend\n") == sites
