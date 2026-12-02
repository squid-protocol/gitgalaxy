# ruff: noqa: S101
"""SOP-004 HOLDOUT case set for javascript, part 1: the calibration-style families (those that also have a parser cell).

Blind: written from the family contracts (`gitgalaxy/standards/signal_contracts.py`, `docs/*_rule_contract.md`) and the
ECMAScript language rules only, by an author who had not seen the first planted set, its issues or the engine's rules.
Every snippet parses with tree-sitter javascript (`tests/tools/family_oracle_ts.py::get_parser`, `has_error` False;
asserted below). JSX is out of scope. Strings and template-literal text are masked; code inside `${...}` is code.

Case tuple: (id, class, k, code). `M_mixed` is a realistic multi-line function with an exact `k`.
`XFAIL` maps a case id to its strict-xfail reason (an issue URL, `bad-case: ...` or `owner-question: ...`).
`ADDED` holds cases added after the run (reviewer additions); they never move the blind headline.
"""

from __future__ import annotations

import pytest

from tests.tools.family_oracle_ts import get_parser
from tests.tools.family_planted_runner import MIXED, run_snippet

LANGUAGE = "javascript"


def _s(code: str) -> str:
    return code.strip("\n") + "\n"


CASES: dict[str, list[tuple[str, str, int, str]]] = {}
ADDED: dict[str, list[tuple[str, str, int, str]]] = {}
XFAIL: dict[str, str] = {
    "cl_p6": "https://github.com/squid-protocol/gitgalaxy/issues/9835",
    "cl_m2": "https://github.com/squid-protocol/gitgalaxy/issues/9835",
    "br_f6": "https://github.com/squid-protocol/gitgalaxy/issues/9931",
    "br_f8": "https://github.com/squid-protocol/gitgalaxy/issues/9931",
    "re_f3": "https://github.com/squid-protocol/gitgalaxy/issues/9933",
    "re_m1": "https://github.com/squid-protocol/gitgalaxy/issues/9933",
    "re_m2": "https://github.com/squid-protocol/gitgalaxy/issues/9933",
    "dp_m3": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "ts_p5": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "rv_dp_1": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "rv_io_1": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "rv_pa_1": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "bit_m2": "bad-case: expected 4 is wrong, only << & ^= are bitwise (3); the >>> sits in a comment",
    "io_p4": "bad-case: the parameter named axios is itself a documented bare facility token (io contract C1); the snippet should import axios",
    "sc_p5": "bad-case: `??` is branch's value-selection operator by docs/short_circuit_rule_contract.md corollary 3, so short_circuit expects 0 for it",
    "sc_m1": "bad-case: `??` is branch's value-selection operator by docs/short_circuit_rule_contract.md corollary 3, so short_circuit expects 0 for it",
    "sc_m2": "bad-case: `??` is branch's value-selection operator by docs/short_circuit_rule_contract.md corollary 3, so short_circuit expects 0 for it",
    "dp_p4": "owner-question: is process.stdout.write / stderr.write a console print or a writer (contract excludes writers)",
    "dp_m2": "owner-question: is process.stdout.write / stderr.write a console print or a writer (contract excludes writers)",
    "io_f5": "owner-question: do pure path-string ops (path.join, path.resolve) count as io (sentence: moves data; io contract C1 lists them as operative forms)",
    "io_m2": "owner-question: do pure path-string ops (path.join, path.resolve) count as io (sentence: moves data; io contract C1 lists them as operative forms)",
    "io_f6": "owner-question: does require('http') count as io (C1 operative form) or only as import (C2), and does a bare fs identifier that is not an operation count",
    "td_p6": "owner-question: is reading a calendar field (getFullYear, getMonth, getTime) a time_date_logic site",
    "td_m1": "owner-question: is reading a calendar field (getFullYear, getMonth, getTime) a time_date_logic site",
    "td_m2": "owner-question: is reading a calendar field (getFullYear, getMonth, getTime) a time_date_logic site",
    "re_p4": "owner-question: does a regex literal assigned to a variable count as a construction site on top of the later .exec call",
    "re_m3": "owner-question: does a regex literal assigned to a variable count as a construction site on top of the later .exec call",
    "rv_ts_1": "owner-question: is setImmediate a forced delay (thread_sleeps) or only a deferral",
    "rv_td_1": "owner-question: is process.hrtime a clock site for time_date_logic",
}

# ---------------------------------------------------------------------------------------------------------- args
CASES["args"] = [
    (
        "args_p1",
        "P1_minimal",
        1,
        _s(r"""
function square(n) {
  return n * n;
}
"""),
    ),
    (
        "args_p2",
        "P2_defaults",
        3,
        _s(r"""
function connect(host, port = 8080, opts = { retries: [1, 2, 3], tls: false }) {
  return host + ':' + port + String(opts.tls);
}
"""),
    ),
    (
        "args_p3",
        "P3_rest",
        2,
        _s(r"""
function logAll(prefix, ...items) {
  return prefix + items.join(',');
}
"""),
    ),
    (
        "args_p4",
        "P4_destructured",
        2,
        _s(r"""
function area({ width, height }, [scaleX, scaleY]) {
  return width * scaleX * height * scaleY;
}
"""),
    ),
    (
        "args_p5",
        "P5_class_methods",
        3,
        _s(r"""
class Account {
  constructor(owner) {
    this.owner = owner;
  }
  deposit(amount, note) {
    return amount + note.length;
  }
}
"""),
    ),
    (
        "args_p6",
        "P6_async_generator",
        2,
        _s(r"""
async function* pages(client, size) {
  let n = 0;
  while (n < size) {
    yield await client.page(n);
    n += 1;
  }
}
"""),
    ),
    (
        "args_p7",
        "P7_two_functions",
        3,
        _s(r"""
function first(a) {
  return a;
}

function second(b, c) {
  return b + c;
}
"""),
    ),
    (
        "args_f1",
        "F1_call_arguments",
        0,
        _s(r"""
function runner() {
  return Math.max(1, 2, 3, 4);
}
"""),
    ),
    (
        "args_f2",
        "F2_line_comment",
        0,
        _s(r"""
function quiet() {
  // function hidden(a, b, c) { return a; }
  return 1;
}
"""),
    ),
    (
        "args_f3",
        "F3_block_comment",
        0,
        _s(r"""
function quietTwo() {
  /* function hidden(a, b) {
     return a + b;
  } */
  return 2;
}
"""),
    ),
    (
        "args_f4",
        "F4_string",
        0,
        _s(r"""
function describeSignature() {
  const text = "function fake(a, b, c) { return a; }";
  return text.length;
}
"""),
    ),
    (
        "args_f5",
        "F5_template_text",
        0,
        _s(r"""
function render() {
  return `function demo(x, y) { return x; } ${Date.now()}`;
}
"""),
    ),
    (
        "args_f6",
        "F6_object_literal_and_array",
        0,
        _s(r"""
function build() {
  const o = { a: 1, b: 2, c: 3 };
  const arr = [4, 5, 6];
  return o.a + arr.indexOf(5, 1);
}
"""),
    ),
    (
        "args_f7",
        "F7_conditions",
        0,
        _s(r"""
function check() {
  let n = 0;
  if (n === (1, 2)) {
    n = 1;
  }
  return n;
}
"""),
    ),
    (
        "args_m1",
        MIXED,
        4,
        _s(r"""
// total(a, b, c) is described here but never declared
function tally(items, taxRate, round) {
  let sum = 0;
  for (const item of items) {
    sum += item.price * item.qty;
  }
  const taxed = sum * (1 + taxRate);
  const label = 'tally(items, taxRate, round)';
  console.log(label, Math.max(taxed, 0), Math.min(sum, 1));
  return round ? Math.round(taxed) : taxed;
}

function noop() {
  return tally([], 0, true);
}

function pick(list) {
  return list[0];
}
"""),
    ),
    (
        "args_m2",
        MIXED,
        6,
        _s(r"""
class Cache {
  constructor(limit, ttl) {
    this.limit = limit;
    this.ttl = ttl;
    this.store = new Map();
  }

  lookup(key) {
    const hit = this.store.get(key);
    if (!hit) {
      return undefined;
    }
    return hit.value;
  }

  save(key, value, extra = {}) {
    this.store.set(key, { value, extra, at: 0 });
    return this.store.size;
  }

  clear() {
    this.store.clear();
  }
}
"""),
    ),
    (
        "args_m3",
        MIXED,
        2,
        _s(r"""
function merge(base, ...layers) {
  const result = { ...base };
  for (const layer of layers) {
    for (const key of Object.keys(layer)) {
      result[key] = layer[key];
    }
  }
  /* helper(left, right) is only mentioned */
  return result;
}

function empty() {
  const text = `merge(${1}, ${2}, ${3})`;
  return text;
}
"""),
    ),
]

# ----------------------------------------------------------------------------------------------------- bitwise_ops
CASES["bitwise_ops"] = [
    (
        "bit_p1",
        "P1_and",
        1,
        _s(r"""
function isOdd(n) {
  return n & 1;
}
"""),
    ),
    (
        "bit_p2",
        "P2_or_xor",
        2,
        _s(r"""
function mix(a, b, c) {
  return a | b ^ c;
}
"""),
    ),
    (
        "bit_p3",
        "P3_complement",
        1,
        _s(r"""
function invert(x) {
  return ~x;
}
"""),
    ),
    (
        "bit_p4",
        "P4_shifts",
        3,
        _s(r"""
function shifts(x) {
  const a = x << 2;
  const b = x >> 1;
  const c = x >>> 3;
  return [a, b, c];
}
"""),
    ),
    (
        "bit_p5",
        "P5_compound",
        7,
        _s(r"""
function update(flags, mask, n) {
  flags |= 4;
  flags &= ~1;
  mask ^= flags;
  n <<= 1;
  n >>= 1;
  n >>>= 1;
  return flags + mask + n;
}
"""),
    ),
    (
        "bit_p6",
        "P6_double_complement",
        2,
        _s(r"""
function truncate(x) {
  return ~~x;
}
"""),
    ),
    (
        "bit_f1",
        "F1_logical_operators",
        0,
        _s(r"""
function logic(a, b) {
  return a && b || !a;
}
"""),
    ),
    (
        "bit_f2",
        "F2_logical_assignment",
        0,
        _s(r"""
function defaults(o) {
  o.a ||= 1;
  o.b &&= 2;
  o.c ??= 3;
  return o;
}
"""),
    ),
    (
        "bit_f3",
        "F3_string",
        0,
        _s(r"""
function text() {
  return "a & b | c ^ d ~ e << 1 >> 2 >>> 3";
}
"""),
    ),
    (
        "bit_f4",
        "F4_regex_literal",
        0,
        _s(r"""
function matches(s) {
  return /a|b&c^d/.test(s);
}
"""),
    ),
    (
        "bit_f5",
        "F5_comments",
        0,
        _s(r"""
function noted(x) {
  // x & 1, x | 2, x ^ 3, ~x, x << 1
  /* x >> 1 and x >>> 2 and flags &= 3 */
  return x;
}
"""),
    ),
    (
        "bit_f6",
        "F6_comparisons_and_arrows",
        0,
        _s(r"""
function compare(a, b) {
  const f = (x) => x >= 1 && a <= b;
  return f(a) || a > b || a < b;
}
"""),
    ),
    (
        "bit_f7",
        "F7_entity_string",
        0,
        _s(r"""
function escape(s) {
  return s.replace('&', '&amp;').replace('<', '&lt;');
}
"""),
    ),
    (
        "bit_f8",
        "F8_template_text",
        0,
        _s(r"""
function tpl(x) {
  return `${x} << ~ | ^ & >>`;
}
"""),
    ),
    (
        "bit_m1",
        MIXED,
        11,
        _s(r"""
function packColor(r, g, b, a) {
  // pack as 0xRRGGBBAA using shifts; a | b here is only prose
  let packed = (r & 0xff) << 24;
  packed |= (g & 0xff) << 16;
  packed |= (b & 0xff) << 8;
  packed |= a & 0xff;
  const note = 'r & g | b ^ a';
  const parts = [r, g, b, a].map(function (v) {
    return Math.min(255, Math.max(0, v));
  });
  if (a > 0 && packed !== 0) {
    return packed >>> 0;
  }
  return note.length + parts.length;
}
"""),
    ),
    (
        "bit_m2",
        MIXED,
        4,
        _s(r"""
function hashString(str, buckets) {
  let h = 5381;
  for (let i = 0; i < str.length; i++) {
    h = ((h << 5) + h) + str.charCodeAt(i);
    h = h & h;
  }
  const label = "hash << 5 + h";
  /* h ^= h >>> 3 would be next */
  h ^= str.length;
  const slot = Math.abs(h) % buckets;
  const names = ['low', 'mid', 'high'];
  if (slot < 0 || slot >= names.length) {
    return label;
  }
  return names[slot] + (h < 0 || label === '' ? -h : h);
}
"""),
    ),
    (
        "bit_m3",
        MIXED,
        3,
        _s(r"""
function toggleFlag(state, flag, on) {
  const bits = { a: 1, b: 2, c: 4 };
  const mask = bits[flag] || 0;
  // state.value | mask, written the long way below
  if (on && mask) {
    state.value = state.value | mask;
  } else {
    state.value = state.value & ~mask;
  }
  const out = `${state.value} & ${mask}`;
  const history = state.history || [];
  history.push(out);
  state.history = history;
  if (history.length > 10) {
    history.shift();
  }
  return out.length > 3 ? out : '';
}
"""),
    ),
]

# ------------------------------------------------------------------------------------------------------- branch
CASES["branch"] = [
    (
        "br_p1",
        "P1_minimal",
        1,
        _s(r"""
function sign(x) {
  if (x < 0) {
    return -1;
  }
  return 1;
}
"""),
    ),
    (
        "br_p2",
        "P2_else_if_chain",
        4,
        _s(r"""
function grade(score) {
  if (score > 89) {
    return 'A';
  } else if (score > 79) {
    return 'B';
  } else {
    return 'C';
  }
}
"""),
    ),
    (
        "br_p3",
        "P3_loop_forms",
        5,
        _s(r"""
function loops(list, obj) {
  for (let i = 0; i < 3; i++) {
    list.push(i);
  }
  for (const v of list) {
    list.indexOf(v);
  }
  for (const k in obj) {
    obj[k] = 0;
  }
  while (list.length > 5) {
    list.pop();
  }
  do {
    list.shift();
  } while (list.length > 2);
  return list;
}
"""),
    ),
    (
        "br_p4",
        "P4_nested_ternary",
        2,
        _s(r"""
function size(n) {
  return n > 100 ? 'big' : n > 10 ? 'mid' : 'small';
}
"""),
    ),
    (
        "br_p5",
        "P5_two_on_one_line",
        2,
        _s(r"""
function twice(a, b, out) {
  if (a) out.push(1); if (b) out.push(2);
  return out;
}
"""),
    ),
    (
        "br_p6",
        "P6_ternary_in_template_hole",
        1,
        _s(r"""
function label(n) {
  return `found ${n} ${n === 1 ? 'item' : 'items'}`;
}
"""),
    ),
    (
        "br_f1",
        "F1_line_comment",
        0,
        _s(r"""
function plain(x) {
  // if (x) { } else { } for (;;) while (x) ?
  return x;
}
"""),
    ),
    (
        "br_f2",
        "F2_block_comment",
        0,
        _s(r"""
function plainTwo(x) {
  /* if (x) {
       return 1;
     } else if (y) {
       return 2;
     } */
  return x;
}
"""),
    ),
    (
        "br_f3",
        "F3_string",
        0,
        _s(r"""
function words() {
  const a = 'if (x) { } else { }';
  const b = "a ? b : c while for do";
  return a + b;
}
"""),
    ),
    (
        "br_f4",
        "F4_identifier_and_property",
        0,
        _s(r"""
function names(o) {
  const ifReady = o.elseValue;
  const forever = o.whileLoop;
  return ifReady + forever + o.if + o.for + o.else;
}
"""),
    ),
    (
        "br_f5",
        "F5_near_miss_handlers",
        0,
        _s(r"""
function guarded(fn) {
  try {
    return fn();
  } catch (e) {
    throw e;
  } finally {
    fn.done = true;
  }
}
"""),
    ),
    (
        "br_f6",
        "F6_other_family_operators",
        0,
        _s(r"""
function ops(a, b, c) {
  const x = a && b || c;
  const y = a ?? b;
  const z = a?.b;
  return [x, y, z];
}
"""),
    ),
    (
        "br_f7",
        "F7_template_text_and_regex",
        0,
        _s(r"""
function textual(v) {
  const re = /if|else|for|while|a?b:c/;
  return `if (a) {} else ${v} for while ? :` + re.source;
}
"""),
    ),
    (
        "br_f8",
        "F8_optional_chain_decimal",
        0,
        _s(r"""
function weird(x) {
  const t = x?.y;
  return t ?? 0.5;
}
"""),
    ),
    (
        "br_m1",
        MIXED,
        8,
        _s(r"""
function summarize(orders, opts) {
  // if there is nothing to do, else bail out early
  const totals = { paid: 0, open: 0 };
  const label = `orders: ${orders.length > 1 ? 'many' : 'one'}`;
  for (const order of orders) {
    if (order.status === 'paid') {
      totals.paid += order.amount;
    } else if (order.status === 'open') {
      totals.open += order.amount;
    } else {
      continue;
    }
  }
  while (opts && opts.retries > 0) {
    opts.retries--;
  }
  const msg = 'if else for while ? :';
  try {
    JSON.parse(msg);
  } catch (e) {
    return label;
  } finally {
    totals.done = true;
  }
  return totals.paid > totals.open ? 'paid' : 'open';
}
"""),
    ),
    (
        "br_m2",
        MIXED,
        7,
        _s(r"""
async function pollQueue(client, queue) {
  let attempts = 0;
  let item = null;
  do {
    item = await client.pop(queue);
    attempts += 1;
  } while (!item && attempts < 5);
  // else if (never) { for (;;) {} }
  if (!item) {
    return null;
  }
  const kinds = ['a', 'b'];
  for (let i = 0; i < kinds.length; i++) {
    for (const k in item.meta) {
      if (k === kinds[i]) {
        item.matched = true;
      }
    }
  }
  const text = "while (true) { if (x) y; }";
  return item.matched ? item : text.length ? item : null;
}
"""),
    ),
    (
        "br_m3",
        MIXED,
        6,
        _s(r"""
function classify(n, strict) {
  const tag = {};
  if (n < 0) {
    return 'neg';
  }
  if (n === 0) return 'zero';
  tag.if = 1;
  tag.else = 2;
  const parity = n % 2 === 0 ? 'even' : 'odd';
  let i = 0;
  while (i < n) {
    i += 3;
  }
  const fn = function elseHandler(forValue) {
    return forValue;
  };
  const r = fn(i) || 0;
  /* if (x) { } else { } while */
  return strict ? parity : `${r ? 'r' : 'n'}${tag.if}`;
}
"""),
    ),
]

# ----------------------------------------------------------------------------------------------------- closures
CASES["closures"] = [
    (
        "cl_p1",
        "P1_arrow",
        1,
        _s(r"""
function make() {
  const inc = x => x + 1;
  return inc;
}
"""),
    ),
    (
        "cl_p2",
        "P2_function_expression_callback",
        1,
        _s(r"""
function doubled(list) {
  return list.map(function (v) {
    return v * 2;
  });
}
"""),
    ),
    (
        "cl_p3",
        "P3_async_arrow",
        1,
        _s(r"""
function loader(fetchOne) {
  const load = async () => {
    return fetchOne();
  };
  return load;
}
"""),
    ),
    (
        "cl_p4",
        "P4_curried",
        3,
        _s(r"""
function adder() {
  return a => b => c => a + b + c;
}
"""),
    ),
    (
        "cl_p5",
        "P5_two_callbacks",
        2,
        _s(r"""
function schedule(run) {
  setTimeout(() => run(1), 0);
  setTimeout(() => run(2), 10);
}
"""),
    ),
    (
        "cl_p6",
        "P6_generator_expression",
        1,
        _s(r"""
function counter() {
  const gen = function* () {
    yield 1;
    yield 2;
  };
  return gen;
}
"""),
    ),
    (
        "cl_p7",
        "P7_destructured_iife",
        2,
        _s(r"""
function boot(users) {
  const ids = users.map(({ id }) => id);
  (function () {
    ids.length;
  })();
  return ids;
}
"""),
    ),
    (
        "cl_f1",
        "F1_declarations",
        0,
        _s(r"""
function outer(x) {
  function inner(y) {
    return y + 1;
  }
  return inner(x);
}
"""),
    ),
    (
        "cl_f2",
        "F2_class_methods",
        0,
        _s(r"""
class Runner {
  run(a) {
    return a;
  }
  static make() {
    return new Runner();
  }
}
"""),
    ),
    (
        "cl_f3",
        "F3_line_comment",
        0,
        _s(r"""
function noted(x) {
  // const f = (a) => a; const g = function () {};
  return x;
}
"""),
    ),
    (
        "cl_f4",
        "F4_string_and_template",
        0,
        _s(r"""
function texts() {
  const a = "() => { return 1; }";
  const b = `x => x + ${1}`;
  return a + b;
}
"""),
    ),
    (
        "cl_f5",
        "F5_comparison_operators",
        0,
        _s(r"""
function cmp(a, b) {
  return a >= b || a <= b || a == b;
}
"""),
    ),
    (
        "cl_f6",
        "F6_regex_literal",
        0,
        _s(r"""
function re(s) {
  return /=>|function/.test(s);
}
"""),
    ),
    (
        "cl_f7",
        "F7_identifiers",
        0,
        _s(r"""
function names() {
  const arrowFunction = 1;
  const functionName = 2;
  return arrowFunction + functionName;
}
"""),
    ),
    (
        "cl_m1",
        MIXED,
        4,
        _s(r"""
function pipeline(items, opts) {
  // items.map(x => x) would be wasteful here
  const cleaned = items
    .filter(item => item != null)
    .map(function (item) {
      return String(item).trim();
    });
  const sorted = cleaned.sort((a, b) => a.length - b.length);
  const note = "use () => {} for callbacks";
  function finish(list) {
    return list.join(opts.sep || ',');
  }
  const done = sorted.length >= 1 ? finish(sorted) : note;
  return () => done;
}
"""),
    ),
    (
        "cl_m2",
        MIXED,
        3,
        _s(r"""
function bindAll(emitter, handlers) {
  const names = Object.keys(handlers);
  for (const name of names) {
    const fn = handlers[name];
    emitter.hook(name, async (payload) => {
      return fn(payload);
    });
  }
  const later = function () {
    return names.length;
  };
  /* emitter.hook('x', y => y) */
  const total = later() >= 1 ? later() : 0;
  return { total, flush: () => names.splice(0) };
}
"""),
    ),
    (
        "cl_m3",
        MIXED,
        2,
        _s(r"""
class Store {
  constructor(initial) {
    this.state = initial;
    this.subscribers = [];
  }

  watch(key) {
    return new Promise(resolve => {
      this.subscribers.push({ key, resolve });
    });
  }

  select(key) {
    function pick(state) {
      return state[key];
    }
    const text = `select => ${key}`;
    return text.length > 0 ? pick(this.state) : (a, b) => a + b;
  }
}
"""),
    ),
]

# ------------------------------------------------------------------------------------------------- debug_prints
CASES["debug_prints"] = [
    (
        "dp_p1",
        "P1_console_log",
        1,
        _s(r"""
function show(x) {
  console.log(x);
}
"""),
    ),
    (
        "dp_p2",
        "P2_console_error",
        1,
        _s(r"""
function fail(msg) {
  console.error('failed: ' + msg);
}
"""),
    ),
    (
        "dp_p3",
        "P3_table_and_dir",
        2,
        _s(r"""
function dump(rows, tree) {
  console.table(rows);
  console.dir(tree, { depth: 4 });
}
"""),
    ),
    (
        "dp_p4",
        "P4_stdout_write",
        1,
        _s(r"""
function emit(line) {
  process.stdout.write(line + '\n');
}
"""),
    ),
    (
        "dp_p5",
        "P5_two_on_a_line",
        2,
        _s(r"""
function both(a, b) {
  console.log(a); console.warn(b);
}
"""),
    ),
    (
        "dp_p6",
        "P6_info_debug_trace",
        3,
        _s(r"""
function noisy(step) {
  console.info('step', step);
  console.debug('detail');
  console.trace();
}
"""),
    ),
    (
        "dp_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(x) {
  // console.log(x);
  return x;
}
"""),
    ),
    (
        "dp_f2",
        "F2_block_comment",
        0,
        _s(r"""
function quietTwo(x) {
  /* console.error(x);
     console.table(x); */
  return x;
}
"""),
    ),
    (
        "dp_f3",
        "F3_string",
        0,
        _s(r"""
function snippet() {
  return "console.log('hello')";
}
"""),
    ),
    (
        "dp_f4",
        "F4_template_text",
        0,
        _s(r"""
function snippetTwo(x) {
  return `console.log(${x}) is how you print`;
}
"""),
    ),
    (
        "dp_f5",
        "F5_identifier",
        0,
        _s(r"""
function names(myconsole) {
  const consoleLog = 1;
  myconsole.log(consoleLog);
  return consoleLog;
}
"""),
    ),
    (
        "dp_f6",
        "F6_structured_logging",
        0,
        _s(r"""
function audit(logger, event) {
  logger.info('event', event);
  logger.error('bad', event);
}
"""),
    ),
    (
        "dp_f7",
        "F7_file_and_writer_output",
        0,
        _s(r"""
function save(fs, res, stream, data) {
  fs.writeFileSync('out.txt', data);
  res.write(data);
  stream.write(data);
}
"""),
    ),
    (
        "dp_f8",
        "F8_console_reference_only",
        0,
        _s(r"""
function alias() {
  const c = console;
  return typeof c;
}
"""),
    ),
    (
        "dp_m1",
        MIXED,
        3,
        _s(r"""
function importRows(rows, logger) {
  let ok = 0;
  let bad = 0;
  for (const row of rows) {
    if (row.valid) {
      ok += 1;
    } else {
      bad += 1;
      console.warn('bad row', row.id);
    }
  }
  // console.log(ok, bad) -- left over from debugging
  logger.info('imported', ok);
  const summary = `done console.log(${ok})`;
  console.log(summary);
  if (bad > ok) {
    console.error('more bad than good');
  }
  return { ok, bad };
}
"""),
    ),
    (
        "dp_m2",
        MIXED,
        2,
        _s(r"""
async function warm(cache, keys) {
  const started = Date.now();
  for (const key of keys) {
    const hit = await cache.get(key);
    if (!hit) {
      await cache.load(key);
    }
  }
  /* console.debug('warm', keys) */
  const msg = "console.log is not used in production";
  console.log('warmed', keys.length);
  cache.logger.debug(msg);
  process.stderr.write('elapsed\n');
  return Date.now() - started;
}
"""),
    ),
    (
        "dp_m3",
        MIXED,
        4,
        _s(r"""
function inspect(node, depth) {
  const pad = ' '.repeat(depth);
  console.log(pad + node.name);
  for (const child of node.children) {
    console.group ? console.log(pad, child.name) : null;
    inspect(child, depth + 1);
  }
  const fn = console.log;
  const prefix = 'console.log';
  console.dir(node.meta);
  console.info(prefix);
  const sizes = node.children.map(c => c.size);
  const total = sizes.reduce((a, b) => a + b, 0);
  return fn === console.log && total > 0;
}
"""),
    ),
]

# ------------------------------------------------------------------------------------------------------------ doc
CASES["doc"] = [
    (
        "doc_p1",
        "P1_minimal",
        1,
        _s(r"""
/** Adds two numbers. */
function add(a, b) {
  return a + b;
}
"""),
    ),
    (
        "doc_p2",
        "P2_tagged_block",
        1,
        _s(r"""
/**
 * Splits a string.
 * @param {string} s the input
 * @param {string} sep separator
 * @returns {string[]} the parts
 */
function split(s, sep) {
  return s.split(sep);
}
"""),
    ),
    (
        "doc_p3",
        "P3_two_blocks",
        2,
        _s(r"""
/** First helper. */
function one() {
  return 1;
}

/** Second helper. */
function two() {
  return 2;
}
"""),
    ),
    (
        "doc_p4",
        "P4_inline_type_block",
        1,
        _s(r"""
function limit() {
  /** @type {number} */
  const max = 10;
  return max;
}
"""),
    ),
    (
        "doc_p5",
        "P5_class_member",
        1,
        _s(r"""
class Box {
  /**
   * Returns the width.
   * @returns {number}
   */
  width() {
    return 3;
  }
}
"""),
    ),
    (
        "doc_p6",
        "P6_typedef_block",
        1,
        _s(r"""
/**
 * @typedef {Object} Point
 * @property {number} x
 * @property {number} y
 */
function origin() {
  return { x: 0, y: 0 };
}
"""),
    ),
    (
        "doc_f1",
        "F1_line_comment",
        0,
        _s(r"""
// Adds two numbers.
// @param {number} a
function plain(a) {
  return a;
}
"""),
    ),
    (
        "doc_f2",
        "F2_plain_block",
        0,
        _s(r"""
/* A plain block comment.
   Not documentation. */
function plainTwo(a) {
  return a;
}
"""),
    ),
    (
        "doc_f3",
        "F3_string",
        0,
        _s(r"""
function holder() {
  return "/** Not a doc comment, only text. */";
}
"""),
    ),
    (
        "doc_f4",
        "F4_template_text",
        0,
        _s(r"""
function holderTwo(x) {
  return `/**
   * ${x}
   */`;
}
"""),
    ),
    (
        "doc_f5",
        "F5_license_banner",
        0,
        _s(r"""
/*! Copyright 2026. All rights reserved. */
function licensed() {
  return 1;
}
"""),
    ),
    (
        "doc_f6",
        "F6_trailing_comment",
        0,
        _s(r"""
function trailing(a) {
  const b = a + 1; // returns b, see @returns
  return b;
}
"""),
    ),
    (
        "doc_f7",
        "F7_regex_with_star_slash",
        0,
        _s(r"""
function pattern(s) {
  return /\/\*\*|\*\//.test(s);
}
"""),
    ),
    (
        "doc_m1",
        MIXED,
        3,
        _s(r"""
/**
 * Computes a running average.
 * @param {number[]} values
 * @returns {number}
 */
function average(values) {
  // not documentation, just a note
  if (values.length === 0) {
    return 0;
  }
  let sum = 0;
  for (const v of values) {
    sum += v;
  }
  /* plain explanation of the division below */
  const text = "/** fake */";
  return sum / values.length + text.length * 0;
}

/** Clamps to a range. */
function clamp(v, lo, hi) {
  return Math.min(hi, Math.max(lo, v));
}

function undocumented(v) {
  return v;
}

class Meter {
  /** @returns {number} the reading */
  read() {
    return 1;
  }
}
"""),
    ),
    (
        "doc_m2",
        MIXED,
        2,
        _s(r"""
/**
 * Fetches a user.
 * @param {string} id
 */
async function getUser(id) {
  // TODO: add caching
  const res = await fetchUser(id);
  /* the response may be empty */
  if (!res) {
    return null;
  }
  const raw = `/** ${id} */`;
  return { ...res, raw };
}

/**
 * Deletes a user.
 */
function removeUser(id) {
  return id;
}
"""),
    ),
    (
        "doc_m3",
        MIXED,
        1,
        _s(r"""
// Module notes: nothing here is documented in JSDoc form.
/* Another plain comment */
function parse(text) {
  const lines = text.split('\n');
  const out = [];
  for (const line of lines) {
    // skip blanks
    if (line.trim() === '') {
      continue;
    }
    out.push(line.trim());
  }
  /** @type {string[]} */
  const copy = out.slice();
  return copy;
}
"""),
    ),
]

# ------------------------------------------------------------------------------------------------------------- io
CASES["io"] = [
    (
        "io_p1",
        "P1_readfile_sync",
        1,
        _s(r"""
function load(p) {
  return fs.readFileSync(p, 'utf8');
}
"""),
    ),
    (
        "io_p2",
        "P2_fetch",
        1,
        _s(r"""
async function get(url) {
  const res = await fetch(url);
  return res.text();
}
"""),
    ),
    (
        "io_p3",
        "P3_write_file",
        1,
        _s(r"""
function save(p, data, done) {
  fs.writeFile(p, data, done);
}
"""),
    ),
    (
        "io_p4",
        "P4_http_client",
        1,
        _s(r"""
function post(axios, body) {
  return axios.post('/api/items', body);
}
"""),
    ),
    (
        "io_p5",
        "P5_two_reads_one_line",
        2,
        _s(r"""
function both(a, b) {
  return fs.readFileSync(a) + fs.readFileSync(b);
}
"""),
    ),
    (
        "io_p6",
        "P6_promises_api",
        1,
        _s(r"""
async function slurp(p) {
  const buf = await fs.promises.readFile(p);
  return buf.length;
}
"""),
    ),
    (
        "io_p7",
        "P7_streams",
        2,
        _s(r"""
function copy(src, dst) {
  return [fs.createReadStream(src), fs.createWriteStream(dst)];
}
"""),
    ),
    (
        "io_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(p) {
  // fs.readFileSync(p); fetch(p);
  return p;
}
"""),
    ),
    (
        "io_f2",
        "F2_block_comment",
        0,
        _s(r"""
function quietTwo(p) {
  /* fs.writeFileSync(p, 'x');
     axios.get(p); */
  return p;
}
"""),
    ),
    (
        "io_f3",
        "F3_string_and_template",
        0,
        _s(r"""
function text(p) {
  const a = "fetch('http://x')";
  const b = `fs.readFileSync(${p})`;
  return a + b;
}
"""),
    ),
    (
        "io_f4",
        "F4_identifier",
        0,
        _s(r"""
function names(cache) {
  const prefetchAll = 1;
  const readFileName = 'a';
  cache.refetchAll();
  return prefetchAll + readFileName.length;
}
"""),
    ),
    (
        "io_f5",
        "F5_path_and_json_only",
        0,
        _s(r"""
function pure(path, text) {
  const p = path.join('a', 'b');
  return JSON.parse(text) + path.basename(p);
}
"""),
    ),
    (
        "io_f6",
        "F6_require_is_import",
        0,
        _s(r"""
function modules() {
  const fs = require('fs');
  const http = require('http');
  return [fs, http];
}
"""),
    ),
    (
        "io_f7",
        "F7_other_family",
        0,
        _s(r"""
function other(logger, emitter) {
  console.log('x');
  logger.info('y');
  emitter.emit('z');
}
"""),
    ),
    (
        "io_m1",
        MIXED,
        3,
        _s(r"""
async function syncConfig(url, file) {
  // fs.readFileSync(file) is the old path
  let local = {};
  try {
    local = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    local = {};
  }
  const res = await fetch(url + '?v=' + local.version);
  const remote = await res.json();
  const note = 'fetch(url) done';
  if (remote.version !== local.version) {
    fs.writeFileSync(file, JSON.stringify(remote));
  }
  return note.length + remote.version;
}
"""),
    ),
    (
        "io_m2",
        MIXED,
        2,
        _s(r"""
function render(template, vars, path) {
  const base = path.resolve(vars.root, 'views');
  const file = path.join(base, template + '.html');
  const body = fs.readFileSync(file, 'utf8');
  let out = body;
  for (const key of Object.keys(vars)) {
    out = out.replace('{{' + key + '}}', vars[key]);
  }
  /* writeFile(out) is deliberately skipped */
  const hint = "use axios.get(url) instead";
  const copy = `${hint}`.length > 0 ? out : body;
  const parts = copy.split('\n');
  const head = parts.slice(0, 3).join('\n');
  fs.writeFileSync(file + '.tmp', head);
  return copy;
}
"""),
    ),
    (
        "io_m3",
        MIXED,
        4,
        _s(r"""
async function backup(db, dir) {
  const rows = await db.all();
  const stamp = db.version;
  for (const row of rows) {
    const target = dir + '/' + row.id + '.json';
    await fs.promises.writeFile(target, JSON.stringify(row));
  }
  const index = fs.readFileSync(dir + '/index.json');
  const remote = await fetch('https://backup.example/' + stamp);
  // await fetch(somethingElse);
  const status = `${remote.status}`;
  fs.writeFileSync(dir + '/status.txt', status + index.length);
  const total = rows.length + index.length;
  return total;
}
"""),
    ),
]

# --------------------------------------------------------------------------------------------- panics_and_aborts
CASES["panics_and_aborts"] = [
    (
        "pa_p1",
        "P1_throw_error",
        1,
        _s(r"""
function must(x) {
  throw new Error('bad ' + x);
}
"""),
    ),
    (
        "pa_p2",
        "P2_process_exit",
        1,
        _s(r"""
function quit() {
  process.exit(1);
}
"""),
    ),
    (
        "pa_p3",
        "P3_throw_non_error",
        1,
        _s(r"""
function oops() {
  throw 'something went wrong';
}
"""),
    ),
    (
        "pa_p4",
        "P4_two_throws",
        2,
        _s(r"""
function validate(n) {
  if (n < 0) {
    throw new RangeError('negative');
  }
  if (n > 9) {
    throw new RangeError('large');
  }
  return n;
}
"""),
    ),
    (
        "pa_p5",
        "P5_process_abort",
        1,
        _s(r"""
function crash() {
  process.abort();
}
"""),
    ),
    (
        "pa_p6",
        "P6_throw_in_arrow",
        1,
        _s(r"""
function fail() {
  const f = () => {
    throw new TypeError('no');
  };
  return f;
}
"""),
    ),
    (
        "pa_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet() {
  // throw new Error('x'); process.exit(1);
  return 1;
}
"""),
    ),
    (
        "pa_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(x) {
  const a = "throw new Error('x')";
  const b = `process.exit(${x})`;
  return a + b;
}
"""),
    ),
    (
        "pa_f3",
        "F3_identifier",
        0,
        _s(r"""
function names(o) {
  const throwaway = 1;
  o.rethrow(throwaway);
  return o.exitCode;
}
"""),
    ),
    (
        "pa_f4",
        "F4_error_not_thrown",
        0,
        _s(r"""
function build() {
  const e = new Error('only constructed');
  return e;
}
"""),
    ),
    (
        "pa_f5",
        "F5_exit_code_only",
        0,
        _s(r"""
function setCode() {
  process.exitCode = 2;
  process.on('exit', () => {});
}
"""),
    ),
    (
        "pa_f6",
        "F6_catch_handlers",
        0,
        _s(r"""
function swallow(fn) {
  try {
    fn();
  } catch (e) {
    console.error(e);
  } finally {
    fn.done = true;
  }
}
"""),
    ),
    (
        "pa_f7",
        "F7_block_comment",
        0,
        _s(r"""
function quietTwo() {
  /* throw new Error('x');
     process.abort(); */
  return 2;
}
"""),
    ),
    (
        "pa_m1",
        MIXED,
        3,
        _s(r"""
function parseConfig(text) {
  // throw new Error('never reached')
  let cfg;
  try {
    cfg = JSON.parse(text);
  } catch (err) {
    console.error('bad config', err.message);
    throw new SyntaxError('config is not json');
  }
  if (typeof cfg !== 'object') {
    throw new TypeError('config must be an object');
  }
  const msg = 'process.exit(1)';
  if (cfg.fatal) {
    process.exit(2);
  }
  return { cfg, msg };
}
"""),
    ),
    (
        "pa_m2",
        MIXED,
        2,
        _s(r"""
async function worker(queue, signal) {
  const results = [];
  while (!signal.aborted) {
    const job = await queue.next();
    if (!job) {
      break;
    }
    try {
      results.push(await job.run());
    } catch (e) {
      job.retries += 1;
      if (job.retries > 3) {
        throw e;
      }
    }
  }
  const text = `throw ${results.length}`;
  process.exitCode = results.length ? 0 : 1;
  return text.length ? results : process.exit(0);
}
"""),
    ),
    (
        "pa_m3",
        MIXED,
        4,
        _s(r"""
function checkArgs(argv) {
  const [, , cmd, target] = argv;
  if (!cmd) {
    console.error('usage: tool <cmd> <target>');
    process.exit(64);
  }
  if (cmd === 'abort') {
    process.abort();
  }
  if (!target) {
    throw new Error('missing target');
  }
  const allowed = ['build', 'test'];
  if (!allowed.includes(cmd)) {
    throw new Error(`unknown command ${cmd}`);
  }
  // process.exit(0) happens in the caller
  return { cmd, target };
}
"""),
    ),
]

# --------------------------------------------------------------------------------------------------- regex_execution
CASES["regex_execution"] = [
    (
        "re_p1",
        "P1_literal_test",
        1,
        _s(r"""
function hasDigit(s) {
  return /\d+/.test(s);
}
"""),
    ),
    (
        "re_p2",
        "P2_replace_literal",
        1,
        _s(r"""
function dashes(s) {
  return s.replace(/_/g, '-');
}
"""),
    ),
    (
        "re_p3",
        "P3_constructor",
        1,
        _s(r"""
function build(pattern) {
  return new RegExp(pattern, 'i');
}
"""),
    ),
    (
        "re_p4",
        "P4_exec",
        1,
        _s(r"""
function first(s) {
  const re = /(\w+)@(\w+)/;
  return re.exec(s);
}
"""),
    ),
    (
        "re_p5",
        "P5_two_matches",
        2,
        _s(r"""
function both(s) {
  return s.match(/a/) && s.match(/b/);
}
"""),
    ),
    (
        "re_p6",
        "P6_split_regex",
        1,
        _s(r"""
function words(s) {
  return s.split(/\s+/);
}
"""),
    ),
    (
        "re_p7",
        "P7_matchall",
        1,
        _s(r"""
function all(s) {
  return [...s.matchAll(/o/g)];
}
"""),
    ),
    (
        "re_p8",
        "P8_search",
        1,
        _s(r"""
function where(s) {
  return s.search(/needle/);
}
"""),
    ),
    (
        "re_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(s) {
  // s.match(/a/); new RegExp('x'); /y/.test(s)
  return s;
}
"""),
    ),
    (
        "re_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(s) {
  const a = "new RegExp('x')";
  const b = `s.replace(/a/g, ${s})`;
  return a + b;
}
"""),
    ),
    (
        "re_f3",
        "F3_string_pattern_methods",
        0,
        _s(r"""
function plain(s) {
  return s.replace('a', 'b').split(',').indexOf('c') + s.replaceAll('x', 'y').length;
}
"""),
    ),
    (
        "re_f4",
        "F4_identifier",
        0,
        _s(r"""
function names(o) {
  const retest = 1;
  const contest = o.contest;
  return retest + contest;
}
"""),
    ),
    (
        "re_f5",
        "F5_block_comment",
        0,
        _s(r"""
function quietTwo(s) {
  /* s.search(/x/);
     re.exec(s); */
  return s;
}
"""),
    ),
    (
        "re_f6",
        "F6_other_family_includes",
        0,
        _s(r"""
function other(s, list) {
  return s.includes('a') || list.includes(s) || s.startsWith('b');
}
"""),
    ),
    (
        "re_m1",
        MIXED,
        3,
        _s(r"""
function parseLine(line) {
  // line.match(/x/) was the old way
  const trimmed = line.trim();
  if (!trimmed || trimmed.startsWith('#')) {
    return null;
  }
  const m = /^(\w+)=(.*)$/.exec(trimmed);
  if (!m) {
    return null;
  }
  const key = m[1];
  const value = m[2].replace(/^"|"$/g, '');
  const note = "uses new RegExp('x') nowhere";
  const parts = value.split(',');
  const numeric = new RegExp('^\\d+$');
  return { key, value, note, numeric, n: parts.length };
}
"""),
    ),
    (
        "re_m2",
        MIXED,
        2,
        _s(r"""
function slugify(title, maxLen) {
  let s = title.toLowerCase();
  s = s.replace(/[^a-z0-9]+/g, '-');
  s = s.replace('--', '-');
  // s.replace(/x/g, 'y') is not needed
  s = s.replace(/^-|-$/g, '');
  const hint = `pattern /a+/ ${maxLen}`;
  if (s.length > maxLen) {
    s = s.slice(0, maxLen);
  }
  const parts = s.split('-');
  const clean = parts.filter(p => p.length > 0);
  if (clean.length === 0) {
    return 'untitled';
  }
  return clean.join('-') + hint.length * 0;
}
"""),
    ),
    (
        "re_m3",
        MIXED,
        4,
        _s(r"""
function extract(html) {
  const out = { links: [], ids: [] };
  const linkRe = /href="([^"]+)"/g;
  let m;
  while ((m = linkRe.exec(html)) !== null) {
    out.links.push(m[1]);
  }
  for (const hit of html.matchAll(/id="(\w+)"/g)) {
    out.ids.push(hit[1]);
  }
  const text = html.replace(/<[^>]+>/g, '');
  // const bad = /unused/.test(html);
  const cleaned = text.indexOf('x') >= 0 ? text.split(/\n/) : [];
  out.text = cleaned;
  return out;
}
"""),
    ),
]

# --------------------------------------------------------------------------------------------------- short_circuit
CASES["short_circuit"] = [
    (
        "sc_p1",
        "P1_and",
        1,
        _s(r"""
function both(a, b) {
  return a && b;
}
"""),
    ),
    (
        "sc_p2",
        "P2_or",
        1,
        _s(r"""
function either(a, b) {
  return a || b;
}
"""),
    ),
    (
        "sc_p3",
        "P3_mixed_chain",
        2,
        _s(r"""
function chain(a, b, c) {
  return a && b || c;
}
"""),
    ),
    (
        "sc_p4",
        "P4_condition_three",
        2,
        _s(r"""
function allOf(a, b, c) {
  if (a && b && c) {
    return true;
  }
  return false;
}
"""),
    ),
    (
        "sc_p5",
        "P5_nullish",
        1,
        _s(r"""
function pick(a, b) {
  return a ?? b;
}
"""),
    ),
    (
        "sc_p6",
        "P6_template_hole",
        1,
        _s(r"""
function tag(a, b) {
  return `value: ${a && b}`;
}
"""),
    ),
    (
        "sc_p7",
        "P7_split_over_lines",
        2,
        _s(r"""
function split(a, b, c) {
  return a &&
    b ||
    c;
}
"""),
    ),
    (
        "sc_p8",
        "P8_logical_assignment",
        1,
        _s(r"""
function fill(o) {
  o.name ||= 'anon';
  return o;
}
"""),
    ),
    (
        "sc_f1",
        "F1_bitwise",
        0,
        _s(r"""
function bits(a, b) {
  return (a & b) | (a ^ b);
}
"""),
    ),
    (
        "sc_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text() {
  const a = "a && b || c";
  const b = `x ?? y && z`;
  return a + b;
}
"""),
    ),
    (
        "sc_f3",
        "F3_regex_literal",
        0,
        _s(r"""
function re(s) {
  return /a&&b||c/.test(s);
}
"""),
    ),
    (
        "sc_f4",
        "F4_comments",
        0,
        _s(r"""
function quiet(a) {
  // a && b || c
  /* a ?? b */
  return a;
}
"""),
    ),
    (
        "sc_f5",
        "F5_ternary_and_optional_chain",
        0,
        _s(r"""
function other(a, b) {
  const t = a ? b : 0;
  const u = a?.b;
  return [t, u];
}
"""),
    ),
    (
        "sc_f6",
        "F6_identifiers",
        0,
        _s(r"""
function names(o) {
  const andor = 1;
  const orElse = o.orElse;
  return andor + orElse;
}
"""),
    ),
    (
        "sc_f7",
        "F7_promise_all",
        0,
        _s(r"""
function gather(a, b) {
  return Promise.all([a, b]);
}
"""),
    ),
    (
        "sc_m1",
        MIXED,
        5,
        _s(r"""
function canEdit(user, doc, opts) {
  // user && doc is checked by the caller
  if (!user) {
    return false;
  }
  const admin = user.role === 'admin' || user.role === 'owner';
  const owns = doc.owner === user.id && !doc.locked;
  const label = "admin && owns || guest";
  if (admin || owns) {
    return true;
  }
  const groups = user.groups.filter(g => g.active);
  const shared = groups.some(g => doc.groups.includes(g.id));
  const level = (opts && opts.level) ?? 0;
  return shared ? level > 0 : label.length > level;
}
"""),
    ),
    (
        "sc_m2",
        MIXED,
        3,
        _s(r"""
function normalize(input, defaults) {
  const out = {};
  const keys = Object.keys(defaults);
  for (const k of keys) {
    out[k] = input[k] ?? defaults[k];
  }
  const flags = input.flags | 0;
  const both = flags & 1 && flags & 2;
  /* out.x || out.y */
  const text = `${keys.length} keys`;
  out.ready = both || text.length > 100;
  out.count = keys.length;
  out.label = text;
  delete out.tmp;
  return out;
}
"""),
    ),
    (
        "sc_m3",
        MIXED,
        2,
        _s(r"""
function validate(form) {
  const errors = [];
  if (!form.name || !form.email) {
    errors.push('missing');
  }
  const ok = form.age >= 18 && form.age <= 120;
  const note = 'a && b';
  const bits = form.mask & 3;
  while (errors.length > 3) {
    errors.pop();
  }
  const summary = errors.length + ':' + note;
  const joined = errors.join(',');
  return ok ? errors.concat(note, bits, summary, joined) : errors;
}
"""),
    ),
]

# ----------------------------------------------------------------------------------------------------- thread_sleeps
CASES["thread_sleeps"] = [
    (
        "ts_p1",
        "P1_settimeout",
        1,
        _s(r"""
function later(done) {
  setTimeout(done, 100);
}
"""),
    ),
    (
        "ts_p2",
        "P2_setinterval",
        1,
        _s(r"""
function every(tick) {
  return setInterval(tick, 1000);
}
"""),
    ),
    (
        "ts_p3",
        "P3_promise_sleep",
        1,
        _s(r"""
async function pause(ms) {
  await new Promise(resolve => setTimeout(resolve, ms));
}
"""),
    ),
    (
        "ts_p4",
        "P4_atomics_wait",
        1,
        _s(r"""
function block(i32) {
  Atomics.wait(i32, 0, 0, 50);
}
"""),
    ),
    (
        "ts_p5",
        "P5_sleep_helper",
        1,
        _s(r"""
async function slow(sleep) {
  await sleep(250);
}
"""),
    ),
    (
        "ts_p6",
        "P6_two_timeouts",
        2,
        _s(r"""
function twice(a, b) {
  setTimeout(a, 1);
  setTimeout(b, 2);
}
"""),
    ),
    (
        "ts_p7",
        "P7_window_qualified",
        1,
        _s(r"""
function viaWindow(fn) {
  return window.setTimeout(fn, 10);
}
"""),
    ),
    (
        "ts_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet() {
  // setTimeout(fn, 100); sleep(5);
  return 1;
}
"""),
    ),
    (
        "ts_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "setTimeout(fn, 10)";
  const b = `await sleep(${n})`;
  return a + b;
}
"""),
    ),
    (
        "ts_f3",
        "F3_clear_calls",
        0,
        _s(r"""
function cancel(t, i) {
  clearTimeout(t);
  clearInterval(i);
}
"""),
    ),
    (
        "ts_f4",
        "F4_identifiers",
        0,
        _s(r"""
function names(opts) {
  const timeout = opts.timeout;
  const sleeping = true;
  return timeout + sleeping + opts.setTimeoutValue;
}
"""),
    ),
    (
        "ts_f5",
        "F5_clock_family",
        0,
        _s(r"""
function clock() {
  return Date.now() + performance.now();
}
"""),
    ),
    (
        "ts_f6",
        "F6_block_comment",
        0,
        _s(r"""
function quietTwo() {
  /* setInterval(fn, 5);
     Atomics.wait(a, 0, 0, 1); */
  return 2;
}
"""),
    ),
    (
        "ts_m1",
        MIXED,
        2,
        _s(r"""
async function retry(task, attempts) {
  // setTimeout(task, 1) would not wait for the result
  let lastError;
  for (let i = 0; i < attempts; i++) {
    try {
      return await task();
    } catch (e) {
      lastError = e;
      await new Promise(r => setTimeout(r, 100 * (i + 1)));
    }
  }
  const timeout = 500;
  const note = 'sleep(timeout)';
  clearTimeout(timeout);
  if (lastError && note) {
    await sleep(timeout);
  }
  throw lastError;
}
"""),
    ),
    (
        "ts_m2",
        MIXED,
        3,
        _s(r"""
function poller(check, onDone) {
  let n = 0;
  const id = setInterval(() => {
    n += 1;
    if (check() || n > 10) {
      clearInterval(id);
      onDone(n);
    }
  }, 200);
  /* setTimeout(onDone, 0) */
  setTimeout(() => onDone(-1), 5000);
  const label = `waiting ${n}`;
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 1);
  return label;
}
"""),
    ),
    (
        "ts_m3",
        MIXED,
        1,
        _s(r"""
function debounce(fn, wait) {
  let timer = null;
  let calls = 0;
  return function () {
    if (timer) {
      clearTimeout(timer);
    }
    calls += 1;
    const args = arguments;
    timer = setTimeout(() => fn.apply(null, args), wait);
    const note = "sleep for wait ms";
    if (calls > 100) {
      calls = 0;
    }
    return note.length;
  };
}
"""),
    ),
]

# ------------------------------------------------------------------------------------------------ time_date_logic
CASES["time_date_logic"] = [
    (
        "td_p1",
        "P1_date_now",
        1,
        _s(r"""
function stamp() {
  return Date.now();
}
"""),
    ),
    (
        "td_p2",
        "P2_new_date",
        1,
        _s(r"""
function today() {
  return new Date();
}
"""),
    ),
    (
        "td_p3",
        "P3_format_call",
        1,
        _s(r"""
function iso(d) {
  return d.toISOString();
}
"""),
    ),
    (
        "td_p4",
        "P4_date_from_parts",
        1,
        _s(r"""
function epoch() {
  return new Date(1970, 0, 1);
}
"""),
    ),
    (
        "td_p5",
        "P5_duration_arithmetic",
        1,
        _s(r"""
function elapsed(start) {
  return Date.now() - start;
}
"""),
    ),
    (
        "td_p6",
        "P6_two_getters",
        2,
        _s(r"""
function ym(d) {
  return d.getFullYear() * 12 + d.getMonth();
}
"""),
    ),
    (
        "td_p7",
        "P7_performance_now",
        1,
        _s(r"""
function tick() {
  return performance.now();
}
"""),
    ),
    (
        "td_p8",
        "P8_locale_format",
        1,
        _s(r"""
function pretty(d) {
  return d.toLocaleDateString('en-US');
}
"""),
    ),
    (
        "td_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet() {
  // new Date(); Date.now(); d.getTime()
  return 1;
}
"""),
    ),
    (
        "td_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "new Date()";
  const b = `Date.now() is ${n}`;
  return a + b;
}
"""),
    ),
    (
        "td_f3",
        "F3_identifier",
        0,
        _s(r"""
function names(list) {
  const candidate = list[0];
  const dateFormat = 'yyyy';
  return validate(candidate) + dateFormat.length + update(list);
}
"""),
    ),
    (
        "td_f4",
        "F4_property_read",
        0,
        _s(r"""
function field(row) {
  return row.date + row.timestamp;
}
"""),
    ),
    (
        "td_f5",
        "F5_other_family_timers",
        0,
        _s(r"""
function timers(fn) {
  setTimeout(fn, 10);
  clearTimeout(1);
}
"""),
    ),
    (
        "td_f6",
        "F6_block_comment",
        0,
        _s(r"""
function quietTwo(d) {
  /* d.getFullYear(); performance.now(); */
  return d;
}
"""),
    ),
    (
        "td_f7",
        "F7_user_function",
        0,
        _s(r"""
function wrapper(clock) {
  return getDateString(clock) + Math.floor(clock);
}
"""),
    ),
    (
        "td_m1",
        MIXED,
        3,
        _s(r"""
function ageInDays(born, now) {
  // new Date() would make this impure
  const start = born instanceof Date ? born : new Date(born);
  const end = now || Date.now();
  const diff = end - start.getTime();
  const note = 'Date.now() - born';
  const days = Math.floor(diff / 86400000);
  const weeks = Math.floor(days / 7);
  const remainder = days % 7;
  const label = weeks + 'w' + remainder + 'd';
  if (days < 0) {
    return note.length * 0;
  }
  return { days, weeks, remainder, label };
}
"""),
    ),
    (
        "td_m2",
        MIXED,
        3,
        _s(r"""
function logLine(level, msg) {
  const d = new Date();
  const stamp = d.toISOString();
  const pad = n => String(n).padStart(2, '0');
  const text = `${level} ${stamp} ${msg}`;
  /* d.getHours() is not needed */
  const shortDate = "toLocaleDateString";
  const levels = ['debug', 'info', 'warn'];
  if (level === 'debug') {
    return shortDate + pad(1);
  }
  if (!levels.includes(level)) {
    return pad(3);
  }
  return d.getFullYear() > 2000 ? text : pad(2);
}
"""),
    ),
    (
        "td_m3",
        MIXED,
        2,
        _s(r"""
function schedule(jobs, interval) {
  const results = [];
  const t0 = performance.now();
  for (const job of jobs) {
    const row = { id: job.id, due: job.due, note: 'date' };
    if (job.due > interval) {
      results.push(row);
    }
  }
  // Date.now() intentionally avoided
  const again = results.length > 0 ? 'again' : 'idle';
  const stop = `${again}`;
  const summary = { count: results.length, mode: stop };
  summary.first = results[0];
  return { results, summary, t: new Date(t0) };
}
"""),
    ),
]


# Reviewer additions (added_after_run): a blind reviewer read only the contracts and the case files above.
ADDED["args"] = [
    (
        "rv_args_1",
        "RV_expression_methods_and_block_headers",
        4,
        _s(r"""
function dispatch(kind) {
  const handlers = {
    run(job, retries) {
      return job + retries;
    },
    stop: function (reason) {
      return reason;
    },
  };
  try {
    switch (kind) {
      case 'a':
        return handlers.run(1, 2);
    }
  } catch (err) {
    while (kind) {
      return handlers.stop(err);
    }
  }
}
"""),
    )
]
ADDED["bitwise_ops"] = [
    (
        "rv_bit_1",
        "RV_bigint_shift_and_indexof_complement",
        2,
        _s(r"""
function probe(list, x, big) {
  const found = ~list.indexOf(x);
  const wide = big << 3n;
  const power = x ** 2;
  const gt = x >= 2 && x <= 4 || x > 1;
  const re = /[|&^~]+/g;
  return [found, wide, power, gt, re, ...list];
}
"""),
    )
]
ADDED["branch"] = [
    (
        "rv_branch_1",
        "RV_for_await_and_keyword_properties",
        1,
        _s(r"""
async function drain(stream, obj) {
  const key = Symbol.for('k');
  const c = obj.case + obj.default;
  for await (const chunk of stream) {
    obj.n += chunk.length;
  }
  return key + c;
}
"""),
    )
]
ADDED["closures"] = [
    (
        "rv_cl_1",
        "RV_class_field_and_default_param_arrow",
        2,
        _s(r"""
class Hub {
  handler = (evt) => evt.type;
  attach(target, cb = () => null) {
    async function named(x) {
      return x;
    }
    function* walk(list) {
      yield* list;
    }
    const o = { function: 1 };
    return [named, walk, cb, o.function];
  }
}
"""),
    )
]
ADDED["debug_prints"] = [
    (
        "rv_dp_1",
        "RV_bracket_console_and_timeEnd",
        2,
        _s(r"""
function trace(items, ok) {
  debugger;
  items.forEach(console.log);
  const tty = process.stdout.isTTY;
  console['error'](ok);
  console.timeEnd('run');
  return tty;
}
"""),
    )
]
ADDED["doc"] = [
    (
        "rv_doc_1",
        "RV_class_and_field_doc_with_empty_star_comment",
        2,
        _s(r"""
/**
 * Config holder.
 * @class
 */
class Config {
  /** @type {number} */
  size = 1;
}

function stub() {
  /**/
  return 1;
}
"""),
    )
]
ADDED["io"] = [
    (
        "rv_io_1",
        "RV_readdir_exists_vs_url_and_property",
        2,
        _s(r"""
function scan(dir, o) {
  const names = fs.readdirSync(dir);
  const ok = fs.existsSync(dir + '/x');
  const u = new URL('http://example.test/a');
  const mode = fs.constants.R_OK;
  o.fetch = null;
  return [names, ok, u, mode];
}
"""),
    )
]
ADDED["panics_and_aborts"] = [
    (
        "rv_pa_1",
        "RV_braceless_throw_vs_promise_reject_and_keys",
        1,
        _s(r"""
function gate(ok, reject) {
  if (!ok) throw new Error('closed');
  const p = Promise.reject(new Error('later'));
  reject(new Error('never thrown'));
  const o = { throw: 1, exit: 2 };
  return [p, o.throw, o.exit];
}
"""),
    )
]
ADDED["regex_execution"] = [
    (
        "rv_re_1",
        "RV_replaceAll_regex_and_RegExp_call_vs_division",
        2,
        _s(r"""
function fold(s, total, count) {
  const avg = total / count / 2;
  const out = s.replaceAll(/\s+/g, ' ');
  const tag = RegExp('^#');
  return [avg, out, tag];
}
"""),
    )
]
ADDED["short_circuit"] = [
    (
        "rv_sc_1",
        "RV_logical_assign_arrow_vs_double_negation",
        3,
        _s(r"""
function settle(o, a, b) {
  o.ok &&= a;
  o.bad ||= !!b;
  const mask = a & b | 1;
  const f = () => a || b;
  return [o, mask, f, !a, !!b];
}
"""),
    )
]
ADDED["thread_sleeps"] = [
    (
        "rv_ts_1",
        "RV_qualified_timers_vs_deferrals",
        2,
        _s(r"""
function defer(fn) {
  setImmediate(fn);
  process.nextTick(fn);
  queueMicrotask(fn);
  const t = globalThis.setTimeout(fn, 0);
  const u = self.setInterval(fn, 5);
  return [t, u];
}
"""),
    )
]
ADDED["time_date_logic"] = [
    (
        "rv_td_1",
        "RV_Date_UTC_hrtime_vs_instanceof",
        2,
        _s(r"""
function span(a, b) {
  const isDate = a instanceof Date;
  const when = Date.UTC(2020, 0, 1);
  const hr = process.hrtime();
  const lastUpdate = b.updatedAt;
  return [isDate, when, hr, lastUpdate];
}
"""),
    )
]


# ------------------------------------------------------------------------------------------------------- harness


def _all():
    for book in (CASES, ADDED):
        for fam, cases in book.items():
            for cid, cls, k, code in cases:
                yield fam, cid, cls, k, code


def _params():
    out = []
    for fam, cid, _cls, k, code in _all():
        marks = []
        if cid in XFAIL:
            marks.append(pytest.mark.xfail(strict=True, reason=XFAIL[cid]))
        out.append(pytest.param(fam, k, code, id=cid, marks=marks))
    return out


@pytest.mark.parametrize(("family", "k", "code"), _params())
def test_holdout_case(family, k, code):
    assert run_snippet(LANGUAGE, family, code) == k


def test_every_snippet_parses_with_tree_sitter():
    parser = get_parser(LANGUAGE)
    bad = [cid for _f, cid, _c, _k, code in _all() if parser.parse(code.encode("utf-8")).root_node.has_error]
    assert not bad, bad


def test_case_set_shape():
    ids = [cid for _f, cid, *_ in _all()]
    assert len(ids) == len(set(ids))
    assert set(XFAIL) <= set(ids)
    for fam, cases in CASES.items():
        plants = [c for c in cases if c[2] >= 1 and c[1] != MIXED]
        fakeouts = [c for c in cases if c[2] == 0]
        mixed = [c for c in cases if c[1] == MIXED]
        assert len(plants) >= 5, fam
        assert len(fakeouts) >= 5, fam
        assert len(mixed) >= 3, fam
        assert all(len(c[3].splitlines()) >= 15 for c in mixed), fam
