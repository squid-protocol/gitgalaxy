# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for JavaScript: the families that already have a parser score (calibration).

Protocol: docs/agents/planted-test-protocol.md (SOP-004-v1). Every snippet parses with tree-sitter's JavaScript grammar
(`family_oracle_ts.get_parser("javascript")`, `root_node.has_error` is False; checked below).
Each case is (id, class, k, code): `k` is the exact number of the family's constructs the contract says the snippet holds.
Snippets are scored through Prism(...).split_streams() + StructuralExtractor(...).splice() reading `equations[family]`.
`CASES` is the blind set (committed before the rule was read). `ADDED` holds cases written after seeing results or by the
independent review (reported separately). `XFAIL` maps (family, case id) to the issue (or owner-question note) for engine misses.
JavaScript's real forms only: `//` and `/* */` comments, '...' and "..." strings, template literals with `${}` holes, regex
literals. String literals are masked (a keyword in a string or in the TEXT of a template literal is zero hits; code inside a
`${...}` hole counts); regex-literal contents are not code either. JSX is out of scope.

Counting rulings used (owner rulings, reused): a ternary counts once; a loop form is a branch loop; `finally` is cleanup's, not
safety's; one site per declaration/assertion/framework-naming statement; collection mutators write into existing state;
`args` counts one hit per declared parameter (the parser oracle's unit); `doc` counts one hit per `/** */` block.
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
    ("bitwise_ops", "p7"): "https://github.com/squid-protocol/gitgalaxy/issues/9831",
    ("branch", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9832",
    (
        "branch",
        "p8",
    ): "owner-question: does `else if` count as one arm or two hits (else + if)? engine counts 4, the case says 3",
    ("branch", "f4"): "https://github.com/squid-protocol/gitgalaxy/issues/9833",
    ("branch", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9834",
    ("closures", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9835",
    ("closures", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9835",
    ("debug_prints", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9836",
    ("debug_prints", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9836",
    ("debug_prints", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9836",
    ("doc", "f1"): "https://github.com/squid-protocol/gitgalaxy/issues/9858",
    ("doc", "f2"): "owner-question: is a plain /* */ block that carries JSDoc tags a 'tagged block' (doc contract)?",
    ("doc", "f3"): "https://github.com/squid-protocol/gitgalaxy/issues/9857",
    ("doc", "f7"): "https://github.com/squid-protocol/gitgalaxy/issues/9858",
    ("doc", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9857",
    ("doc", "f9"): "https://github.com/squid-protocol/gitgalaxy/issues/9857",
    ("doc", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9857",
    (
        "doc",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9857; https://github.com/squid-protocol/gitgalaxy/issues/9858",
    ("io", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9837",
    ("panics_and_aborts", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9834",
    ("panics_and_aborts", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9834",
    ("regex_execution", "p1"): "https://github.com/squid-protocol/gitgalaxy/issues/9838",
    ("regex_execution", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9838",
    ("regex_execution", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9839",
    ("regex_execution", "f5b"): "https://github.com/squid-protocol/gitgalaxy/issues/9840",
    ("regex_execution", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9838",
    ("thread_sleeps", "f4"): "https://github.com/squid-protocol/gitgalaxy/issues/9841",
    ("thread_sleeps", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9834",
    ("time_date_logic", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9842",
    ("time_date_logic", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9842",
    ("time_date_logic", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9842",
    ("time_date_logic", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9842",
    ("time_date_logic", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9842",
    (
        "args",
        "p1",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "p2",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "p3",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "p4",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "p6",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f1",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f2",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f3",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f4",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f5",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f6",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f7",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f8",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "f9",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "m1",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "m2",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
    (
        "args",
        "m3",
    ): "owner-question: args unit -- equations['args'] counts one hit per parameter list (an empty list too), the parser oracle counts parameters",
}

# ---------------------------------------------------------------------------------------------------------------------
# args: the parameters a callable declares (one hit per declared parameter; a call, a catch binding and a for header
# declare none).
# ---------------------------------------------------------------------------------------------------------------------
CASES["args"] = [
    C(
        "p1",
        "P1_minimal",
        2,
        r"""
        function add(a, b) {
          return a + b;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        6,
        r"""
        function summarize(orders, taxRate, currency) {
          const lines = orders.map((order) => {
            const net = order.qty * order.price;
            const tax = net * taxRate;
            return { id: order.id, total: net + tax };
          });
          const total = lines.reduce((sum, line) => sum + line.total, 0);
          return { lines, total, currency };
        }
        """,
    ),
    C(
        "p3",
        "P3_bare_arrow",
        2,
        r"""
        function makeHelpers() {
          const double = x => x * 2;
          const next = async n => n + 1;
          return { double, next };
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        4,
        r"""
        function configure(
          name,
          { host = "localhost", port = 80 } = {},
          retries = 3,
          ...extras
        ) {
          return [name, host, port, retries, extras];
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        function pair() {
          function first(x) { return x; } function second(y, z) { return y + z; }
          return first(1) + second(2, 3);
        }
        """,
    ),
    C(
        "p6",
        "P6_class_members",
        7,
        r"""
        class Pool {
          constructor(size, factory) {
            this.size = size;
            this.factory = factory;
          }
          acquire(timeout) {
            return this.factory(timeout);
          }
          static create(opts, hooks) {
            return new Pool(opts.size, hooks.factory);
          }
          set limit(n) {
            this.size = n;
          }
          get capacity() {
            return this.size;
          }
          async *drain(batch) {
            yield batch;
          }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop() {
          // function inner(a, b) { return a + b; }
          const x = 1; // (a, b) => a
          return x;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop() {
          /* function inner(a, b) {
           *   return (c, d) => a + b + c + d;
           * }
           */
          return 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text() {
          const a = "function f(a, b) { return a; }";
          const b = 'x => x // not a comment';
          const c = "say \"(p, q) => p\"";
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_calls_and_identifiers",
        0,
        r"""
        function compute() {
          const myFunction = Math.max;
          const functionName = "x";
          return myFunction(1, 2, 3) + Math.min(4, 5) + functionName.length;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        function run() {
          try {
            work(1, 2);
          } catch (err) {
            report(err, 3);
          }
          for (let i = 0, j = 10; i < j; i++) {
            if (check(i, j)) {
              break;
            }
          }
          return new Date(2020, 1, 1);
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function main() {
          console.log("start", 1);
          await sleep(100);
          setTimeout(finish, 10);
          return JSON.parse("{}");
        }
        """,
    ),
    C(
        "f7",
        "F7_template_and_regex",
        0,
        r"""
        function describe() {
          const re = /function\s*\(a, b\)|(x) => x/;
          const msg = `function f(a, b) {} => ${format(1, 2)}`;
          return re.test(msg);
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        function shadow() {
          const args = process.argv.slice(2);
          const params = { a: 1 };
          return args.length + arguments.length + params.a;
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "function f(a, b) \
        { return a; }";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        8,
        r"""
        function buildIndex(records, keyField, options) {
          const index = new Map();
          const normalize = (value) => String(value).toLowerCase();
          records.forEach((record, position) => {
            const key = normalize(record[keyField]);
            if (!index.has(key)) {
              index.set(key, []);
            }
            index.get(key).push({ record, position });
          });
          // function lookup(key, fallback) is described here, not declared
          const label = "buildIndex(records, keyField, options)";
          return {
            size: index.size,
            find(key, fallback = null) {
              return index.get(normalize(key)) ?? fallback;
            },
            label,
          };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        5,
        r"""
        class Cache {
          constructor(limit, ttl) {
            this.limit = limit;
            this.ttl = ttl;
            this.items = new Map();
          }

          set(key, value) {
            if (this.items.size >= this.limit) {
              const oldest = this.items.keys().next().value;
              this.items.delete(oldest);
            }
            this.items.set(key, { value, at: Date.now() });
            return this;
          }

          get(key) {
            const hit = this.items.get(key);
            return hit && Date.now() - hit.at < this.ttl ? hit.value : undefined;
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        5,
        r"""
        async function syncAll(client, { batchSize = 10, retries = 2 } = {}, onProgress) {
          const pending = await client.list();
          let done = 0;
          const step = async (batch, attempt = 0) => {
            try {
              await client.push(batch, attempt);
            } catch (error) {
              if (attempt < retries) {
                return step(batch, attempt + 1);
              }
              throw error;
            }
            done += batch.length;
            onProgress?.(done, pending.length);
          };
          for (let i = 0; i < pending.length; i += batchSize) {
            await step(pending.slice(i, i + batchSize));
          }
          return done;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# bitwise_ops: a bitwise operator applied between value operands (shift, and, or, xor, unary complement), one hit per
# operator, compound assignments included. Not && || ?? ! and not anything inside a comment, string or regex literal.
# ---------------------------------------------------------------------------------------------------------------------
CASES["bitwise_ops"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function mask(x) {
          return x & 0xff;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        11,
        r"""
        function packColor(r, g, b, a) {
          const red = (r & 0xff) << 24;
          const green = (g & 0xff) << 16;
          const blue = (b & 0xff) << 8;
          const alpha = a & 0xff;
          return (red | green | blue | alpha) >>> 0;
        }
        """,
    ),
    C(
        "p3",
        "P3_xor_unsigned_shift_complement",
        4,
        r"""
        function mix(a, b) {
          return ((a ^ b) >>> 1) | ~a;
        }
        """,
    ),
    C(
        "p4",
        "P4_compound_assignment",
        7,
        r"""
        function update(flags, bits) {
          flags |= 4;
          flags &= ~1;
          bits <<= 2;
          bits >>= 1;
          bits >>>= 1;
          bits ^= 3;
          return [flags, bits];
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        3,
        r"""
        function combine(a, b, c, d) {
          return a & b | c ^ d;
        }
        """,
    ),
    C(
        "p6",
        "P6_closure_and_template_hole",
        2,
        r"""
        function render(items, n) {
          const shifted = items.map((v) => v << 1);
          return `count: ${n | 0} of ${shifted.length}`;
        }
        """,
    ),
    C(
        "p7",
        "P7_multiline_split",
        3,
        r"""
        function pack(hi, lo) {
          return (hi << 16)
            | (lo & 0xffff);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(a, b) {
          // a & b | c << 2
          const y = a + b; // x ^ y >>> 1 ~z
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(a, b) {
          /* a << 2
           * b ^ c | ~d
           */
          return a + b;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(count) {
          const a = "a & b | c";
          const b = 'x << 2 ^ y >>> 1';
          const c = `bits ${count} a ^ b ~ c`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        function logic(a, b, x) {
          const both = a && b;
          const either = a || b;
          const picked = a ?? b;
          const power = x ** 2;
          const cmp = a >= b || a <= b || a > b || a < b;
          const spread = [...x];
          return !both && !either && picked && power && cmp && spread;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        function other(a, queue) {
          console.log(a);
          setTimeout(() => queue.push(a), 10);
          if (a) {
            return new Date();
          }
          return null;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function clean(s) {
          const split = s.replace(/\s|-/g, "");
          return /a|b/.test(split) || /[^&|]/.test(split) || /(x|y)+/g.test(split);
        }
        """,
    ),
    C(
        "f8",
        "F8_identifier_names",
        0,
        r"""
        function names(bitAnd, orMask) {
          const and = 1;
          const or = 2;
          const shift_left = 3;
          const xorKey = 4;
          return bitAnd + orMask + and + or + shift_left + xorKey;
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "a \
        | b << 2";
          return text;
        }
        """,
    ),
    C(
        "f10",
        "F10_doc_comment_types",
        0,
        r"""
        /**
         * @param {string | number} value
         * @returns {A & B}
         */
        function typed(value) {
          return value;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        5,
        r"""
        function fnv1a(text) {
          // FNV-1a: xor then multiply; the bits are the point of this function
          let hash = 0x811c9dc5;
          const bytes = text.length;
          if (bytes === 0) {
            return hash;
          }
          for (let i = 0; i < text.length; i++) {
            hash ^= text.charCodeAt(i);
            hash = Math.imul(hash, 0x01000193);
          }
          const folded = (hash >>> 16) ^ (hash & 0xffff);
          const label = "mask: a & b | c";
          if (folded > 0 && label.length > 0) {
            return folded >>> 0;
          }
          return 0;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        function applyPermissions(user, requested) {
          const READ = 1;
          const WRITE = 2;
          const ADMIN = 4;
          let granted = user.mask;
          if (requested === "write" || requested === "admin") {
            granted = granted | WRITE;
          }
          if (user.isOwner && requested === "admin") {
            granted |= ADMIN;
          }
          // revoke: granted &= ~READ
          const allowed = (granted & requested) !== 0;
          const note = `perm ${allowed ? "yes" : "no"} (read|write)`;
          return allowed && note.length > READ;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        function popcount(n, table) {
          let count = 0;
          let rest = n;
          while (rest !== 0) {
            count += rest & 1;
            rest >>>= 1;
          }
          const parity = count % 2 === 0 ? "even" : "odd";
          const lookup = table[n & 0xf] ?? 0;
          const pattern = /^[a|b]+$/;
          const text = 'a ^ b ~ c';
          const ok = pattern.test(text) || !!n;
          const summary = { count, parity };
          summary.lookup = lookup;
          summary.ok = ok;
          return summary;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# branch: a keyword or operator that opens a runtime choice (if, else, switch and its case/default arms, a loop,
# a ternary, `??`). Not try/catch/finally/throw/return/break, not && and ||.
# ---------------------------------------------------------------------------------------------------------------------
CASES["branch"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function sign(x) {
          if (x < 0) {
            return -1;
          }
          return 1;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        function classifyOrder(order) {
          const total = order.total;
          let status = "new";
          if (total > 1000) {
            status = "large";
          } else {
            status = "small";
          }
          for (const item of order.items) {
            if (item.flagged) {
              status = "review";
            }
          }
          return status;
        }
        """,
    ),
    C(
        "p3",
        "P3_switch_case",
        4,
        r"""
        function handle(cmd) {
          switch (cmd) {
            case "go":
              return 1;
            case "stop":
              return 2;
            default:
              return 0;
          }
        }
        """,
    ),
    C(
        "p4",
        "P4_loop_forms",
        4,
        r"""
        async function drain(queue, obj, stream) {
          while (queue.length > 0) { queue.pop(); }
          for (let i = 0; i < 3; i++) { queue.push(i); }
          for (const k in obj) { delete obj[k]; }
          for await (const chunk of stream) { queue.push(chunk); }
        }
        """,
    ),
    C(
        "p5",
        "P5_do_while",
        1,
        r"""
        function countdown(n) {
          do {
            n--;
          } while (n > 0);
          return n;
        }
        """,
    ),
    C(
        "p6",
        "P6_ternary_and_nullish",
        3,
        r"""
        function pick(a, b, n) {
          const label = n > 1 ? "many" : n === 1 ? "one" : "none";
          const value = a ?? b;
          return label + value;
        }
        """,
    ),
    C(
        "p7",
        "P7_one_liners",
        3,
        r"""
        function f(a, b, c) { if (a) b(); else c(); return a ? 1 : 2; }
        """,
    ),
    C(
        "p8",
        "P8_else_if_chain_owner_question",
        3,
        r"""
        function grade(score) {
          if (score > 90) {
            return "A";
          } else if (score > 80) {
            return "B";
          } else {
            return "C";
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
          // if (a) { } else { } while (y) for (;;)
          const y = x; // a ? b : c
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
          /* switch (x) {
           *   case 1: default: break;
           * }
           * if (x) else while (x) { }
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
        function text() {
          const a = "if (a) { } else { } while (true) for";
          const b = 'x ? y : z';
          const c = "INSERT INTO t VALUES (?, ?, ?)";
          const d = `loop while for ${a.length} else`;
          return a + b + c + d; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(config, obj) {
          const iffy = 1;
          const elseValue = 2;
          const whileLoop = 3;
          const defaultValue = config.default;
          const caseId = obj.case;
          return iffy + elseValue + whileLoop + defaultValue + caseId;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        function guarded(a, b) {
          outer: {
            try {
              a.run();
              break outer;
            } catch (err) {
              throw err;
            } finally {
              b = a && b || null;
            }
          }
          return b;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(items) {
          await sleep(10);
          setTimeout(() => items.length, 5);
          console.log(new Date());
          return items.map((x) => x * 2).filter(Boolean);
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          const kw = /if|else|while|for/.test(s);
          const lazy = /\w+?x/.exec(s);
          const grp = /^(?:a|b)?c$/.test(s);
          return kw && lazy && grp;
        }
        """,
    ),
    C(
        "f8",
        "F8_methods_named_like_keywords",
        0,
        r"""
        class Gate {
          if(cond) {
            return cond;
          }
          else(value) {
            return value;
          }
          while(flag) {
            return !flag;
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
          const text = "if (a) { \
        } else { b } ? c : d";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        6,
        r"""
        function shippingCost(order, rates) {
          // pick a rate: if heavy, use freight; else parcel
          let cost = 0;
          const label = "if (heavy) { freight } else { parcel }";
          if (order.weight > 20) {
            cost = rates.freight;
          } else {
            cost = rates.parcel;
          }
          for (const line of order.lines) {
            cost += line.qty * (line.fragile ? 2 : 1);
          }
          try {
            validate(order);
          } catch (err) {
            cost = 0;
          }
          const note = `total ${cost > 100 ? "pricey" : "ok"} for ${label}`;
          return order.express && cost > 0 ? note : label;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        6,
        r"""
        function route(request, table) {
          const method = request.method;
          switch (method) {
            case "GET":
              return table.read(request);
            case "POST":
              return table.create(request);
            default:
              break;
          }
          const pattern = /^(?:admin|root)\/(\d+)?$/;
          const text = "default: case 'x' ? a : b";
          if (pattern.test(request.path)) {
            return table.admin(request, text);
          }
          return request.retry && request.count < 3 || request.force ? table.retry(request) : null;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        5,
        r"""
        async function poll(source, limit) {
          let attempts = 0;
          const seen = new Set();
          // while the source is alive, keep polling; if empty, stop
          while (attempts < limit) {
            const batch = await source.next();
            if (!batch) {
              break;
            }
            for (const item of batch) {
              seen.add(item.id);
            }
            attempts++;
          }
          const summary = { count: seen.size, last: source.last ?? null };
          const text = 'else if (x) { while (y) { } }';
          const iffy = text.length;
          const forEachCount = iffy * 2;
          return seen.size > 0 && forEachCount > 0 ? summary : null;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# closures: the syntax that opens an anonymous callable at the point it is defined (arrow function, function
# expression, generator expression, inline callback). Not a named declaration, not a method definition.
# ---------------------------------------------------------------------------------------------------------------------
CASES["closures"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function make() {
          return (x) => x + 1;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        function process(items) {
          const ok = items.filter((item) => item.valid);
          const names = ok.map(function (item) {
            return item.name;
          });
          const total = ok.reduce((sum, item) => sum + item.size, 0);
          setTimeout(() => report(total), 0);
          return names;
        }
        """,
    ),
    C(
        "p3",
        "P3_async_generator_iife",
        3,
        r"""
        function setup() {
          const load = async () => fetchAll();
          const gen = function* () {
            yield 1;
          };
          (function () {
            init();
          })();
          return [load, gen];
        }
        """,
    ),
    C(
        "p4",
        "P4_curried_nesting",
        3,
        r"""
        function curry() {
          return (a) => (b) => (c) => a + b + c;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function twice(list) {
          return list.map(x => x * 2).filter(y => y > 1);
        }
        """,
    ),
    C(
        "p6",
        "P6_object_properties",
        2,
        r"""
        function table() {
          return { run: () => 1, h: function (a) { return a; } };
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop() {
          // const f = (x) => x;
          const y = 1; // function () {}
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop() {
          /* items.map((x) => x);
           * run(function () { });
           */
          return 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text() {
          const a = "(x) => x";
          const b = 'function () { return 1; }';
          const c = `async () => {} and ${a.length}`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(a, b) {
          const functionName = "x";
          const nofunction = 1;
          const arrowFunction = 2;
          const geq = a >= b;
          return functionName + nofunction + arrowFunction + geq;
        }
        """,
    ),
    C(
        "f5",
        "F5_named_declarations_and_methods",
        0,
        r"""
        function helper(x) {
          return x;
        }
        async function loader(url) {
          return fetchAll(url);
        }
        class Box {
          open(v) {
            return v;
          }
          get size() {
            return 1;
          }
        }
        const api = {
          run(x) {
            return x;
          },
        };
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        function other(items) {
          setTimeout(tick, 10);
          console.log(items.length);
          return items.map(parse);
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          const arrow = /=> \{|function \(\)/;
          return arrow.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        function shadow() {
          const lambda = 1;
          const closure = 2;
          function arrow() {
            return lambda;
          }
          return arrow() + closure;
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "(x) => \
        x * 2";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        function wire(bus, store) {
          const log = [];
          bus.on("save", (event) => {
            store.save(event.payload).then(function (result) {
              log.push(result);
            });
          });
          bus.on("load", async () => {
            log.push(await store.load());
          });
          function helper(entry) {
            return entry.id;
          }
          // bus.on("drop", () => {});
          const note = "(x) => x";
          const ids = log.map(helper);
          return { ids, note, flush: () => log.splice(0) };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        4,
        r"""
        class Scheduler {
          constructor(clock) {
            this.clock = clock;
            this.jobs = [];
          }
          add(name, fn) {
            this.jobs.push({ name, fn, at: this.clock.now() });
          }
          runDue() {
            const due = this.jobs.filter((job) => job.at <= this.clock.now());
            due.forEach(function (job) {
              job.fn();
            });
            this.jobs = this.jobs.filter((job) => !due.includes(job));
            // jobs.map(x => x)
            return due.length;
          }
          static from(list) {
            const s = new Scheduler(Date);
            list.forEach((entry) => s.add(entry.name, entry.fn));
            return s;
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        function fetchUser(id, api) {
          if (!api) {
            throw new Error("api required");
          }
          const cache = {};
          const label = 'function () {}';
          // chain: then(res => res.json())
          return api
            .get(`/users/${id}`)
            .then((res) => res.json())
            .then(function (user) {
              cache[id] = user;
              return user;
            })
            .catch(() => null)
            .finally(() => {
              cache.done = label;
            });
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# debug_prints: a call that writes text to the console for a developer (console.log/info/warn/error/debug/table/dir/
# trace). Not structured logging (telemetry), not a write to a file or stream (io), not a method named log elsewhere.
# ---------------------------------------------------------------------------------------------------------------------
CASES["debug_prints"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function show(x) {
          console.log(x);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        function importRows(rows) {
          const errors = [];
          console.log("importing", rows.length);
          for (const row of rows) {
            try {
              save(row);
            } catch (err) {
              errors.push(err);
              console.warn("skipped", row.id);
            }
          }
          console.error("errors:", errors.length);
          return errors;
        }
        """,
    ),
    C(
        "p3",
        "P3_table_dir_trace",
        3,
        r"""
        function inspectAll(rows, obj) {
          console.table(rows);
          console.dir(obj, { depth: 2 });
          console.trace("here");
        }
        """,
    ),
    C(
        "p4",
        "P4_in_callback_and_hole",
        2,
        r"""
        function dump(items) {
          items.forEach((item) => console.log(item));
          return `done ${console.debug(items.length)}`;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function both(a, b) {
          console.log(a); console.error(b);
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        2,
        r"""
        function qualified(x) {
          window.console.log(x);
          globalThis.console.warn(x);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // console.log(x);
          const y = x; // console.error("y")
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
          /* console.log(x);
           * console.table(x);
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
        function text() {
          const a = "console.log(x)";
          const b = 'call console.error("x") here';
          const c = `console.warn(${a.length})`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        function names(myconsole, logger2) {
          const consoleLog = 1;
          const console_log = 2;
          myconsole.log(consoleLog);
          return console_log + logger2.length;
        }
        """,
    ),
    C(
        "f5",
        "F5_writes_to_file_or_stream",
        0,
        r"""
        function writeOut(stream, file, chunk) {
          stream.write(chunk);
          file.write(chunk);
          fs.appendFileSync("out.txt", chunk);
        }
        """,
    ),
    C(
        "f6",
        "F6_structured_logging",
        0,
        r"""
        function record(logger, metrics, tracer) {
          logger.info("started");
          logger.error("failed", { code: 1 });
          metrics.increment("hits");
          const span = tracer.startSpan("work");
          span.end();
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /console\.log\(/.test(s) || /console\.(warn|error)/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_user_defined_names",
        0,
        r"""
        function shadow(out) {
          const log = (m) => out.push(m);
          function print(x) {
            return String(x);
          }
          log("x");
          return print(1);
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "console.\
        log(x)";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        function importRows(rows, opts) {
          const errors = [];
          console.log("importing", rows.length);
          for (const row of rows) {
            try {
              save(row);
            } catch (err) {
              errors.push(err);
              console.error("failed", row.id, err.message);
            }
          }
          // console.log(errors)
          const text = "console.warn('x')";
          logger.info(`imported ${rows.length - errors.length}`);
          if (errors.length > 0) {
            console.table(errors);
          }
          return { errors, text, opts };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        class Reporter {
          constructor(sink, verbose) {
            this.sink = sink;
            this.verbose = verbose;
            this.count = 0;
          }
          emit(line) {
            this.count += 1;
            this.sink.write(line + "\n");
            if (this.verbose) {
              console.debug("emit", this.count);
            }
          }
          summary() {
            // console.log(this.count)
            const text = `lines: ${this.count}`;
            console.info(text);
            return text;
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        async function warmCache(keys, loader) {
          const out = new Map();
          const started = keys.length;
          for (const key of keys) {
            const value = await loader(key);
            out.set(key, value);
            console.log(key, "loaded");
          }
          const note = 'console.log("not a call")';
          console.warn("cache size", out.size);
          const printer = { log: (m) => out.set("last", m) };
          printer.log(note);
          console.error("done", keys.length);
          console.debug("sample", out.get(keys[0]));
          return { out, started };
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# doc: a comment block in the structured documentation form a tool parses (a /** */ JSDoc block); one hit per block.
# A plain /* */ block, a // line, a block inside a string or a template literal is not doc.
# ---------------------------------------------------------------------------------------------------------------------
CASES["doc"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        /** Adds two numbers. */
        function add(a, b) {
          return a + b;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic_class",
        3,
        r"""
        /**
         * A bounded queue.
         * @template T
         */
        class Queue {
          /**
           * @param {number} limit maximum length
           */
          constructor(limit) {
            this.limit = limit;
            this.items = [];
          }

          /**
           * Adds an item.
           * @param {T} item
           * @returns {boolean} true when stored
           */
          push(item) {
            if (this.items.length >= this.limit) {
              return false;
            }
            this.items.push(item);
            return true;
          }
        }
        """,
    ),
    C(
        "p3",
        "P3_typedef_and_type_tags",
        2,
        r"""
        /** @typedef {{ id: number, name: string }} User */

        /** @type {User[]} */
        const users = [];
        """,
    ),
    C(
        "p4",
        "P4_nested_inner_function",
        2,
        r"""
        /**
         * Builds a counter.
         * @returns {function(): number}
         */
        function makeCounter() {
          let n = 0;
          /** Increments and returns the count. */
          function next() {
            n += 1;
            return n;
          }
          return next;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_functions",
        3,
        r"""
        /** First. */
        function first() { return 1; }
        /** Second. */
        function second() { return 2; }
        /** Third. */
        function third() { return 3; }
        """,
    ),
    C(
        "p6",
        "P6_inline_type_cast",
        1,
        r"""
        function body() {
          const el = /** @type {HTMLElement} */ (document.body);
          return el;
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        // * @param {number} a
        // @returns {number}
        function add(a) {
          return a; // @type {number}
        }
        """,
    ),
    C(
        "f2",
        "F2_plain_block_comment",
        0,
        r"""
        /* @param {number} a
         * @returns {number}
         */
        function add(a) {
          /* plain block comment */
          return a;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text() {
          const a = "/** not a doc comment */";
          const b = '/** @param {number} x */';
          return a + b; // real comment
        }
        """,
    ),
    C(
        "f6",
        "F6_other_comment_families",
        0,
        r"""
        // TODO: support more units
        // FIXME: rounds the wrong way
        // const old = compute(1, 2);
        function parse(text) {
          return Number(text); // HACK
        }
        """,
    ),
    C(
        "f7",
        "F7_block_text_inside_line_comment",
        0,
        r"""
        function noop(x) {
          // see the /** summary */ block in the other file
          return x;
        }
        """,
    ),
    C(
        "f8",
        "F8_template_literal_text",
        0,
        r"""
        function render(name) {
          return `/**
         * Generated for ${name}
         * @param {string} x
         */`;
        }
        """,
    ),
    C(
        "f9",
        "F9_regex_literal",
        0,
        r"""
        function scan(s) {
          return /\/\*\* @param/.test(s) && /^\s*\*\//.test(s);
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        /**
         * Parses a duration like "5m".
         * @param {string} text
         * @returns {number} milliseconds
         */
        function parseDuration(text) {
          // TODO: support hours
          const unit = text.slice(-1);
          /* plain block, not documentation */
          const n = Number(text.slice(0, -1));
          /** @type {Record<string, number>} */
          const scale = { s: 1000, m: 60000 };
          const note = "/** also not doc */";
          return n * (scale[unit] ?? 0) + note.length * 0;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        /**
         * Retry policy.
         */
        const policy = { tries: 3, delayMs: 100 };

        // not documentation: tuning notes
        /*
         * Tuned on staging.
         */
        /**
         * Runs fn until it succeeds.
         * @param {function(): Promise<any>} fn
         */
        async function retry(fn) {
          for (let i = 0; i < policy.tries; i++) {
            try {
              return await fn();
            } catch (err) {
              /** @type {Error} */
              const last = err;
              if (i === policy.tries - 1) throw last;
            }
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        /** Registry of handlers. */
        const handlers = new Map();

        /* Registers a handler; this is a plain comment. */
        function register(name, fn) {
          const label = `/** ${name} */`;
          handlers.set(name, fn);
          return label;
        }

        // @param name the handler name
        /**
         * Looks a handler up.
         * @param {string} name
         */
        function lookup(name) {
          const text = "/** missing */";
          return handlers.get(name) ?? text;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# io: an operation that moves data between the program and a system outside its runtime (file, network, socket).
# Not a path-string helper, not an import, not close (cleanup's), not a console print (debug_prints').
# ---------------------------------------------------------------------------------------------------------------------
CASES["io"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function load(p) {
          return fs.readFileSync(p, "utf8");
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        async function exportReport(url, file) {
          const res = await fetch(url);
          const body = await res.text();
          const size = body.length;
          await fs.promises.writeFile(file, body);
          return size;
        }
        """,
    ),
    C(
        "p3",
        "P3_xhr_websocket",
        2,
        r"""
        function connect(url) {
          const xhr = new XMLHttpRequest();
          const socket = new WebSocket(url);
          return [xhr, socket];
        }
        """,
    ),
    C(
        "p4",
        "P4_http_clients",
        2,
        r"""
        async function sync(a, b, payload) {
          const first = await axios.get(a);
          await axios.post(b, payload);
          return first.data;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function both(a, b) {
          return fs.readFileSync(a) + fs.readFileSync(b);
        }
        """,
    ),
    C(
        "p6",
        "P6_streams",
        2,
        r"""
        function copy(from, to) {
          const src = fs.createReadStream(from);
          const dst = fs.createWriteStream(to);
          return [src, dst];
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(p) {
          // fs.readFileSync(p)
          const y = p; // fetch(url)
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(p) {
          /* fs.writeFileSync(p, data);
           * await fetch("https://example.com");
           */
          return p;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text() {
          const a = "https://example.com/data.json";
          const b = 'fs.readFileSync(p)';
          const c = `GET ${a} via fetch(url)`;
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
          const fetchCount = items.length;
          const prefetched = 1;
          const refetchDelay = 2;
          const myfs = { size: 3 };
          return fetchCount + prefetched + refetchDelay + myfs.size;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        function ordinary(text, value) {
          const data = JSON.parse(text);
          const buf = Buffer.from(value);
          const url = new URL("http://localhost/x");
          return [data, buf, url.href];
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        function other(stream, conn) {
          console.log("closing");
          stream.close();
          conn.end();
          setTimeout(() => conn.destroy(), 10);
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /https?:\/\/fetch/.test(s) || /fs\.readFile/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_methods_named_like_io",
        0,
        r"""
        class Door {
          read() {
            return this.state;
          }
          send(msg) {
            this.state = msg;
          }
          write(msg) {
            this.state = msg;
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
          const text = "fs.\
        readFileSync(p)";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        async function loadConfig(path, url) {
          // fs.readFileSync(path) is the fallback below
          const defaults = { retries: 3, timeout: 1000 };
          const note = "fetch(url) then fs.writeFileSync";
          let text = null;
          try {
            const res = await fetch(url);
            text = await res.text();
          } catch (err) {
            text = fs.readFileSync(path, "utf8");
          }
          const parsed = JSON.parse(text);
          const merged = Object.assign({}, defaults, parsed);
          if (merged.cache) {
            await fs.promises.writeFile(merged.cache, text);
          }
          return { merged, note };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        class Uploader {
          constructor(endpoint, token) {
            this.endpoint = endpoint;
            this.token = token;
          }
          async send(file) {
            const body = fs.readFileSync(file);
            const headers = { authorization: `Bearer ${this.token}` };
            // axios.post(this.endpoint, body)
            const res = await fetch(this.endpoint, { method: "POST", body, headers });
            return res.status;
          }
          describe() {
            const pattern = /^https?:\/\/[^/]+/;
            const label = "uploads to " + this.endpoint;
            return pattern.test(this.endpoint) ? label : "invalid";
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        function mirror(src, dst, log) {
          const names = fs.readdirSync(src);
          for (const name of names) {
            const data = fs.readFileSync(src + "/" + name);
            fs.writeFileSync(dst + "/" + name, data);
            log.push(`copied ${name}`);
          }
          const label = 'fs.readFileSync("x")';
          console.log("copied", names.length);
          const count = names.length;
          const report = { count, label };
          report.source = src;
          report.target = dst;
          // fs.unlinkSync is not called here
          return fs.writeFileSync(dst + "/index.json", JSON.stringify(report));
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# panics_and_aborts: a statement that ends the execution context by raising or aborting (throw, process.exit,
# process.abort). Not constructing an error, not a catch, not setting exitCode, not registering an exit handler.
# ---------------------------------------------------------------------------------------------------------------------
CASES["panics_and_aborts"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function fail(m) {
          throw new Error(m);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        function validate(user) {
          if (!user) {
            throw new TypeError("user required");
          }
          if (!user.name) {
            throw new RangeError("name required");
          }
          return user.name.trim();
        }
        """,
    ),
    C(
        "p3",
        "P3_process_exit",
        1,
        r"""
        function main(args) {
          if (args.length === 0) {
            process.exit(2);
          }
          return args[0];
        }
        """,
    ),
    C(
        "p4",
        "P4_arrow_body_and_rethrow",
        2,
        r"""
        function wrap(task) {
          const fail = (m) => { throw new Error(m); };
          try { return task(); } catch (err) { throw err; }
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function pick(a) {
          if (a) throw new Error("a"); else throw new Error("b");
        }
        """,
    ),
    C(
        "p6",
        "P6_abort_and_qualified_exit",
        2,
        r"""
        function stop(code) {
          if (code) {
            process.abort();
          }
          globalThis.process.exit(0);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // throw new Error("x"); process.exit(1);
          const y = x; // process.abort()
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
          /* throw new Error("no");
           * process.exit(1);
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
        function text() {
          const a = "throw new Error('x')";
          const b = 'process.exit(1)';
          const c = `abort: ${a.length} throw`;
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
          const throwaway = 1;
          const exitCodeCount = 2;
          const rethrowCount = items.length;
          const abortedFlag = false;
          return throwaway + exitCodeCount + rethrowCount + (abortedFlag ? 1 : 0);
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        function ordinary(callback, err) {
          const e = new Error("built but not thrown");
          process.exitCode = 1;
          process.on("exit", () => cleanup());
          console.error(err);
          callback(new Error("passed on"));
          return e;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(items) {
          await sleep(10);
          setTimeout(() => items.length, 5);
          for (const item of items) {
            if (item.skip) {
              continue;
            }
            return item;
          }
          return null;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return /throw new Error|process\.exit/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_methods_named_like_aborts",
        0,
        r"""
        class Stream {
          exit() {
            return this.done;
          }
          abort() {
            return this.done;
          }
          throw(e) {
            return e;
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
          const text = "throw \
        new Error('x')";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        function parseConfig(text) {
          // throw new Error("never reached from a comment")
          let data;
          try {
            data = JSON.parse(text);
          } catch (err) {
            throw new SyntaxError("bad config: " + err.message);
          }
          const label = "throw new Error('x')";
          if (typeof data !== "object") {
            throw new TypeError(label);
          }
          const problem = new Error("unused");
          process.exitCode = data.fatal ? 1 : 0;
          if (data.fatal) {
            process.exit(1);
          }
          return { data, problem };
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        class Gate {
          constructor(limit) {
            if (limit < 1) {
              throw new RangeError("limit");
            }
            this.limit = limit;
            this.open = 0;
          }
          enter() {
            if (this.open >= this.limit) {
              return new Error("full");
            }
            this.open += 1;
            return null;
          }
          leave() {
            if (this.open === 0) {
              throw new Error("underflow");
            }
            this.open -= 1;
          }
          abort() {
            process.abort();
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        async function runAll(tasks, onError) {
          const results = [];
          for (const task of tasks) {
            try {
              results.push(await task());
            } catch (err) {
              onError(err);
              if (err.fatal) {
                throw err;
              }
            }
          }
          const text = 'process.exit(1)';
          // process.abort() would be wrong here
          if (results.length === 0) {
            process.exit(3);
          }
          return results.length > 0 ? results : text;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# regex_execution: a site that evaluates a regular expression (a test/exec/match/matchAll/search/replace/split with a
# regex, a RegExp constructor). Not a string search, not a method named match on something else.
# ---------------------------------------------------------------------------------------------------------------------
CASES["regex_execution"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function digits(s) {
          return /^\d+$/.test(s);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        function slug(title) {
          const lower = title.toLowerCase();
          const cleaned = lower.replace(/[^a-z0-9]+/g, "-");
          const parts = cleaned.split(/-+/);
          if (/^\d+$/.test(parts[0])) {
            parts.shift();
          }
          return parts.join("-");
        }
        """,
    ),
    C(
        "p3",
        "P3_regexp_constructor_and_call",
        2,
        r"""
        function build(pattern) {
          const a = new RegExp(pattern, "g");
          const b = RegExp(pattern);
          return [a, b];
        }
        """,
    ),
    C(
        "p4",
        "P4_chained_replace",
        2,
        r"""
        function normalize(s) {
          return s.replace(/a/g, "b").replace(/c/g, "d");
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function either(s) {
          return s.match(/a/) || s.match(/b/);
        }
        """,
    ),
    C(
        "p6",
        "P6_constructor_then_exec",
        2,
        r"""
        function first(s) {
          const re = new RegExp("x+", "g");
          const m = re.exec(s);
          return m;
        }
        """,
    ),
    C(
        "p7",
        "P7_matchall_search",
        2,
        r"""
        function find(s) {
          const all = [...s.matchAll(/x/g)];
          const at = s.search(/y/);
          return [all, at];
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(s) {
          // s.replace(/a/g, "b"); /x/.test(s)
          const y = s; // new RegExp("x")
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
          /* s.match(/a/);
           * re.exec(s);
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
        function text() {
          const a = "s.replace(/a/g, 'b')";
          const b = 'new RegExp("x")';
          const c = `/x/.test(${a.length})`;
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
          const regexString = "a+";
          const myRegExp = 1;
          const retest = 2;
          const latest = items.length;
          return regexString + myRegExp + retest + latest;
        }
        """,
    ),
    C(
        "f5",
        "F5_string_searches",
        0,
        r"""
        function plain(s) {
          const a = s.indexOf("a");
          const b = s.includes("b");
          const c = s.startsWith("c");
          const d = s.slice(1).trim();
          return [a, b, c, d];
        }
        """,
    ),
    C(
        "f5b",
        "F5b_method_named_match_search",
        0,
        r"""
        function lookup(router, index, path, query) {
          const handler = router.match(path);
          const hits = index.search(query);
          return [handler, hits];
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        function other(items) {
          setTimeout(() => items.length, 5);
          console.log(new Date());
          return JSON.parse("[]");
        }
        """,
    ),
    C(
        "f8",
        "F8_methods_named_like_regex",
        0,
        r"""
        class Matcher {
          test(s) {
            return s.length > 0;
          }
          exec(s) {
            return s;
          }
          replace(a, b) {
            return a + b;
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
          const text = "s.replace(/a/g, \
        'b')";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        function parseLine(line) {
          // use /^(\w+)=(.*)$/.exec(line) here
          const trimmed = line.trim();
          const note = "line.match(/x/)";
          const m = /^(\w+)=(.*)$/.exec(trimmed);
          if (!m) {
            return null;
          }
          const key = m[1].replace(/\s+/g, "_");
          const parts = m[2].split(/,\s*/);
          const upper = key.toUpperCase();
          const found = parts.includes(upper);
          const result = { key, parts };
          result.note = note;
          result.found = found;
          return result;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        class Validator {
          constructor(rules) {
            this.rules = rules.map((r) => new RegExp(r.pattern, "i"));
            this.names = rules.map((r) => r.name);
          }
          check(text) {
            const failures = [];
            this.rules.forEach((rule, i) => {
              if (!rule.exec(text)) {
                failures.push(this.names[i]);
              }
            });
            const summary = text.replace(/\s+/g, " ").slice(0, 20);
            // text.match(/x/) would also work
            const label = 'new RegExp("x")';
            return { failures, summary, label };
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        function extractLinks(html, base) {
          const links = [];
          const pattern = new RegExp('href="([^"]+)"', "g");
          let match;
          while ((match = pattern.exec(html)) !== null) {
            links.push(new URL(match[1], base).href);
          }
          const clean = html.replace(/<[^>]+>/g, "");
          const words = clean.split(/\s+/).filter(Boolean);
          const text = "html.match(/x/g) is not run";
          // words.search(/x/)
          const result = { links };
          result.count = words.length;
          result.text = text;
          return result;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# short_circuit: && and || (the boolean operators whose right operand may be skipped). Not & | ! ?: and not text in
# comments, strings or regex literals.
# ---------------------------------------------------------------------------------------------------------------------
CASES["short_circuit"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function both(a, b) {
          return a && b;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        function canEdit(user, doc) {
          if (user && user.active || user.admin) {
            return doc.open && !doc.locked && doc.owner === user.id;
          }
          return false;
        }
        """,
    ),
    C(
        "p3",
        "P3_or_default_chain",
        2,
        r"""
        function label(opts, cfg) {
          const name = opts.name || cfg.name || "anon";
          return name;
        }
        """,
    ),
    C(
        "p4",
        "P4_multiline_leading_operators",
        3,
        r"""
        function valid(u) {
          return u.name
            && u.email
            && u.age > 0
            || u.guest;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        3,
        r"""
        function mix(a, b, c, d) {
          return a && b && c || d;
        }
        """,
    ),
    C(
        "p6",
        "P6_closure_and_template_hole",
        2,
        r"""
        function show(items, a) {
          const shown = items.filter((i) => i.ok && i.visible);
          return `${shown.length} of ${a || "none"}`;
        }
        """,
    ),
    C(
        "p7",
        "P7_logical_assignment_owner_question",
        2,
        r"""
        function defaults(a, b, c, d) {
          a ||= b;
          c &&= d;
          return [a, c];
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(a, b) {
          // a && b || c
          const y = a + b; // x && y
          return y;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        function noop(a, b) {
          /* if (a && b) { }
           * c || d
           */
          return a + b;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        function text(n) {
          const a = "a && b || c";
          const b = 'x || y';
          const c = `ready && ${n} || not`;
          return a + b + c; // real comment
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss_single_operators",
        0,
        r"""
        function bits(a, b) {
          const x = a & b;
          const y = a | b;
          const z = !a;
          const w = !!b;
          const t = a ? b : x;
          return [x, y, z, w, t, a === b];
        }
        """,
    ),
    C(
        "f5b",
        "F5b_nullish_owner_question",
        0,
        r"""
        function fallback(a, b) {
          return a ?? b;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(items) {
          await sleep(10);
          console.log(items.length);
          if (items.length) {
            return items[0];
          }
          return null;
        }
        """,
    ),
    C(
        "f7",
        "F7_regex_literal",
        0,
        r"""
        function scan(s) {
          return [/(a||b)/.test(s), /x&&y/.test(s)];
        }
        """,
    ),
    C(
        "f8",
        "F8_names_and_methods",
        0,
        r"""
        function chain(query) {
          const and = 1;
          const or = 2;
          return query.and(and).or(or);
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        function spliced() {
          const text = "a \
        && b";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        function shouldRetry(response, attempt, policy) {
          // retry when: response && response.status >= 500
          if (!response || response.status >= 500) {
            return attempt < policy.max && !policy.disabled;
          }
          const text = "status >= 500 || timeout && flag";
          const flags = response.flags & 0x4;
          const reason = response.reason || text;
          const first = attempt === 0;
          if (first ? true : false) {
            return reason.length > flags;
          }
          const overdue = attempt - policy.max;
          return overdue > 100;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        5,
        r"""
        function mergeOptions(base, extra) {
          const out = Object.assign({}, base);
          const keys = Object.keys(extra || {});
          for (const key of keys) {
            if (extra[key] !== undefined && extra[key] !== null) {
              out[key] = extra[key];
            }
          }
          // out.debug = out.debug || false
          out.debug = out.debug ?? false;
          out.name = (extra && extra.name) || base.name || "default";
          const pattern = /^(a|b)||c$/;
          const named = pattern.test(out.name);
          out.checked = named;
          out.source = "merge";
          return named ? out : null;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        async function loadAll(ids, cache, api) {
          const out = [];
          for (const id of ids) {
            const hit = cache.get(id);
            if (hit && !hit.stale) {
              out.push(hit);
              continue;
            }
            const fresh = (await api.get(id)) || null;
            if (fresh && fresh.ok || fresh === null) {
              cache.set(id, fresh);
            }
            out.push(fresh);
          }
          const text = `loaded ${out.length} of ${ids.length}`;
          // ids.length && out.length
          return out.length > 0 ? text : "none";
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# thread_sleeps: a call that blocks or schedules a forced delay (setTimeout, a sleep call, Atomics.wait). Not
# clearTimeout, not a timeout config value.
# ---------------------------------------------------------------------------------------------------------------------
CASES["thread_sleeps"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function later(tick) {
          setTimeout(tick, 100);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        async function retry(fn, tries) {
          for (let i = 0; i < tries; i++) {
            try {
              return await fn();
            } catch (err) {
              await sleep(50);
              await new Promise((resolve) => setTimeout(resolve, 200 * (i + 1)));
            }
          }
          return null;
        }
        """,
    ),
    C(
        "p3",
        "P3_atomics_wait",
        1,
        r"""
        function block(ms) {
          const view = new Int32Array(new SharedArrayBuffer(4));
          Atomics.wait(view, 0, 0, ms);
        }
        """,
    ),
    C(
        "p4",
        "P4_nested_callback",
        1,
        r"""
        function arm(button, close) {
          button.onclick = () => setTimeout(() => close(), 300);
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function twice(a, b) {
          setTimeout(a, 1); setTimeout(b, 2);
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        2,
        r"""
        function qualified(f, g) {
          window.setTimeout(f, 10);
          globalThis.setTimeout(g, 20);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // setTimeout(f, 10); await sleep(1);
          const y = x; // Atomics.wait(v, 0, 0, 5)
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
          /* setTimeout(f, 10);
           * await sleep(100);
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
          const a = "setTimeout(f, 10)";
          const b = 'await sleep(100)';
          const c = `waits ${n} via Atomics.wait`;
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
          const timeoutMs = 500;
          const sleeper = items.length;
          const asleep = false;
          const delay = 100;
          return timeoutMs + sleeper + (asleep ? 1 : 0) + delay;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        function cancel(req, id) {
          clearTimeout(id);
          req.timeout = 500;
          const options = { timeout: 3000, retries: 2 };
          return options;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          console.log(Math.random());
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
          return /setTimeout\(\w+, \d+\)/.test(s) || /sleep\(\d+\)/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_methods_named_like_sleeps",
        0,
        r"""
        class Timer {
          sleep(ms) {
            this.ms = ms;
          }
          wait() {
            return this.ms;
          }
          setTimeout(x) {
            this.x = x;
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
          const text = "setTimeout(f, \
        10)";
          return text;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        async function pollUntilReady(client, id) {
          // await sleep(1000) between polls
          const limit = 10;
          const note = "setTimeout(poll, 1000)";
          for (let i = 0; i < limit; i++) {
            const status = await client.status(id);
            if (status === "ready") {
              return status;
            }
            await sleep(500);
          }
          const timer = setTimeout(() => client.cancel(id), 2000);
          clearTimeout(timer);
          console.log(note);
          const config = { timeout: 3000 };
          return config.timeout;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        function makeDebounced(fn, wait) {
          let timer = null;
          const text = 'setTimeout(fn, wait)';
          return function (...args) {
            if (timer !== null) {
              clearTimeout(timer);
            }
            timer = setTimeout(() => {
              timer = null;
              fn(...args);
            }, wait);
            // window.setTimeout is not used here
            const guard = setTimeout(() => (timer = null), wait * 10);
            return [text.length, guard];
          };
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        function spinWait(flag, ms) {
          const view = new Int32Array(new SharedArrayBuffer(4));
          const budget = ms * 10;
          let spins = 0;
          while (Atomics.load(flag, 0) === 0) {
            Atomics.wait(view, 0, 0, ms);
            spins += 1;
            if (spins > budget) {
              break;
            }
          }
          const label = "sleep(100)";
          // setTimeout(retry, 10)
          setTimeout(() => Atomics.store(flag, 0, 1), 20);
          return label;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# time_date_logic: a site that instantiates or computes with a clock or calendar value (new Date, Date.now,
# performance.now, Date.parse/UTC, formatting and timezone calls). Not a type check, not an identifier containing "date".
# ---------------------------------------------------------------------------------------------------------------------
CASES["time_date_logic"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        function today() {
          return new Date();
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        function ageInDays(birth) {
          const started = Date.now();
          const born = new Date(birth);
          const label = born.toISOString();
          const days = (started - born) / 86400000;
          return { days, label };
        }
        """,
    ),
    C(
        "p3",
        "P3_format_and_timezone",
        3,
        r"""
        function describe(d) {
          const a = d.toLocaleDateString("en-US");
          const b = d.getTimezoneOffset();
          const c = d.toUTCString();
          return [a, b, c];
        }
        """,
    ),
    C(
        "p4",
        "P4_default_params_and_closure",
        2,
        r"""
        function stamp(clock = () => new Date(), t = Date.now()) {
          return [clock(), t];
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        function epochs() {
          return [new Date(), new Date(0)];
        }
        """,
    ),
    C(
        "p6",
        "P6_performance_and_utc",
        2,
        r"""
        function marks() {
          const t = performance.now();
          const u = Date.UTC(2020, 0, 1);
          return [t, u];
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        function noop(x) {
          // const d = new Date(); Date.now()
          const y = x; // performance.now()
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
          /* new Date(2020, 1, 1);
           * d.toISOString();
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
          const a = "new Date()";
          const b = 'Date.now() - start';
          const c = `now ${n} via performance.now()`;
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
          const dateString = "x";
          const updatedAt = items.length;
          const candidate = 1;
          const mandate = 2;
          return dateString + updatedAt + candidate + mandate;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss_type_check",
        0,
        r"""
        function isDate(value) {
          return value instanceof Date;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        async function other(url) {
          setTimeout(() => url.length, 5);
          console.log(Math.random());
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
          return /^\d{4}-\d{2}-\d{2}$/.test(s) || /new Date\(\)/.test(s);
        }
        """,
    ),
    C(
        "f8",
        "F8_names_and_methods",
        0,
        r"""
        class Clock {
          now() {
            return this.ticks;
          }
          date() {
            return this.ticks;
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
          const text = "new \
        Date()";
          return text;
        }
        """,
    ),
    C(
        "f10",
        "F10_doc_comment_types",
        0,
        r"""
        /**
         * @param {Date} when
         * @returns {Date}
         */
        function same(when) {
          return when;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        function nextRun(job, now = new Date()) {
          // new Date(job.at) is parsed elsewhere
          const label = "Date.now() - start";
          const at = new Date(job.at);
          if (at <= now) {
            return { due: true, label };
          }
          const wait = at - now;
          const text = at.toISOString();
          const pattern = /^\d{4}-\d{2}-\d{2}$/;
          const head = text.slice(0, 10);
          const ok = pattern.test(head);
          const result = { due: false, wait };
          result.text = text;
          result.ok = ok;
          return result;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        class Stopwatch {
          constructor() {
            this.start = performance.now();
            this.laps = [];
          }
          lap(name) {
            const t = performance.now();
            this.laps.push({ name, at: t - this.start });
            return t;
          }
          report() {
            // Date.now() is not used; performance.now() above
            const rows = this.laps.map((l) => `${l.name}: ${l.at}`);
            const stamp = new Date();
            return { rows, stamp, startedAt: this.start };
          }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        function expired(token, ttlMs) {
          const issued = Date.parse(token.issued);
          const nowMs = Date.now();
          const note = 'new Date() is not called';
          if (Number.isNaN(issued)) {
            return true;
          }
          const remaining = ttlMs - (nowMs - issued);
          const cutoff = new Date(nowMs + ttlMs);
          const dateString = String(cutoff.valueOf());
          // remaining is in milliseconds
          const grace = token.grace || 0;
          const overdue = remaining + grace <= 0;
          const long = dateString.length > note.length;
          return overdue && long;
        }
        """,
    ),
]


# --- cases added after the first run (reported separately) ---
ADDED.setdefault("args", []).append(
    C(
        "a1",
        "A_destructured_arrow_params",
        3,
        r"""
        function w() {
          const g = ({ a, b }, [c, d], ...rest) => a;
          return g;
        }
        """,
    )
)
ADDED.setdefault("bitwise_ops", []).append(
    C(
        "a1",
        "A_double_complement",
        3,
        r"""
        function f(y, arr, x) {
          const i = ~~y;
          const j = ~arr.indexOf(x);
          return [i, j];
        }
        """,
    )
)
ADDED.setdefault("branch", []).append(
    C(
        "a1",
        "A_infinite_for_with_if",
        2,
        r"""
        function wait(done) {
          for (;;) {
            if (done()) break;
          }
        }
        """,
    )
)
ADDED.setdefault("closures", []).append(
    C(
        "a1",
        "A_class_field_arrow",
        1,
        r"""
        class A {
          handler = (e) => e;
        }
        """,
    )
)
ADDED.setdefault("debug_prints", []).append(
    C(
        "a1",
        "A_short_circuit_statement",
        1,
        r"""
        function f(debug, x) {
          debug && console.log(x);
        }
        """,
    )
)
ADDED.setdefault("doc", []).append(
    C(
        "a1",
        "A_property_level_block",
        1,
        r"""
        function f() {
          const o = { /** @type {string} */ name: "x" };
          return o;
        }
        """,
    )
)
ADDED.setdefault("io", []).append(
    C(
        "a1",
        "A_send_beacon",
        1,
        r"""
        function ping(data) {
          navigator.sendBeacon("/log", data);
        }
        """,
    )
)
ADDED.setdefault("panics_and_aborts", []).append(
    C(
        "a1",
        "A_throw_string",
        1,
        r"""
        function bad() {
          throw "bad";
        }
        """,
    )
)
ADDED.setdefault("regex_execution", []).append(
    C(
        "a1",
        "A_replace_all_literal",
        1,
        r"""
        function f(s) {
          return s.replaceAll(/a/g, "b");
        }
        """,
    )
)
ADDED.setdefault("short_circuit", []).append(
    C(
        "a1",
        "A_statement_form",
        1,
        r"""
        function f(ok, run) {
          ok && run();
        }
        """,
    )
)
ADDED.setdefault("thread_sleeps", []).append(
    C(
        "a1",
        "A_qualified_promise_timer",
        1,
        r"""
        async function f(timersPromises) {
          await timersPromises.setTimeout(100);
        }
        """,
    )
)
ADDED.setdefault("time_date_logic", []).append(
    C(
        "a1",
        "A_date_from_now",
        2,
        r"""
        function tomorrow() {
          const t = new Date(Date.now() + 864e5);
          return t;
        }
        """,
    )
)

XFAIL[("args", "a1")] = (
    "owner-question: args unit -- equations['args'] counts one hit per parameter list, the parser oracle counts parameters"
)
XFAIL[("bitwise_ops", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9864"
XFAIL[("io", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9837"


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
