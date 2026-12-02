# ruff: noqa: S101
"""JavaScript holdout fixes read as CONSTRUCTS, not as the spellings the holdout happened to use (#9930-#9936, #9835).

Every row is (family, snippet, expected count) through the real pipeline (`run_snippet`): the planted holdout names one
spelling per construct; these rows pin the rest of each construct's vocabulary (the Console API, the DOM Node child-list
mutators, the jest / mocha / vitest / node:test declaration modifiers, ...) and the neighbouring spellings that must not count.
"""

from __future__ import annotations

import pytest

from tests.tools.family_planted_runner import run_snippet

ROWS = [
    # --- debug_prints: the CALL of a Console method (or the stdout / stderr stream), never a reference or a key (#9930)
    *[("debug_prints", f"console.{m}(x);", 1) for m in (
        "log", "info", "debug", "warn", "error", "trace", "dir", "dirxml", "table", "group", "groupCollapsed", "count",
        "countReset", "time", "timeLog", "timeEnd",
    )],  # fmt: skip
    ("debug_prints", "console['warn'](x);", 1),
    ("debug_prints", "console.log.apply(console, args);", 1),
    ("debug_prints", "process.stderr.write(msg);", 1),
    ("debug_prints", "process.stdout.write(msg);", 1),
    ("debug_prints", "const l = console.log;", 0),
    ("debug_prints", "items.forEach(console.log);", 0),
    ("debug_prints", "const o = { log: console.log };", 0),
    ("debug_prints", "const s = process.stdout;", 0),
    # --- thread_sleeps: a timed-wait CALL; a reference, a parameter, a property read is not one; setImmediate is a deferral (Q12)
    ("thread_sleeps", "setTimeout(f, 1);", 1),
    ("thread_sleeps", "await scheduler.wait(10);", 1),
    ("thread_sleeps", "Atomics.waitAsync(a, 0, 0, 5);", 1),
    ("thread_sleeps", "const t = setInterval;", 0),
    ("thread_sleeps", "const o = { sleep: 1 };", 0),
    ("thread_sleeps", "setImmediate(f);", 0),
    # --- events: the publishing side; `on` / `once` / `off` register and are listeners' (Q18)
    ("events", "store.dispatch(action);", 1),
    ("events", "bus.publish(topic, m);", 1),
    ("events", "el.dispatchEvent(ev);", 1),
    ("events", "const ch = new MessageChannel();", 1),
    ("events", "const t = new EventTarget();", 1),
    ("events", "const e = new events.EventEmitter();", 1),
    ("events", "emitter.on('x', h);", 0),
    ("events", "emitter.once('x', h);", 0),
    ("events", "function f(EventEmitter) { return 1; }", 0),
    ("events", "const ev = new Event('x');", 0),
    # --- listeners: the registration CALL
    ("listeners", "emitter.on('x', h);", 1),
    ("listeners", "emitter.prependOnceListener('x', h);", 1),
    ("listeners", "el.addEventListener('click', h);", 1),
    ("listeners", "const s = o.on;", 0),
    ("listeners", "const o = { subscribe: 1 };", 0),
    # --- safety: the guarded region's keywords, not a property named so; plain tests are not safety (#9859)
    ("safety", "try { f(); } catch (e) { g(); }", 2),
    ("safety", "try { f(); } catch { g(); }", 2),
    ("safety", "p.catch(h);", 1),
    ("safety", "const t = o.try; const c = { catch: 1 };", 0),
    ("safety", "const a = x?.y; const b = x?.[0]; const c = f?.();", 3),
    ("safety", "const a = x ?.5 : 1;", 0),
    ("safety", "if (typeof x === 'string' && x instanceof Y && x !== z) {}", 0),
    ("safety", "Number.isInteger(n); Number.isSafeInteger(n);", 2),
    ("safety", "assert(ok);", 1),
    ("safety", "assert.ok(ok);", 0),
    ("safety", "Object.freeze(c);", 0),
    # --- branch: `?.` chooses nothing, `??` and the ternary do
    ("branch", "const a = x?.y;", 0),
    ("branch", "const a = x?.[0] ?? f?.();", 1),
    ("branch", "const a = c ? 1 : 2;", 1),
    ("branch", "const a = c ? .5 : 1;", 1),
    # --- regex_execution: a string pattern evaluates no regular expression (#9933); `.match` / `.search` build one from it
    ("regex_execution", "s.replace('a', 'b');", 0),
    ("regex_execution", "s.replaceAll(`a`, 'b');", 0),
    ("regex_execution", "s.split(',');", 0),
    ("regex_execution", "s.split(sep);", 1),
    ("regex_execution", "s.replace(/a/g, 'b');", 1),
    ("regex_execution", "s.match('a+');", 1),
    # --- state_mutation: a default in a destructuring pattern declares (#9935); the child-list mutators write (Q4)
    ("state_mutation", "const { depth = 1 } = o;", 0),
    ("state_mutation", "function f({ depth = 1, name = 'x' }) { return depth; }", 0),
    ("state_mutation", "for (const { a = 1 } of xs) { use(a); }", 0),
    ("state_mutation", "if (ok) { depth = 1; }", 1),
    ("state_mutation", "switch (x) { case 1: { y = 2; } }", 1),
    ("state_mutation", "parent.removeChild(el);", 1),
    ("state_mutation", "parent.replaceChild(a, b);", 1),
    ("state_mutation", "parent.appendChild(a);", 1),
    ("state_mutation", "parent.insertBefore(a, b);", 1),
    ("cleanup", "parent.removeChild(el);", 0),
    # --- test: every runner's declaration modifier (#9936)
    *[("test", f"{head}('a', () => {{ 1; }});", 1) for head in (
        "describe", "describe.only", "describe.skip", "describe.todo", "describe.concurrent", "describe.sequential",
        "it", "it.only", "it.skip", "it.todo", "it.concurrent", "it.failing", "test", "test.only", "test.skip",
        "test.todo", "test.concurrent", "test.fails", "test.shuffle", "test.skip.each([1])", "test.each([1])",
        "describe.each([1])", "it.each([1])", "test.concurrent.each([1])", "test.runIf(ok)", "test.skipIf(no)", "xit",
        "xdescribe", "xtest",
    )],  # fmt: skip
    ("test", "test.each`\n a | b\n ${1} | ${2}\n`('d', (a, b) => { 1; });", 1),
    ("test", "const ok = re.test(s);", 0),
    ("test", "const o = { test: 1, it: 2 };", 0),
    # --- time_date_logic: a clock read; a calendar getter reads a value already held (Q5, Q11)
    ("time_date_logic", "const t = process.hrtime();", 1),
    ("time_date_logic", "const t = process.hrtime.bigint();", 1),
    ("time_date_logic", "const y = d.getFullYear() + d.getMonth() + d.getTime();", 0),
    # --- reflection: neither `eval` / `new Function` (high_risk_execution's, Q6) nor `Object.assign` (a copy, Q13)
    ("reflection_metaprogramming", "eval(code); new Function('a', code);", 0),
    ("reflection_metaprogramming", "Object.assign(a, b);", 0),
    ("high_risk_execution", "eval(code); new Function('a', code);", 2),
    # --- io: the facility, not a property of another object; `path.*` and `require(...)` are not io (Q8, Q17)
    ("io", "o.fetch = null; api.fetch(id);", 0),
    ("io", "window.fetch(url);", 1),
    ("io", "path.join(a, b); path.resolve(a);", 0),
    ("io", "const h = require('http'); const n = require('net');", 0),
    # --- panics_and_aborts: the statement keyword, not a key or property
    ("panics_and_aborts", "const o = { throw: 1 }; o.throw;", 0),
    ("panics_and_aborts", "if (!ok) throw new Error('x');", 1),
    ("panics_and_aborts", "controller.abort();", 0),
    ("panics_and_aborts", "process.abort();", 1),
    # --- safety_bypasses: an escape hatch, not equality or a TLS flag (Q19, Q20)
    ("safety_bypasses", "const eq = a == b; const ne = a != b;", 0),
    ("safety_bypasses", "agent({ rejectUnauthorized: false });", 0),
    ("safety_bypasses", "const u = void 0; with (o) { f(); }", 2),
    ("safety_bypasses", "const w = list.with(0, 1); const v = o.void;", 0),
    # --- closures: a function expression is a closure wherever it is bound (#9835)
    ("closures", "const gen = function* () { yield 1; };", 1),
    ("closures", "const o = { h: function (a) { return a; } };", 1),
    ("closures", "x.y = function () {};", 1),
    ("closures", "function named() { return 1; }", 0),
]  # fmt: skip


@pytest.mark.parametrize(("family", "code", "expected"), ROWS, ids=[f"{r[0]}-{i}" for i, r in enumerate(ROWS)])
def test_construct(family, code, expected):
    assert run_snippet("javascript", family, code + "\n") == expected, code


def _unit_closures(code: str) -> dict[str, int]:
    from tests.tools import family_planted_runner as runner

    run_snippet("javascript", "closures", code)  # builds the shared extractor and Prism
    streams = runner._PRISM.split_streams(code, "javascript")
    res = runner._EXTRACTORS["javascript"].splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return {f["name"]: f.get("hit_vector", {}).get("closures", 0) for f in res["functions"]}


def test_unit_header_is_not_its_own_closure_9835():
    """`name: function () {}` / `name = function* () {}` is the unit ITSELF: the file counts it, the unit's own count does not."""
    code = (
        "const api = {\n"
        "  ajaxSetup: function (a) { return a; },\n"
        "  other: function (b) { return [1].map(function (x) { return x; }); },\n"
        "};\n"
        "function setup() {\n"
        "  const gen = function* () { yield 1; };\n"
        "  return { run: () => 1 };\n"
        "}\n"
    )
    units = _unit_closures(code)
    assert units["ajaxSetup"] == 0
    assert units["other"] == 1  # the callback inside it
    assert units["gen"] == 0
    assert units["setup"] == 2  # `function*` and the arrow are defined inside it
    assert run_snippet("javascript", "closures", code) == 5
