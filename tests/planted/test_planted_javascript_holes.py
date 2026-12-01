# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for JavaScript: families that have a JavaScript rule but NO parser score in the baseline.

Protocol: docs/agents/planted-test-protocol.md (SOP-004-v1). Same shape and rules as tests/planted/test_planted_javascript.py:
every snippet parses with tree-sitter's JavaScript grammar (`family_oracle_ts.get_parser("javascript")`, `has_error` is False;
checked below); `CASES` is the blind set, `ADDED` the after-run set, `XFAIL` the engine misses (strict, with an issue URL) and
owner questions.

Families picked (all defined for javascript, common in real JavaScript, no parser score, none in NON_DECOY_FAMILIES):
state_mutation, cleanup, safety, safety_bypasses, test, events, listeners, reflection_metaprogramming.
String literals are masked (a keyword in a string or in template-literal text is zero hits; a `${...}` hole is code).
"""

from __future__ import annotations

import os
import sys
import textwrap

import pytest

_TOOLS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from family_oracle_ts import get_parser  # noqa: E402
from family_planted_runner import run_snippet  # noqa: E402


def C(cid: str, cls: str, k: int, code: str) -> tuple[str, str, int, str]:
    return (cid, cls, k, textwrap.dedent(code).lstrip("\n"))


LANGUAGE = "javascript"

CASES: dict[str, list[tuple[str, str, int, str]]] = {}
ADDED: dict[str, list[tuple[str, str, int, str]]] = {}
XFAIL: dict[tuple[str, str], str] = {
    ("state_mutation", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9843",
    ("cleanup", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9845",
    ("cleanup", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9844",
    ("cleanup", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9845",
    ("cleanup", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9844",
    ("cleanup", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9845",
    (
        "cleanup",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9844; https://github.com/squid-protocol/gitgalaxy/issues/9845",
    ("safety", "p1"): "https://github.com/squid-protocol/gitgalaxy/issues/9846",
    ("safety", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9847",
    ("safety", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9846",
    ("safety", "f5"): "https://github.com/squid-protocol/gitgalaxy/issues/9859",
    ("safety", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9834",
    (
        "safety",
        "m1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9846; https://github.com/squid-protocol/gitgalaxy/issues/9847; https://github.com/squid-protocol/gitgalaxy/issues/9859",
    ("safety", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9846",
    ("safety_bypasses", "p1"): "https://github.com/squid-protocol/gitgalaxy/issues/9851",
    ("safety_bypasses", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9851",
    ("safety_bypasses", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9850",
    ("safety_bypasses", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9850",
    ("safety_bypasses", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9851",
    ("safety_bypasses", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9851",
    (
        "safety_bypasses",
        "m1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9850; https://github.com/squid-protocol/gitgalaxy/issues/9851",
    (
        "safety_bypasses",
        "m2",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9850; https://github.com/squid-protocol/gitgalaxy/issues/9851",
    ("safety_bypasses", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9851",
    ("test", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9852",
    ("events", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9853",
    ("events", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9853",
    ("events", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9834",
    (
        "events",
        "f5",
    ): "owner-question: does a listener registration (.on / .off) also count as events ('a signal connect')? the engine counts it",
    (
        "events",
        "m1",
    ): "owner-question: does a listener registration (.on / .off) also count as events ('a signal connect')? the engine counts it",
    ("listeners", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9854",
    ("listeners", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9854",
    ("listeners", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9834",
    ("reflection_metaprogramming", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9855",
    ("reflection_metaprogramming", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9855",
    ("reflection_metaprogramming", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9855",
    ("reflection_metaprogramming", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9855",
    ("reflection_metaprogramming", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9856",
}

# ---------------------------------------------------------------------------------------------------------------------
# state_mutation: a statement that writes a new value into state that already exists (re-assignment plain/compound/++,
# in-place container update, write through a reference). Not a declaration, not a comparison, not a read.
# ---------------------------------------------------------------------------------------------------------------------
CASES["state_mutation"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function reset(o) {
          o.count = 0;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        function tally(items, totals) {
          let count = 0;
          for (const item of items) {
            count += item.qty;
            totals[item.kind] = count;
          }
          totals.last = count;
          return count;
        }
        """,
    ),
    C(
        "p3",
        "P3_increment_decrement_compound",
        3,
        r"""
        function step(a, b, c) {
          a++;
          --b;
          c -= 2;
          return [a, b, c];
        }
        """,
    ),
    C(
        "p4",
        "P4_collection_mutators",
        4,
        r"""
        function record(items, cache, seen, a, b, k, v) {
          items.push(a);
          cache.set(k, v);
          seen.add(a);
          seen.delete(b);
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        3,
        r"""
        function three(a, b, c) {
          a = 1; b = 2; c.x = 3;
          return [a, b, c];
        }
        """,
    ),
    C(
        "p6",
        "P6_destructuring_swap",
        1,
        r"""
        function swap(a, b) {
          [a, b] = [b, a];
          return [a, b];
        }
        """,
    ),
    C(
        "p7",
        "P7_this_property_and_index",
        2,
        r"""
        class Box {
          fill(v) {
            this.total = 0;
            this.items[0] = v;
          }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // x = 1; count++; items.push(x)
          const y = x; // y += 2
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(x) {
          /* x = 1;
           * total += x;
           * list.push(x);
           */
          return x;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "x = 1; y += 2; z++";
          const b = 'list.push(x)';
          const c = `total = ${n} then count++`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(list) {
          const pushCount = list.length;
          const deleted = false;
          const setSize = 3;
          const added = list.filter((x) => x.added);
          return pushCount + (deleted ? 1 : 0) + setSize + added.length;
        }
        """,
    ),
    C(
        "f5",
        "F5_comparisons",
        0,
        r"""
        function compare(a, b) {
          const eq = a == b;
          const same = a === b;
          const diff = a !== b;
          const le = a <= b;
          const ge = a >= b;
          return [eq, same, diff, le, ge];
        }
        """,
    ),
    C(
        "f5b",
        "F5b_declarations_and_defaults",
        0,
        r"""
        function init(size = 10) {
          let x = 5;
          const y = { a: 1 };
          var z = [1, 2];
          return x + y.a + z.length + size;
        }
        """,
    ),
    C(
        "f5c",
        "F5c_reads_only",
        0,
        r"""
        function readonly(arr, map, set, o) {
          const a = arr.map((x) => x * 2).slice(1);
          const b = map.get("k");
          const c = set.has(3);
          const d = Object.keys(o);
          return [a, b, c, d, this.count];
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /a=b/.test(s) || /x\+=y/.test(s) || /(\w+)\+\+/.test(s);
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "x = \
        1; y += 2";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        function addToCart(cart, item, qty) {
          // cart.total = 0 would reset it
          const note = "cart.count += 1";
          let line = cart.lines.find((l) => l.sku === item.sku);
          if (!line) {
            line = { sku: item.sku, qty: 0 };
            cart.lines.push(line);
          }
          line.qty += qty;
          cart.total = cart.lines.reduce((sum, l) => sum + l.qty * item.price, 0);
          const same = cart.total === line.qty;
          const lines = cart.lines.length;
          const label = same ? note : "cart";
          return { cart, label, lines };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        6,
        r"""
        class Counter {
          constructor(start) {
            this.value = start;
            this.history = [];
          }

          increment(by = 1) {
            this.history.push(this.value);
            this.value += by;
            return this.value;
          }

          reset() {
            // this.value = 0
            const old = this.value;
            this.value = 0;
            this.history.length = 0;
            return old === 0 ? "was zero" : "was " + old;
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        5,
        r"""
        function bubble(arr) {
          const text = "arr[i] = arr[j]; swaps++";
          let swaps = 0;
          for (let i = 0; i < arr.length; i++) {
            for (let j = 0; j < arr.length - i - 1; j++) {
              if (arr[j] > arr[j + 1]) {
                const tmp = arr[j];
                arr[j] = arr[j + 1];
                arr[j + 1] = tmp;
                swaps++;
              }
            }
          }
          return swaps > 0 ? swaps : text;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# cleanup: a site that explicitly destroys state or releases a held resource (close/destroy/dispose call, removal of
# external state such as a file, the opener of a guaranteed-teardown region: finally). Not a declaration named close.
# ---------------------------------------------------------------------------------------------------------------------
CASES["cleanup"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function done(stream) {
          stream.close();
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        async function copyFile(src, dst) {
          const input = fs.createReadStream(src);
          const output = fs.createWriteStream(dst);
          await pipeline(input, output);
          input.close();
          output.close();
          fs.unlinkSync(src);
        }
        """,
    ),
    C(
        "p3",
        "P3_finally_region",
        1,
        r"""
        function guarded(work, done) {
          try {
            work();
          } finally {
            done();
          }
        }
        """,
    ),
    C(
        "p4",
        "P4_dispose_destroy",
        2,
        r"""
        function drop(session, socket) {
          session.dispose();
          socket.destroy();
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function both(a, b) {
          a.close(); b.close();
        }
        """,
    ),
    C(
        "p6",
        "P6_remove_external_state",
        2,
        r"""
        async function purge(dir, file) {
          fs.rmSync(dir, { recursive: true });
          await fs.promises.unlink(file);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(s) {
          // s.close(); s.destroy(); fs.unlinkSync(p)
          const y = s; // conn.dispose()
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(s) {
          /* try { } finally { s.close(); }
           * fs.rmSync(dir);
           */
          return s;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "stream.close()";
          const b = 'finally { conn.destroy() }';
          const c = `fs.unlinkSync(${n})`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(items) {
          const closeEnough = items.length;
          const isClosed = false;
          const closet = 2;
          const disclose = 3;
          return closeEnough + (isClosed ? 1 : 0) + closet + disclose;
        }
        """,
    ),
    C(
        "f5",
        "F5_method_declarations",
        0,
        r"""
        class Session {
          close() {
            return this.closed;
          }
          dispose() {
            return this.closed;
          }
          destroy() {
            return this.closed;
          }
        }
        """,
    ),
    C(
        "f5b",
        "F5b_map_delete_owner_question",
        0,
        r"""
        function forget(cache, seen, key) {
          cache.delete(key);
          seen.delete(key);
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /close|destroy|dispose/.test(s) || /finally \{/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_property_reads",
        0,
        r"""
        function status(session) {
          const closed = session.closed;
          const state = session.state === "closed";
          return closed || state;
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "stream.\
        close()";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        async function withConnection(pool, work) {
          // conn.close() runs in the finally block
          const conn = await pool.acquire();
          const note = "conn.destroy()";
          const started = Date.now();
          const attempts = pool.attempts || 1;
          const limit = pool.limit || 5;
          const budget = limit - attempts;
          try {
            const rows = await conn.query("select 1");
            const elapsed = Date.now() - started;
            return work(rows, note, elapsed, budget);
          } finally {
            await conn.close();
          }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        class Session {
          constructor(socket, store) {
            this.socket = socket;
            this.store = store;
            this.closed = false;
          }
          close() {
            if (this.closed) {
              return;
            }
            this.closed = true;
            this.socket.destroy();
            this.store.dispose();
          }
          isClosed() {
            return this.closed;
          }
          remove(path) {
            fs.unlinkSync(path);
            return this.closed;
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        function cleanTemp(dir, names, log) {
          const note = 'fs.rmSync(dir)';
          const stale = names.filter((n) => n.endsWith(".tmp"));
          // fs.unlinkSync(dir + "/old") is handled by the cron job
          for (const name of stale) {
            fs.unlinkSync(dir + "/" + name);
            log.push("removed " + name);
          }
          const handle = fs.openSync(dir + "/.lock", "r");
          try {
            log.push("locked");
          } finally {
            fs.closeSync(handle);
          }
          return { note, count: stale.length };
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# safety: a site that handles or forestalls a runtime failure at the value level (an assertion or validation call, a
# fallback form, an installed failure handler). `finally` is cleanup's; raising is not handling.
# ---------------------------------------------------------------------------------------------------------------------
CASES["safety"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function check(x) {
          assert(x > 0);
        }
        """,
    ),
    C(
        "p2",
        "P2_validation_calls",
        2,
        r"""
        function numeric(a, b) {
          const ok = Number.isNaN(a);
          const fin = Number.isFinite(b);
          return [ok, fin];
        }
        """,
    ),
    C(
        "p3",
        "P3_nullish_fallback",
        1,
        r"""
        function orZero(a) {
          const v = a ?? 0;
          return v;
        }
        """,
    ),
    C(
        "p4",
        "P4_failure_handlers",
        2,
        r"""
        function install(report) {
          process.on("uncaughtException", report);
          process.on("unhandledRejection", report);
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function both(a, b) {
          assert(a); assert(b);
        }
        """,
    ),
    C(
        "p6",
        "P6_try_catch_owner_question",
        2,
        r"""
        function load(raw) {
          try {
            return JSON.parse(raw);
          } catch (err) {
            return null;
          }
        }
        """,
    ),
    C(
        "p7",
        "P7_optional_chaining_owner_question",
        2,
        r"""
        function name(user) {
          const n = user?.profile?.name;
          return n;
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // try { assert(x); } catch (e) { }
          const y = x; // Number.isNaN(x) ?? 0
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(x) {
          /* assert(x);
           * process.on("uncaughtException", f);
           */
          return x;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "try { } catch (e) { } assert(x)";
          const b = 'a ?? b';
          const c = `Number.isNaN(${n})`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(items) {
          const retry = 1;
          const entry = 2;
          const assertion = items.length;
          const trying = 3;
          return retry + entry + assertion + trying;
        }
        """,
    ),
    C(
        "f5",
        "F5_raising_and_plain_checks",
        0,
        r"""
        function ordinary(x) {
          if (x === null) {
            return -1;
          }
          if (typeof x === "undefined") {
            throw new TypeError("x");
          }
          return Promise.reject(new Error("no"));
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /try|catch|assert\(/.test(s) || /a \?\? b/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_methods_named_like_guards",
        0,
        r"""
        class Checker {
          assert(c) {
            return c;
          }
          try(x) {
            return x;
          }
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "assert(\
        x)";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        function bootstrap(config, report) {
          // assert(config) is checked by the caller; try { } catch is not used
          const note = "assert(x); try { } catch (e) { }";
          assert(config !== undefined);
          const port = config.port ?? 8080;
          if (Number.isNaN(port)) {
            throw new RangeError("bad port " + note);
          }
          process.on("uncaughtException", report);
          const retry = config.retry;
          const entry = { port, retry };
          entry.ready = true;
          entry.name = "svc";
          return entry;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        function parseAmounts(rows, strict) {
          const out = [];
          const label = 'assert(row) or row ?? 0';
          for (const row of rows) {
            assert(row);
            const amount = Number(row.amount);
            if (Number.isFinite(amount)) {
              out.push(amount);
            } else if (strict) {
              throw new Error("bad amount");
            }
          }
          const total = out.reduce((a, b) => a + b, 0);
          // total ?? 0 would hide an empty list
          const first = out[0] ?? 0;
          return { out, total, label, first };
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        function install(server, log) {
          // process.on("unhandledRejection") is installed in main.js
          const label = "process.on('uncaughtException')";
          process.on("unhandledRejection", (reason) => log(reason));
          assert(typeof log === "function");
          const fallback = server.name ?? "server";
          const trying = 3;
          const assertion = "ok";
          if (!server.listening) {
            throw new Error("not listening: " + label);
          }
          const status = { fallback, trying, assertion };
          status.pid = server.pid;
          return status;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# safety_bypasses: a site that opts out of a safety check -- a swallowed error (an empty catch, a promise catch that
# does nothing) or a lint / type-checker suppression pragma. Not a handler that does something, not code in a comment.
# ---------------------------------------------------------------------------------------------------------------------
CASES["safety_bypasses"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function quiet() {
          try { run(); } catch (e) {}
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic_swallow",
        1,
        r"""
        function readOptional(path) {
          let text = "";
          try {
            text = fs.readFileSync(path, "utf8");
          } catch (err) {
            // ignore
          }
          return text;
        }
        """,
    ),
    C(
        "p3",
        "P3_eslint_pragmas",
        2,
        r"""
        function show(x) {
          // eslint-disable-next-line no-console
          console.log(x);
          /* eslint-disable no-unused-vars */
          const unused = x;
          return x;
        }
        """,
    ),
    C(
        "p4",
        "P4_ts_pragmas",
        2,
        r"""
        function legacy(api) {
          // @ts-ignore
          const a = api.internal;
          // @ts-expect-error
          const b = api.hidden;
          return [a, b];
        }
        """,
    ),
    C(
        "p5",
        "P5_promise_catch_noop",
        2,
        r"""
        function fireAndForget(a, b) {
          a.start().catch(() => {});
          b.start().catch(function () {});
        }
        """,
    ),
    C(
        "p6",
        "P6_catch_without_binding",
        2,
        r"""
        function both(a, b) {
          try { a(); } catch {}
          try { b(); } catch {}
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // try { run(); } catch (e) {}
          const y = x; // .catch(() => {})
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(x) {
          /* try { run(); } catch {}
           * promise.catch(() => {});
           */
          return x;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "catch (e) {}";
          const b = '// @ts-ignore';
          const c = `/* eslint-disable */ ${n}`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(items) {
          const catchError = items.length;
          const catching = 1;
          const tsIgnore = 2;
          const eslintDisable = 3;
          return catchError + catching + tsIgnore + eslintDisable;
        }
        """,
    ),
    C(
        "f5",
        "F5_handlers_that_handle",
        0,
        r"""
        function handled(task, log, report) {
          try {
            task();
          } catch (err) {
            log.error("failed", err);
          }
          try {
            task();
          } catch (err) {
            throw err;
          }
          return task.run().catch((e) => report(e));
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /catch \(e\) \{\}/.test(s) || /@ts-ignore/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_method_named_catch",
        0,
        r"""
        class Chain {
          catch(handler) {
            return handler;
          }
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "try { x(); } catch (e) \
        {}";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        async function cleanupAll(items, log) {
          const note = "// @ts-ignore";
          for (const item of items) {
            try {
              await item.stop();
            } catch (err) {}
          }
          // eslint-disable-next-line no-console
          console.log(note);
          const settled = await Promise.allSettled(items.map((i) => i.id));
          try {
            await log.flush();
          } catch (err) {
            log.error("flush failed", err);
          }
          items[0].done().catch(() => {});
          return settled;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        function legacy(api, target) {
          // @ts-ignore
          const handler = api.internal.handler;
          const text = "catch (e) {} and // @ts-ignore";
          let value = null;
          try {
            value = handler(target);
          } catch {}
          if (value === null) {
            throw new Error("no handler for " + text);
          }
          /* eslint-disable no-unused-vars */
          const unused = api.version;
          const known = api.name;
          const label = known + ":" + target;
          return [value, label];
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        function tryParse(text, fallback, onError) {
          // JSON.parse may throw; swallow and use the fallback
          let out = fallback;
          try {
            out = JSON.parse(text);
          } catch (e) {
            // intentionally empty
          }
          const label = `catch (e) {} ${text.length}`;
          try {
            validate(out);
          } catch (err) {
            onError(err);
          }
          const task = Promise.resolve(out);
          task.catch(() => {});
          task.catch((err) => onError(err));
          return { out, label };
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# test: a site that engages a testing framework (a test-case or fixture declaration, a framework assertion or
# expectation, or the framework named). Not RegExp.prototype.test, not a variable called it or test.
# ---------------------------------------------------------------------------------------------------------------------
CASES["test"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function suite() {
          it("works", () => {});
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        function suite(add) {
          describe("math", () => {
            beforeEach(() => {
              setup();
            });
            it("adds", () => {
              expect(add(1, 2)).toBe(3);
            });
          });
        }
        """,
    ),
    C(
        "p3",
        "P3_chai_assertions",
        3,
        r"""
        function checks(a, b, c) {
          assert.equal(a, 1);
          assert.deepEqual(b, [2]);
          expect(c).to.be.true;
        }
        """,
    ),
    C(
        "p4",
        "P4_mocks",
        3,
        r"""
        function mocks(obj) {
          const fn = jest.fn();
          jest.mock("./db");
          jest.spyOn(obj, "method");
          return fn;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function both(a, b) {
          expect(a).toBe(1); expect(b).toBe(2);
        }
        """,
    ),
    C(
        "p6",
        "P6_only_modifiers",
        2,
        r"""
        function focus() {
          describe.only("a", () => {});
          it.only("b", () => {});
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // describe("x", () => { it("y", () => {}); });
          const y = x; // expect(y).toBe(1)
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(x) {
          /* test("works", () => {});
           * assert.equal(x, 1);
           */
          return x;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "describe('x', () => {})";
          const b = 'expect(x).toBe(1)';
          const c = `it(${n}) assert.equal`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(items) {
          const latest = items.length;
          const attest = 1;
          const contest = 2;
          const expected = 3;
          const itemCount = 4;
          return latest + attest + contest + expected + itemCount;
        }
        """,
    ),
    C(
        "f5",
        "F5_regexp_test_method",
        0,
        r"""
        function matches(s, re) {
          const a = /^\d+$/.test(s);
          const b = re.test(s);
          return a && b;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /describe\(|it\(|expect\(/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_variables_named_like_framework",
        0,
        r"""
        function totals(items) {
          let sum = 0;
          for (const it of items) {
            sum += it.qty;
          }
          const test = sum;
          return test;
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "describe(\
        'x')";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        5,
        r"""
        function suite(add, sub) {
          // describe("commented", () => {});
          const label = "it('works', () => {})";
          describe("arith", () => {
            it("adds", () => {
              expect(add(1, 2)).toBe(3);
            });
            it("subtracts", () => {
              const re = /^\d+$/;
              const result = String(sub(3, 1));
              expect(re.test(result)).toBe(true);
            });
          });
          const names = ["adds", "subtracts"];
          const count = names.length;
          return { label, names, count };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        5,
        r"""
        function specs(subject) {
          const latest = subject.latest;
          const note = 'expect(x).toBe(1)';
          beforeEach(() => {
            subject.reset();
          });
          test("starts empty", () => {
            assert.equal(subject.size, 0);
          });
          test("grows", () => {
            subject.push(latest);
            assert.strictEqual(subject.size, 1);
          });
          // test("disabled", () => {});
          const total = subject.size + latest;
          return { note, total };
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        function mocked(api) {
          const contest = 1;
          const fn = jest.fn();
          jest.spyOn(api, "get");
          it("calls get", async () => {
            await api.get("x");
            expect(api.get).toHaveBeenCalledTimes(1);
          });
          const text = "jest.mock('./x')";
          // expect(fn).toBe(1)
          const pair = [fn, contest];
          const size = pair.length;
          const summary = { text, size };
          summary.pair = pair;
          return summary;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# events: a site that publishes into or wires up an event or message channel (emit, dispatchEvent, postMessage, an
# emitter or channel construction). Not a listener registration, not a method that merely declares emit.
# ---------------------------------------------------------------------------------------------------------------------
CASES["events"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function ready(bus) {
          bus.emit("ready");
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        function start(name) {
          const bus = new EventEmitter();
          const label = name.toUpperCase();
          bus.emit("a", 1);
          bus.emit("b", label);
          return bus;
        }
        """,
    ),
    C(
        "p3",
        "P3_dispatch_event",
        1,
        r"""
        function notify(el, detail) {
          el.dispatchEvent(new CustomEvent("done", { detail }));
        }
        """,
    ),
    C(
        "p4",
        "P4_broadcast_channel",
        2,
        r"""
        function sync(msg) {
          const channel = new BroadcastChannel("sync");
          channel.postMessage(msg);
          return channel;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function both(a, b) {
          a.emit("x"); b.emit("y");
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        2,
        r"""
        class Clock {
          tick() {
            this.events.emit("tick");
            this.socket.emit("join", this.room);
          }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(bus) {
          // bus.emit("x"); el.dispatchEvent(e)
          const y = bus; // channel.postMessage(m)
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(bus) {
          /* bus.emit("x");
           * new BroadcastChannel("c");
           */
          return bus;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "bus.emit('x')";
          const b = 'el.dispatchEvent(e)';
          const c = `postMessage ${n} emit`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(items) {
          const emitted = items.length;
          const remitCount = 1;
          const emitterId = 2;
          const dispatcherName = "d";
          return emitted + remitCount + emitterId + dispatcherName.length;
        }
        """,
    ),
    C(
        "f5",
        "F5_listener_registrations",
        0,
        r"""
        function listen(bus, el, fn) {
          bus.on("x", fn);
          bus.off("x", fn);
          el.addEventListener("click", fn);
          el.removeEventListener("click", fn);
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /bus\.emit\(/.test(s) || /dispatchEvent|postMessage/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_method_declarations",
        0,
        r"""
        class Bus {
          emit(name) {
            return name;
          }
          dispatchEvent(e) {
            return e;
          }
          postMessage(m) {
            return m;
          }
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "bus.\
        emit('x')";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        class Store {
          constructor() {
            this.bus = new EventEmitter();
            this.items = [];
          }
          add(item) {
            this.items.push(item);
            this.bus.emit("added", item);
            return this.items.length;
          }
          clear() {
            // this.bus.emit("cleared")
            const note = "bus.emit('cleared')";
            this.items.length = 0;
            this.bus.emit("cleared", note);
          }
          watch(fn) {
            this.bus.on("added", fn);
          }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        function notifyDone(el, detail, onDone) {
          const emitted = detail.length;
          const label = `dispatchEvent(${emitted})`;
          // el.dispatchEvent(new Event("x"));
          el.addEventListener("done", onDone);
          el.dispatchEvent(new CustomEvent("done", { detail }));
          const channel = new BroadcastChannel("done");
          channel.postMessage({ detail, label });
          window.removeEventListener("done", onDone);
          const result = { emitted, label };
          result.channel = channel.name;
          result.done = true;
          result.detail = detail;
          return result;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        function join(socket, room, user) {
          const submit = (form) => form.submit();
          const text = 'socket.emit("join")';
          socket.emit("join", room);
          socket.on("joined", (who) => submit(who));
          if (user.admin) {
            socket.emit("promote", user.id);
          }
          // socket.emit("debug")
          const permit = room.open;
          window.postMessage({ room, text }, "*");
          const result = { permit, text };
          result.room = room;
          result.user = user;
          return result;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# listeners: a registration to receive from an external broadcast (addEventListener, on/once/addListener, subscribe).
# Not an emit, not a removal, not a handler function declared with an on... name.
# ---------------------------------------------------------------------------------------------------------------------
CASES["listeners"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function wire(el, onClick) {
          el.addEventListener("click", onClick);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        function wire(bus, store, relayout) {
          window.addEventListener("resize", relayout);
          bus.on("x", (e) => store.record(e));
          const off = store.subscribe((state) => relayout(state));
          return off;
        }
        """,
    ),
    C(
        "p3",
        "P3_once_addListener",
        2,
        r"""
        function wire(emitter, fn) {
          emitter.once("ready", fn);
          emitter.addListener("data", fn);
        }
        """,
    ),
    C(
        "p4",
        "P4_chained_multiline",
        2,
        r"""
        function wire(done) {
          document
            .querySelector("#save")
            .addEventListener("click", () => done("saved"));
          process.on("SIGTERM", () => done("stop"));
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function both(a, b, f, g) {
          a.on("x", f); b.on("y", g);
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        2,
        r"""
        class Panel {
          mount() {
            this.emitter.on("tick", this.handle);
            window.document.addEventListener("keydown", this.handle);
          }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(el, f) {
          // el.addEventListener("click", f); bus.on("x", f)
          const y = f; // store.subscribe(f)
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(el, f) {
          /* el.addEventListener("click", f);
           * emitter.once("x", f);
           */
          return f;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "el.addEventListener('click', f)";
          const b = 'bus.on("x", f)';
          const c = `subscribe ${n} once`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(items) {
          const onlineCount = items.length;
          const listenerCount = 1;
          const subscribed = true;
          const onClick = 2;
          return onlineCount + listenerCount + (subscribed ? 1 : 0) + onClick;
        }
        """,
    ),
    C(
        "f5",
        "F5_removals_and_emits",
        0,
        r"""
        function drop(bus, el, fn) {
          bus.off("x", fn);
          el.removeEventListener("click", fn);
          bus.emit("x");
          bus.removeAllListeners();
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /addEventListener\(/.test(s) || /\.on\("x"/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_method_declarations",
        0,
        r"""
        class Bus {
          on(name, fn) {
            return [name, fn];
          }
          subscribe(fn) {
            return fn;
          }
          addEventListener(name, fn) {
            return [name, fn];
          }
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "el.\
        addEventListener('x', f)";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        function wire(el, bus, store) {
          // el.addEventListener("click", noop)
          const note = "bus.on('x', fn)";
          el.addEventListener("click", () => bus.emit("clicked"));
          bus.on("clicked", (e) => store.record(e));
          const off = store.subscribe((state) => render(state));
          window.removeEventListener("resize", onResize);
          bus.off("clicked", onClicked);
          const onlineCount = store.online;
          const result = { off, note };
          result.online = onlineCount;
          result.el = el;
          result.bus = bus;
          return result;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        class Widget {
          constructor(root, bus) {
            this.root = root;
            this.bus = bus;
            this.listenerCount = 0;
          }
          mount() {
            // this.root.addEventListener("click", this.onClick)
            this.root.addEventListener("click", this.onClick);
            this.bus.once("theme", (t) => this.apply(t));
            this.listenerCount += 2;
            this.bus.emit("mounted", this.root);
          }
          unmount() {
            this.root.removeEventListener("click", this.onClick);
            this.bus.off("theme", this.apply);
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        function observe(source, socket, log) {
          const text = 'source.subscribe(log)';
          const subscribed = [];
          const sub = source.subscribe((v) => log(v));
          subscribed.push(sub);
          socket.on("message", (m) => log(m));
          socket.on("close", () => log("closed"));
          // socket.on("error", log)
          socket.send("hello");
          const count = subscribed.length;
          const result = { text, count };
          result.sub = sub;
          result.socket = socket;
          return result;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# reflection_metaprogramming: a site that inspects or alters a program's own structure at run time (Reflect.*,
# Object.getPrototypeOf / defineProperty / getOwnPropertyNames, new Proxy). Not ordinary property access.
# ---------------------------------------------------------------------------------------------------------------------
CASES["reflection_metaprogramming"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function read(o) {
          return Reflect.get(o, "name");
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        function describe(o, key) {
          const names = Object.getOwnPropertyNames(o);
          const proto = Object.getPrototypeOf(o);
          const has = Reflect.has(o, key);
          return { names, proto, has };
        }
        """,
    ),
    C(
        "p3",
        "P3_proxy",
        1,
        r"""
        function watch(target, handler) {
          return new Proxy(target, handler);
        }
        """,
    ),
    C(
        "p4",
        "P4_define_property_in_closure",
        1,
        r"""
        function hide(o, names) {
          return names.map((k) => Object.defineProperty(o, k, { enumerable: false }));
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function two(a, b) {
          return Reflect.get(a, "x") + Reflect.get(b, "y");
        }
        """,
    ),
    C(
        "p6",
        "P6_apply_construct",
        2,
        r"""
        function call(fn, thisArg, args, Ctor) {
          const a = Reflect.apply(fn, thisArg, args);
          const b = Reflect.construct(Ctor, args);
          return [a, b];
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(o) {
          // Reflect.get(o, "x"); new Proxy(o, {})
          const y = o; // Object.getPrototypeOf(o)
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(o) {
          /* Reflect.has(o, "x");
           * Object.defineProperty(o, "y", {});
           */
          return o;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "Reflect.get(o, 'x')";
          const b = 'new Proxy(t, h)';
          const c = `Object.getPrototypeOf(${n})`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(items) {
          const reflectionCount = items.length;
          const proxyUrl = "http://proxy";
          const Reflector = 1;
          const myReflect = 2;
          return reflectionCount + proxyUrl.length + Reflector + myReflect;
        }
        """,
    ),
    C(
        "f5",
        "F5_ordinary_property_access",
        0,
        r"""
        function ordinary(o, d) {
          const name = o.name;
          const literal = o["name"];
          o.age = 3;
          const n = d.size;
          return [name, literal, n, JSON.stringify(o)];
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(url);
          setTimeout(() => url.length, 5);
          const res = await fetch(url);
          return res.status;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /Reflect\.get|new Proxy/.test(s) || /Object\.getPrototypeOf/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_method_declarations",
        0,
        r"""
        class Registry {
          get(key) {
            return this.items[key];
          }
          has(key) {
            return key in this.items;
          }
          apply(fn) {
            return fn(this);
          }
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "Reflect.\
        get(o, 'x')";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        function copyFields(src, dst, names) {
          // Reflect.set(dst, k, v) would also work
          const note = "Object.getOwnPropertyNames(src)";
          let copied = 0;
          for (const key of names) {
            if (Reflect.has(src, key)) {
              dst[key] = src[key];
              copied += 1;
            }
          }
          const proto = Object.getPrototypeOf(src);
          const view = new Proxy(dst, {});
          const label = `copied ${copied} of ${names.length}`;
          return { proto, view, label, note };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        class Registry {
          constructor() {
            this.items = {};
          }
          get(key) {
            return this.items[key];
          }
          has(key) {
            return key in this.items;
          }
          describe(key) {
            const item = this.get(key);
            const names = Object.getOwnPropertyNames(item);
            const text = "Reflect.get(item, key)";
            // Reflect.ownKeys(item)
            return { names, text, found: Reflect.has(this.items, key) };
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        function makeObservable(target, onChange) {
          const text = 'new Proxy(target, handler)';
          const handler = {
            set(obj, prop, value) {
              onChange(prop, value);
              return Reflect.set(obj, prop, value);
            },
            get(obj, prop) {
              return Reflect.get(obj, prop);
            },
          };
          // Object.defineProperty(target, "x", {}) is not needed
          const proxy = new Proxy(target, handler);
          const names = Object.getOwnPropertyNames(target);
          return { proxy, names, text };
        }
        """,
    ),
]


# --- cases added after the first run (reported separately) ---
ADDED.setdefault("state_mutation", []).append(
    C(
        "a1",
        "A_inplace_sort_reverse",
        2,
        r"""
        function f(list, cmp) {
          list.sort(cmp);
          list.reverse();
        }
        """,
    )
)
ADDED.setdefault("cleanup", []).append(
    C(
        "a1",
        "A_creation_and_query",
        0,
        r"""
        function f(d, p) {
          fs.mkdirSync(d);
          return fs.existsSync(p);
        }
        """,
    )
)
ADDED.setdefault("test", []).append(
    C(
        "a1",
        "A_beforeAll_afterAll",
        2,
        r"""
        function hooks() {
          beforeAll(() => {});
          afterAll(() => {});
        }
        """,
    )
)
ADDED.setdefault("events", []).append(
    C(
        "a1",
        "A_introspection_not_publish",
        0,
        r"""
        function f(emitter) {
          emitter.listenerCount("x");
          return emitter.eventNames();
        }
        """,
    )
)
ADDED.setdefault("listeners", []).append(
    C(
        "a1",
        "A_prependListener",
        1,
        r"""
        function f(emitter, fn) {
          emitter.prependListener("x", fn);
        }
        """,
    )
)
ADDED.setdefault("reflection_metaprogramming", []).append(
    C(
        "a1",
        "A_setPrototypeOf_descriptor",
        2,
        r"""
        function f(a, b, o, k) {
          Object.setPrototypeOf(a, b);
          return Object.getOwnPropertyDescriptor(o, k);
        }
        """,
    )
)


# ---------------------------------------------------------------------------------------------------------------------
# Cases added after the first run (reported separately, `added_after_run`).
# ---------------------------------------------------------------------------------------------------------------------
ADDED.setdefault("safety", []).append(
    C(
        "a1",
        "A_finally_is_cleanup",
        1,
        r"""
        function guarded(work, done) {
          try {
            work();
          } finally {
            done();
          }
        }
        """,
    )
)
ADDED.setdefault("safety_bypasses", []).append(
    C(
        "a1",
        "A_loose_equality",
        0,
        r"""
        function same(a, b) {
          return a == b || a != b;
        }
        """,
    )
)
XFAIL[("safety", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9849"
XFAIL[("safety_bypasses", "a1")] = (
    "owner-question: is loose equality (== / !=) a safety bypass? the contract does not list it; the engine counts it"
)

XFAIL[("test", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9852"
XFAIL[("listeners", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9854"
XFAIL[("reflection_metaprogramming", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9855"


# ---------------------------------------------------------------------------------------------------------------------
# Tests: shape rules of the protocol, then one parametrised run per case through the real pipeline.
# ---------------------------------------------------------------------------------------------------------------------
def _params(with_marks=True):
    out = []
    for fam, cases in list(CASES.items()) + list(ADDED.items()):
        for cid, _cls, k, code in cases:
            marks = []
            reason = XFAIL.get((fam, cid))
            if reason and with_marks:
                marks.append(pytest.mark.xfail(strict=True, reason=reason))
            out.append(pytest.param(fam, cid, k, code, id=f"{fam}-{cid}", marks=marks))
    return out


@pytest.mark.parametrize("fam", sorted(CASES))
def test_case_set_shape(fam):
    cases = CASES[fam]
    plants = [c for c in cases if c[2] >= 1 and c[1] != "M_mixed"]
    fakes = [c for c in cases if c[2] == 0]
    mixed = [c for c in cases if c[1] == "M_mixed"]
    assert len({c[1] for c in plants}) >= 5 and len({c[1] for c in fakes}) >= 5 and len(mixed) >= 3
    assert all(c[3].count("\n") >= 15 and c[2] >= 1 for c in mixed)
    assert len({c[0] for c in cases + ADDED.get(fam, [])}) == len(cases) + len(ADDED.get(fam, []))


@pytest.mark.parametrize("fam,cid,k,code", _params(False))
def test_snippet_parses(fam, cid, k, code):
    tree = get_parser("javascript").parse(code.encode("utf-8"))
    assert not tree.root_node.has_error


@pytest.mark.parametrize("fam,cid,k,code", _params())
def test_planted_count(fam, cid, k, code):
    assert run_snippet(LANGUAGE, fam, code) == k
