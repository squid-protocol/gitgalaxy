"""#12431: a deadline that is used on the spot, or built into an object, is not dropped."""

from __future__ import annotations

from typing import Any

import pytest

from gitgalaxy.core.deadline_propagation import (
    UNSUPPORTED_LANGUAGE_CAVEAT,
    analyze_function_deadline,
    compute_deadline_propagation,
)
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _info(lang: str, code: str, calls: list[str]) -> dict[str, Any]:
    info = analyze_function_deadline(lang, code, calls, rules=LANGUAGE_DEFINITIONS[lang]["rules"])
    assert info is not None
    return info


def _status(lang: str, code: str, internal_io: list[str], unresolved: tuple[str, ...] = ()) -> tuple[str, Any, str]:
    """Status, uncovered callee and boundary of the one entry point `code`, whose *internal_io* callees do IO."""
    path = "src/a.x"
    entry = {"name": "entry", "start_line": 1, "hit_vector": {}, "calls_out_to": [*internal_io, *unresolved]}
    entry["deadline_info"] = _info(lang, code, entry["calls_out_to"])
    funcs = [entry]
    sites: list[dict[str, Any]] = []
    for n, name in enumerate(internal_io, start=1):
        line = n * 100
        funcs.append({"name": name, "start_line": line, "hit_vector": {"io": 1}, "calls_out_to": []})
        site = {"src_path": path, "src_name": "entry", "src_line": 1, "callee": name, "resolution": "scoped"}
        sites.append({**site, "dst_path": path, "dst_name": name, "dst_line": line, "dst_kind": "function"})
    sites += [
        {"src_path": path, "src_name": "entry", "src_line": 1, "callee": name, "resolution": "none"}
        for name in unresolved
    ]
    _, summary = compute_deadline_propagation([{"path": path, "lang_id": lang, "functions": funcs}], sites)
    ep = next(e for e in summary["entry_points"] if e["name"] == "entry")
    return ep["status"], (ep["dies_at"] or {}).get("callee"), ep["boundary_status"]


def test_a_deadline_built_into_an_object_covers_the_calls_on_it() -> None:
    code = "void entry(int timeoutMillis) {\n try (Session s = new Session(h, timeoutMillis)) {\n  s.one(c);\n }\n}\n"
    assert _status("java", code, ["one"], ("Session",))[0] == "carried"


def test_a_deadline_set_on_a_pipe_covers_the_call_that_gets_the_pipe() -> None:
    code = "func entry(deadline time.Duration) {\n pw.SetWriteDeadline(time.Now().Add(deadline))\n go stream(pw)\n}\n"
    assert _status("go", code, ["stream"], ("SetWriteDeadline",))[0] == "carried"


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("rust", "async fn entry(timeout: Duration) {\n time::timeout(timeout, fetch()).await;\n}\n"),
        ("typescript", "function entry(timeoutMs: number) {\n return raceTimeout(fetch(), timeoutMs);\n}\n"),
        ("python", "async def entry(timeout):\n    async with asyncio.timeout(timeout):\n        await fetch()\n"),
        ("kotlin", "suspend fun entry(timeout: Duration) {\n withTimeout(timeout) {\n  fetch()\n }\n}\n"),
    ],
)
def test_a_call_wrapped_in_the_limit_is_covered(lang: str, code: str) -> None:
    assert _status(lang, code, ["fetch"])[0] == "carried"


def test_a_call_after_the_limited_block_is_a_gap() -> None:
    code = "async def entry(timeout):\n    async with asyncio.timeout(timeout):\n        await a()\n    fetch()\n"
    assert _status("python", code, ["a", "fetch"])[:2] == ("partial", "fetch")


def test_watching_the_deadline_uses_it_but_reading_from_it_does_not() -> None:
    watch = "func entry(ctx context.Context) {\n select {\n case <-ctx.Done():\n  return\n }\n}\n"
    assert _status("go", watch, ["Done"])[0] == "carried"
    read = 'func entry(ctx context.Context) {\n u := ctx.Value("user")\n fetch(u)\n}\n'
    assert _status("go", read, ["fetch"])[:2] == ("dropped", "fetch")


def test_io_beside_a_used_deadline_is_partial_and_named() -> None:
    code = (
        "func entry(deadline time.Duration) {\n checkMsgs()\n"
        " pw.SetWriteDeadline(time.Now().Add(deadline))\n go stream(pw)\n}\n"
    )
    assert _status("go", code, ["checkMsgs", "stream"], ("SetWriteDeadline",)) == ("partial", "checkMsgs", "partial")


def test_a_deadline_enforced_with_the_functions_own_clock_is_used() -> None:
    code = (
        "def entry(timeout):\n    end = time.monotonic() + timeout\n    while time.monotonic() < end:\n        poll()\n"
    )
    assert _status("python", code, ["poll"])[0] == "partial"


def test_a_deadline_passed_under_another_name_is_carried_to_an_unknown() -> None:
    assert _status("python", "def entry(timeout):\n    fetch(timeout)\n", ["fetch"]) == (
        "carried",
        None,
        "unknown_in_callee",
    )


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("python", "def entry(timeout):\n    fetch()\n"),
        # Logging a deadline does not use it.
        ("python", "def entry(timeout):\n    log.info(timeout)\n    fetch()\n"),
        # An explicit "no deadline" stays a drop, whatever else the function does with its own.
        ("go", "func entry(ctx context.Context) {\n save(ctx)\n fetch(context.Background())\n}\n"),
    ],
)
def test_a_real_drop_is_still_dropped(lang: str, code: str) -> None:
    status, callee, _ = _status(lang, code, ["fetch"], ("info", "save"))
    assert (status, callee) == ("dropped", "fetch")


def test_a_reply_fetched_under_the_deadline_is_not_the_deadline() -> None:
    code = "def entry(timeout):\n    reply = client.get(url, timeout=timeout)\n    save(reply)\n"
    assert _info("python", code, ["get", "save"])["forwarded_callees"] == ["get"]


@pytest.mark.parametrize(
    ("lang", "code", "accepts"),
    [
        ("python", "def f(ctx: dict):\n    g(ctx)\n", False),
        ("python", "def f(ctx):\n    g(ctx)\n", True),
        ("python", "def f(ctx: RequestContext):\n    g(ctx)\n", True),
        ("kotlin", "fun maxAge(maxAge: Duration) {\n g(maxAge)\n}\n", False),
        ("kotlin", "fun add(name: String, value: Instant) {\n g(value)\n}\n", False),
        ("kotlin", "fun get(url: String, readTimeout: Duration) {\n g(readTimeout)\n}\n", True),
        ("kotlin", "fun connectTimeout(duration: Duration) {\n g(duration)\n}\n", True),
        ("java", "void f(Duration age) {\n g(age);\n}\n", False),
        ("java", "void f(Deadline d) {\n g(d);\n}\n", True),
        ("rust", "fn f(ttl: Duration) {\n g(ttl);\n}\n", False),
        ("rust", "fn f(until: Instant) {\n g(until);\n}\n", True),
    ],
)
def test_a_time_value_is_a_deadline_only_when_a_name_says_so(lang: str, code: str, accepts: bool) -> None:
    assert _info(lang, code, ["g"])["accepts_deadline"] is accepts


def test_a_language_the_analysis_cannot_read_is_named() -> None:
    fn = {"name": "f", "start_line": 1, "hit_vector": {"io": 1}}
    files = [
        {"path": "a.c", "lang_id": "c", "functions": [fn]},
        {"path": "tests/b.c", "lang_id": "c", "functions": [fn]},
    ]
    _, summary = compute_deadline_propagation(files, [])
    assert summary["unsupported_languages"] == {"c": 1}
    assert summary["counts"]["entry_points_total"] == 0
    assert UNSUPPORTED_LANGUAGE_CAVEAT in summary["caveats"]
