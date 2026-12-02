# ruff: noqa: S101
"""SOP-004 HOLDOUT case set for javascript, part 2: the remaining families.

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
    "sf_m1": "https://github.com/squid-protocol/gitgalaxy/issues/9859",
    "sf_m3": "https://github.com/squid-protocol/gitgalaxy/issues/9859",
    "rv_sf_1": "https://github.com/squid-protocol/gitgalaxy/issues/9859",
    "sf_f5": "https://github.com/squid-protocol/gitgalaxy/issues/9932",
    "ev_p7": "https://github.com/squid-protocol/gitgalaxy/issues/9934",
    "ev_p8": "https://github.com/squid-protocol/gitgalaxy/issues/9934",
    "ev_m1": "https://github.com/squid-protocol/gitgalaxy/issues/9934",
    "rv_ev_1": "https://github.com/squid-protocol/gitgalaxy/issues/9934",
    "ev_p3": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "ev_m2": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "li_f5": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "li_m3": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "sf_f3": "https://github.com/squid-protocol/gitgalaxy/issues/9930",
    "rv_sm_1": "https://github.com/squid-protocol/gitgalaxy/issues/9935",
    "rv_te_1": "https://github.com/squid-protocol/gitgalaxy/issues/9936",
    "cu_p8": "owner-question: is DOM removeChild cleanup (removal from a live container) or state_mutation",
    "rf_p5": "owner-question: are eval and new Function reflection (code-generation form) or only high_risk_execution's",
    "rf_p7": "owner-question: are eval and new Function reflection (code-generation form) or only high_risk_execution's",
    "rf_m3": "owner-question: are eval and new Function reflection (code-generation form) or only high_risk_execution's",
    "sf_p3": "owner-question: is node assert.ok/assert.strictEqual safety (runtime assertion) or test (framework assertion)",
    "sf_p6": "owner-question: is Object.freeze a safety hardening instruction or only immutability_locks'",
    "sf_m2": "owner-question: is Object.freeze a safety hardening instruction or only immutability_locks'",
    "ev_f4": "owner-question: is a listener registration (emitter.on) also an events site (signal-connect form) or listeners' alone",
    "sb_p7": "owner-question: is loose equality (==) a safety_bypasses site (the rule counts it; the sentence lists suppressions, swallowed errors, escape hatches)",
    "sb_p8": "owner-question: is rejectUnauthorized: false a bypass of a check the language or its tooling enforces",
    "rv_rf_1": "owner-question: is Object.assign reflection (dynamic member assignment) or an ordinary copy",
}

# ------------------------------------------------------------------------------------------------------- cleanup
CASES["cleanup"] = [
    (
        "cu_p1",
        "P1_unlink",
        1,
        _s(r"""
function drop(p) {
  fs.unlinkSync(p);
}
"""),
    ),
    (
        "cu_p2",
        "P2_close_handle",
        1,
        _s(r"""
function shut(conn) {
  conn.close();
}
"""),
    ),
    (
        "cu_p3",
        "P3_clear_timer",
        1,
        _s(r"""
function stop(timer) {
  clearTimeout(timer);
}
"""),
    ),
    (
        "cu_p4",
        "P4_finally_region",
        1,
        _s(r"""
function guarded(job) {
  try {
    return job.run();
  } finally {
    job.done = true;
  }
}
"""),
    ),
    (
        "cu_p5",
        "P5_destroy",
        1,
        _s(r"""
function kill(stream) {
  stream.destroy();
}
"""),
    ),
    (
        "cu_p6",
        "P6_rm_tree",
        1,
        _s(r"""
function wipe(dir) {
  fs.rmSync(dir, { recursive: true, force: true });
}
"""),
    ),
    (
        "cu_p7",
        "P7_two_closes",
        2,
        _s(r"""
function both(a, b) {
  a.close();
  b.close();
}
"""),
    ),
    (
        "cu_p8",
        "P8_remove_child",
        1,
        _s(r"""
function detach(parent, el) {
  parent.removeChild(el);
}
"""),
    ),
    (
        "cu_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(conn) {
  // conn.close(); clearTimeout(t); fs.unlinkSync(p);
  return conn;
}
"""),
    ),
    (
        "cu_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "conn.close()";
  const b = `stream.destroy(${n})`;
  return a + b;
}
"""),
    ),
    (
        "cu_f3",
        "F3_identifier",
        0,
        _s(r"""
function names(o) {
  const closeness = 1;
  const isClosed = o.isClosed;
  return enclose(closeness) + disclose(isClosed);
}
"""),
    ),
    (
        "cu_f4",
        "F4_method_declarations",
        0,
        _s(r"""
class Resource {
  close() {
    return 1;
  }
  destroy() {
    return 2;
  }
  dispose() {
    return 3;
  }
}
"""),
    ),
    (
        "cu_f5",
        "F5_property_write_and_read",
        0,
        _s(r"""
function flag(o) {
  o.closed = true;
  return o.destroyed;
}
"""),
    ),
    (
        "cu_f6",
        "F6_other_family",
        0,
        _s(r"""
function other(emitter) {
  console.log('close');
  emitter.emit('close');
  process.exit(0);
}
"""),
    ),
    (
        "cu_f7",
        "F7_block_comment",
        0,
        _s(r"""
function quietTwo(conn) {
  /* conn.destroy();
     clearInterval(i); */
  return conn;
}
"""),
    ),
    (
        "cu_m1",
        MIXED,
        4,
        _s(r"""
async function withTempFile(pool, work) {
  const conn = await pool.acquire();
  const tmp = '/tmp/work-' + conn.id;
  const timer = setTimeout(() => work.cancel(), 5000);
  // conn.close() runs in the finally block below
  try {
    fs.writeFileSync(tmp, 'start');
    const out = await work.run(conn, tmp);
    const note = 'clearTimeout(timer)';
    return { out, note, closed: conn.isClosed };
  } finally {
    clearTimeout(timer);
    conn.close();
    fs.unlinkSync(tmp);
  }
}
"""),
    ),
    (
        "cu_m2",
        MIXED,
        3,
        _s(r"""
function shutdown(server, sockets, timers) {
  const report = { closed: 0, timers: 0 };
  for (const s of sockets) {
    if (s.connected) {
      s.destroy();
      report.closed += 1;
    }
  }
  for (const t of timers) {
    clearInterval(t);
    report.timers += 1;
  }
  const text = "server.close()";
  /* server.destroy() is a no-op here */
  server.listening = false;
  server.close();
  return { report, text };
}
"""),
    ),
    (
        "cu_m3",
        MIXED,
        2,
        _s(r"""
class Session {
  constructor(socket) {
    this.socket = socket;
    this.open = true;
  }

  close() {
    const wasOpen = this.open;
    this.open = false;
    if (wasOpen) {
      this.socket.flush();
    }
    return wasOpen;
  }

  purge(dir) {
    // fs.rmSync(dir) used to be here
    const label = `purging ${dir}`;
    fs.rmSync(dir, { recursive: true });
    this.socket.destroy();
    return label;
  }
}
"""),
    ),
]

# -------------------------------------------------------------------------------------------------------- events
CASES["events"] = [
    (
        "ev_p1",
        "P1_emit",
        1,
        _s(r"""
function ready(emitter) {
  emitter.emit('ready');
}
"""),
    ),
    (
        "ev_p2",
        "P2_dispatch_event",
        1,
        _s(r"""
function notify(el) {
  el.dispatchEvent(new CustomEvent('changed', { detail: 1 }));
}
"""),
    ),
    (
        "ev_p3",
        "P3_bus_construction",
        1,
        _s(r"""
function makeBus(EventEmitter) {
  const bus = new EventEmitter();
  return bus;
}
"""),
    ),
    (
        "ev_p4",
        "P4_two_emits",
        2,
        _s(r"""
function pair(socket) {
  socket.emit('a');
  socket.emit('b', 1);
}
"""),
    ),
    (
        "ev_p5",
        "P5_post_message",
        1,
        _s(r"""
function share(channel, data) {
  channel.postMessage(data);
}
"""),
    ),
    (
        "ev_p6",
        "P6_broadcast_channel",
        1,
        _s(r"""
function open() {
  return new BroadcastChannel('updates');
}
"""),
    ),
    (
        "ev_p7",
        "P7_store_dispatch",
        1,
        _s(r"""
function increment(store) {
  store.dispatch({ type: 'inc' });
}
"""),
    ),
    (
        "ev_p8",
        "P8_publish",
        1,
        _s(r"""
function announce(bus, msg) {
  bus.publish('topic.news', msg);
}
"""),
    ),
    (
        "ev_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(e) {
  // e.emit('x'); store.dispatch(a); channel.postMessage(m)
  return e;
}
"""),
    ),
    (
        "ev_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "emitter.emit('ready')";
  const b = `bus.publish(${n})`;
  return a + b;
}
"""),
    ),
    (
        "ev_f3",
        "F3_identifier",
        0,
        _s(r"""
function names(o) {
  const emitted = o.emitCount;
  const dispatcher = o.dispatcher;
  return submit(emitted) + remit(dispatcher);
}
"""),
    ),
    (
        "ev_f4",
        "F4_listener_side",
        0,
        _s(r"""
function listen(emitter, el, h) {
  emitter.on('x', h);
  el.addEventListener('click', h);
}
"""),
    ),
    (
        "ev_f5",
        "F5_declarations_named_emit",
        0,
        _s(r"""
function emit(x) {
  return x;
}

function dispatchAll(list) {
  return list.length;
}
"""),
    ),
    (
        "ev_f6",
        "F6_other_family",
        0,
        _s(r"""
function other(list) {
  console.log('event');
  list.push({ type: 'event' });
  return list.length;
}
"""),
    ),
    (
        "ev_f7",
        "F7_block_comment",
        0,
        _s(r"""
function quietTwo(e) {
  /* e.dispatchEvent(ev);
     bus.publish('x', 1); */
  return e;
}
"""),
    ),
    (
        "ev_m1",
        MIXED,
        3,
        _s(r"""
function saveOrder(order, bus, store) {
  // bus.emit('saved') once the write is confirmed
  const errors = [];
  if (!order.items.length) {
    errors.push('empty');
  }
  if (errors.length) {
    bus.emit('invalid', errors);
    return false;
  }
  const emitted = order.items.length;
  const note = "store.dispatch(order)";
  store.dispatch({ type: 'order/saved', order });
  bus.on('retry', () => order.retry());
  if (emitted > 5) {
    bus.publish('orders.big', order);
  }
  return note.length > 0;
}
"""),
    ),
    (
        "ev_m2",
        MIXED,
        2,
        _s(r"""
class Clock {
  constructor(EventEmitter) {
    this.events = new EventEmitter();
    this.ticks = 0;
  }

  tick() {
    this.ticks += 1;
    /* this.events.emit('tick', this.ticks) */
    const label = `tick ${this.ticks}`;
    this.events.emit('tick', label);
    return this.ticks;
  }

  onTick(handler) {
    this.events.on('tick', handler);
  }
}
"""),
    ),
    (
        "ev_m3",
        MIXED,
        3,
        _s(r"""
function syncTabs(state, name) {
  const channel = new BroadcastChannel('tabs-' + name);
  channel.postMessage({ type: 'hello', state });
  const dispatcherName = 'dispatchEvent';
  const ev = new Event('synced');
  window.dispatchEvent(ev);
  // channel.postMessage({ type: 'bye' });
  if (state.debug) {
    console.log(dispatcherName);
  }
  channel.onmessage = null;
  const peers = state.peers || [];
  const count = peers.length;
  const tag = count > 0 ? 'multi' : 'solo';
  return { channel, tag };
}
"""),
    ),
]

# ----------------------------------------------------------------------------------------------------- listeners
CASES["listeners"] = [
    (
        "li_p1",
        "P1_add_event_listener",
        1,
        _s(r"""
function wire(el, h) {
  el.addEventListener('click', h);
}
"""),
    ),
    (
        "li_p2",
        "P2_on",
        1,
        _s(r"""
function tap(emitter, h) {
  emitter.on('data', h);
}
"""),
    ),
    (
        "li_p3",
        "P3_once",
        1,
        _s(r"""
function waitEnd(stream, h) {
  stream.once('end', h);
}
"""),
    ),
    (
        "li_p4",
        "P4_process_signal",
        1,
        _s(r"""
function onInterrupt(cleanup) {
  process.on('SIGINT', cleanup);
}
"""),
    ),
    (
        "li_p5",
        "P5_subscribe",
        1,
        _s(r"""
function follow(obs, fn) {
  return obs.subscribe(fn);
}
"""),
    ),
    (
        "li_p6",
        "P6_two_registrations",
        2,
        _s(r"""
function twice(a, b, f, g) {
  a.on('x', f);
  b.on('y', g);
}
"""),
    ),
    (
        "li_p7",
        "P7_add_listener",
        1,
        _s(r"""
function legacy(emitter, h) {
  emitter.addListener('change', h);
}
"""),
    ),
    (
        "li_p8",
        "P8_window_qualified",
        1,
        _s(r"""
function resize(h) {
  window.addEventListener('resize', h, { passive: true });
}
"""),
    ),
    (
        "li_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(el) {
  // el.addEventListener('click', h); emitter.on('x', f);
  return el;
}
"""),
    ),
    (
        "li_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "el.addEventListener('click', h)";
  const b = `stream.once(${n})`;
  return a + b;
}
"""),
    ),
    (
        "li_f3",
        "F3_removal",
        0,
        _s(r"""
function unwire(el, emitter, h) {
  el.removeEventListener('click', h);
  emitter.off('x', h);
}
"""),
    ),
    (
        "li_f4",
        "F4_identifier",
        0,
        _s(r"""
function names(o) {
  const once = 1;
  const subscribers = o.subscribers;
  o.unsubscribe();
  return onClick(once) + subscribers.length;
}
"""),
    ),
    (
        "li_f5",
        "F5_property_not_call",
        0,
        _s(r"""
function props(cfg) {
  cfg.on = true;
  const flag = cfg.once;
  return { on: flag };
}
"""),
    ),
    (
        "li_f6",
        "F6_emit_side",
        0,
        _s(r"""
function fire(emitter) {
  emitter.emit('data', 1);
}
"""),
    ),
    (
        "li_f7",
        "F7_block_comment",
        0,
        _s(r"""
function quietTwo(s) {
  /* s.subscribe(fn);
     process.on('exit', f); */
  return s;
}
"""),
    ),
    (
        "li_m1",
        MIXED,
        4,
        _s(r"""
function bootstrap(server, app, log) {
  // server.on('error', log) is registered by the framework
  server.on('listening', () => log('up'));
  server.once('close', () => log('down'));
  process.on('SIGTERM', () => server.close());
  const onceDone = false;
  const text = "app.subscribe(fn)";
  server.off('listening', log);
  app.emit('boot', text);
  const status = { up: false, down: false };
  const tick = () => log(status);
  if (onceDone) {
    tick();
    return null;
  }
  return app.store.subscribe(() => log('state'));
}
"""),
    ),
    (
        "li_m2",
        MIXED,
        3,
        _s(r"""
class Panel {
  constructor(root) {
    this.root = root;
    this.handlers = [];
  }

  mount() {
    this.root.addEventListener('click', e => this.click(e));
    window.addEventListener('keydown', e => this.key(e));
    /* this.root.addEventListener('focus', f) */
    const subscribers = this.handlers.length;
    this.root.removeEventListener('blur', this.blur);
    return subscribers;
  }

  watch(store) {
    return store.subscribe(s => (this.state = s));
  }
}
"""),
    ),
    (
        "li_m3",
        MIXED,
        2,
        _s(r"""
function pipe(readable, writable, done) {
  const onData = chunk => writable.write(chunk);
  readable.on('data', onData);
  // readable.on('end', done)
  readable.removeListener('data', onData);
  const text = `readable.once('close')`;
  readable.once('error', done);
  if (readable.on) {
    writable.cork();
  }
  const sizes = [text.length, onData.length];
  const total = sizes.reduce((a, b) => a + b, 0);
  const info = { total, sizes };
  return info;
}
"""),
    ),
]

# ----------------------------------------------------------------------------------------- reflection_metaprogramming
CASES["reflection_metaprogramming"] = [
    (
        "rf_p1",
        "P1_reflect_has",
        1,
        _s(r"""
function has(o, k) {
  return Reflect.has(o, k);
}
"""),
    ),
    (
        "rf_p2",
        "P2_get_prototype",
        1,
        _s(r"""
function parent(o) {
  return Object.getPrototypeOf(o);
}
"""),
    ),
    (
        "rf_p3",
        "P3_define_property",
        1,
        _s(r"""
function hide(o) {
  Object.defineProperty(o, 'secret', { value: 1, enumerable: false });
}
"""),
    ),
    (
        "rf_p4",
        "P4_proxy",
        1,
        _s(r"""
function wrap(target, handler) {
  return new Proxy(target, handler);
}
"""),
    ),
    (
        "rf_p5",
        "P5_eval",
        1,
        _s(r"""
function run(code) {
  return eval(code);
}
"""),
    ),
    (
        "rf_p6",
        "P6_two_reflect_gets",
        2,
        _s(r"""
function both(a, b) {
  return Reflect.get(a, 'x') + Reflect.get(b, 'y');
}
"""),
    ),
    (
        "rf_p7",
        "P7_function_constructor",
        1,
        _s(r"""
function compile() {
  return new Function('a', 'b', 'return a + b');
}
"""),
    ),
    (
        "rf_p8",
        "P8_own_property_names",
        1,
        _s(r"""
function names(o) {
  return Object.getOwnPropertyNames(o);
}
"""),
    ),
    (
        "rf_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(o) {
  // Reflect.get(o, 'x'); eval(code); new Proxy(a, b)
  return o;
}
"""),
    ),
    (
        "rf_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "Object.getPrototypeOf(o)";
  const b = `eval(${n})`;
  return a + b;
}
"""),
    ),
    (
        "rf_f3",
        "F3_identifier",
        0,
        _s(r"""
function names(o) {
  const reflection = 1;
  const retrieval = o.retrieval;
  return reflectance(reflection) + evaluate(retrieval) + o.Proxyish;
}
"""),
    ),
    (
        "rf_f4",
        "F4_near_miss_plain_builtins",
        0,
        _s(r"""
function plain(o) {
  return JSON.stringify(o) + Math.max(1, 2) + String(o);
}
"""),
    ),
    (
        "rf_f5",
        "F5_shadowing",
        0,
        _s(r"""
function shadow() {
  const calc = {
    eval(x) {
      return x;
    },
  };
  return calc.eval(1);
}
"""),
    ),
    (
        "rf_f6",
        "F6_block_comment",
        0,
        _s(r"""
function quietTwo(o) {
  /* Object.defineProperty(o, 'x', {});
     new Function('return 1'); */
  return o;
}
"""),
    ),
    (
        "rf_f7",
        "F7_declared_names",
        0,
        _s(r"""
function evalExpr(expr) {
  return expr.length;
}

function reflectOn(thing) {
  return evalExpr(thing);
}
"""),
    ),
    (
        "rf_m1",
        MIXED,
        3,
        _s(r"""
function cloneShape(source, target) {
  // Object.getPrototypeOf(source) was used before
  const proto = Object.getPrototypeOf(source);
  const keys = Object.getOwnPropertyNames(source);
  for (const key of keys) {
    const desc = Object.getOwnPropertyDescriptor(source, key);
    if (desc && desc.enumerable) {
      target[key] = source[key];
    }
  }
  const note = "Reflect.ownKeys(source)";
  const label = JSON.stringify(keys);
  const ok = proto !== null && note.length > 0;
  return ok ? label : '';
}
"""),
    ),
    (
        "rf_m2",
        MIXED,
        3,
        _s(r"""
function watched(target, log) {
  const handler = {
    get(t, prop) {
      log.push(prop);
      return Reflect.get(t, prop);
    },
    has(t, prop) {
      return prop in t;
    },
  };
  const evaluated = 'eval(target)';
  /* new Proxy(target, handler2) */
  const proxy = new Proxy(target, handler);
  const hit = Reflect.has(proxy, 'x');
  return hit ? proxy : evaluated;
}
"""),
    ),
    (
        "rf_m3",
        MIXED,
        2,
        _s(r"""
function template(src, ctx) {
  const names = Object.keys(ctx);
  const values = names.map(n => ctx[n]);
  const body = 'return `' + src + '`;';
  // const fn = new Function(...names, body);
  const fn = new Function(...names, body);
  const retry = () => fn(...values);
  const result = retry();
  const text = `eval is not used: ${result}`;
  const meta = { names, count: values.length };
  if (meta.count === 0) {
    return text;
  }
  return eval('1 + 1') > 0 ? text : result;
}
"""),
    ),
]

# ----------------------------------------------------------------------------------------------------------- safety
CASES["safety"] = [
    (
        "sf_p1",
        "P1_try_finally",
        1,
        _s(r"""
function open(job) {
  try {
    return job.run();
  } finally {
    job.done = true;
  }
}
"""),
    ),
    (
        "sf_p2",
        "P2_try_catch",
        2,
        _s(r"""
function parse(text) {
  try {
    return JSON.parse(text);
  } catch (e) {
    return null;
  }
}
"""),
    ),
    (
        "sf_p3",
        "P3_assert",
        1,
        _s(r"""
function positive(n) {
  assert.ok(n > 0);
  return n;
}
"""),
    ),
    (
        "sf_p4",
        "P4_optional_and_nullish",
        2,
        _s(r"""
function name(user, fallback) {
  const first = user?.profile;
  return first ?? fallback;
}
"""),
    ),
    (
        "sf_p5",
        "P5_promise_catch",
        1,
        _s(r"""
function load(fetchIt, handle) {
  return fetchIt().catch(handle);
}
"""),
    ),
    (
        "sf_p6",
        "P6_freeze",
        1,
        _s(r"""
function lock(config) {
  return Object.freeze(config);
}
"""),
    ),
    (
        "sf_p7",
        "P7_validation_call",
        1,
        _s(r"""
function check(n) {
  return Number.isNaN(n) ? 0 : n;
}
"""),
    ),
    (
        "sf_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(x) {
  // try { f(); } catch (e) {} assert(x); a?.b ?? c
  return x;
}
"""),
    ),
    (
        "sf_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "try { } catch (e) { } assert(x)";
  const b = `a ?? b ${n}`;
  return a + b;
}
"""),
    ),
    (
        "sf_f3",
        "F3_identifier",
        0,
        _s(r"""
function names(o) {
  const trying = 1;
  const catchAll = o.catchAll;
  retry(trying);
  return tryParse(catchAll) + o.assertion + o.try;
}
"""),
    ),
    (
        "sf_f4",
        "F4_raise_is_not_handle",
        0,
        _s(r"""
function raise(x) {
  if (!x) {
    throw new Error('x');
  }
  return x;
}
"""),
    ),
    (
        "sf_f5",
        "F5_ternary_with_decimal",
        0,
        _s(r"""
function half(x) {
  return x ?.5 : 1;
}
"""),
    ),
    (
        "sf_f6",
        "F6_logical_operators",
        0,
        _s(r"""
function logic(a, b) {
  return a || b && !a;
}
"""),
    ),
    (
        "sf_f7",
        "F7_block_comment",
        0,
        _s(r"""
function quietTwo(x) {
  /* try { } catch (e) { }
     Object.freeze(x); */
  return x;
}
"""),
    ),
    (
        "sf_m1",
        MIXED,
        5,
        _s(r"""
async function loadProfile(api, id, cache) {
  const key = 'profile:' + id;
  const cached = cache?.get(key);
  if (cached) return cached;
  let data;
  try {
    data = await api.fetch(id);
  } catch (err) {
    console.error('profile failed', err);
    return null;
  } finally {
    cache.touch(key);
  }
  const name = data.name ?? 'anonymous';
  const note = 'try { } catch (e) { } ?. ??';
  // try { again() } catch (e) {}
  assert(data.id === id);
  return { name, note };
}
"""),
    ),
    (
        "sf_m2",
        MIXED,
        5,
        _s(r"""
function configure(raw) {
  const defaults = { retries: 3, verbose: false };
  let parsed = {};
  try {
    parsed = JSON.parse(raw);
  } catch (e) {
    parsed = {};
  }
  const retries = parsed.retries ?? defaults.retries;
  const verbose = parsed.verbose || defaults.verbose;
  const label = "catch (e) { } try {";
  if (Number.isNaN(retries)) {
    throw new Error('retries must be numeric');
  }
  /* Object.freeze would go here */
  return Object.freeze({ retries, verbose, label });
}
"""),
    ),
    (
        "sf_m3",
        MIXED,
        5,
        _s(r"""
function startJob(job, onError) {
  const started = job.run()
    .then(result => result.value)
    .catch(onError);
  const speculative = job.peek?.();
  const tries = 'try again later';
  const retry = () => job.run();
  const catchAll = e => onError(e);
  process.on('uncaughtException', catchAll);
  if (job.priority > 5) {
    return started;
  }
  const meta = { started, tries };
  if (meta.tries.length === 0) {
    return null;
  }
  return speculative ?? retry() ?? tries;
}
"""),
    ),
]

# ------------------------------------------------------------------------------------------------- safety_bypasses
CASES["safety_bypasses"] = [
    (
        "sb_p1",
        "P1_eslint_disable_next_line",
        1,
        _s(r"""
// eslint-disable-next-line no-unused-vars
function legacy(a, b) {
  return a;
}
"""),
    ),
    (
        "sb_p2",
        "P2_eslint_block_disable",
        1,
        _s(r"""
/* eslint-disable no-console */
function noisy(x) {
  console.log(x);
}
"""),
    ),
    (
        "sb_p3",
        "P3_ts_ignore",
        1,
        _s(r"""
function poke(o) {
  // @ts-ignore
  return o.hidden.value;
}
"""),
    ),
    (
        "sb_p4",
        "P4_empty_catch",
        1,
        _s(r"""
function quietly(fn) {
  try {
    fn();
  } catch (e) {}
}
"""),
    ),
    (
        "sb_p5",
        "P5_swallowing_promise_catch",
        1,
        _s(r"""
function fireAndForget(job) {
  job.start().catch(() => {});
}
"""),
    ),
    (
        "sb_p6",
        "P6_ts_nocheck",
        1,
        _s(r"""
// @ts-nocheck
function loose(x) {
  return x.anything.goes;
}
"""),
    ),
    (
        "sb_p7",
        "P7_two_directives",
        2,
        _s(r"""
function twice(a) {
  // eslint-disable-next-line eqeqeq
  const x = a == 1;
  // @ts-expect-error
  return x.value;
}
"""),
    ),
    (
        "sb_p8",
        "P8_tls_off",
        1,
        _s(r"""
function agent(https) {
  return new https.Agent({ rejectUnauthorized: false });
}
"""),
    ),
    (
        "sb_f1",
        "F1_plain_comment",
        0,
        _s(r"""
function prose(x) {
  // we do not disable the linter or ignore types here
  return x;
}
"""),
    ),
    (
        "sb_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "// @ts-ignore";
  const b = `/* eslint-disable */ ${n}`;
  return a + b;
}
"""),
    ),
    (
        "sb_f3",
        "F3_handled_catch",
        0,
        _s(r"""
function handled(fn, log) {
  try {
    fn();
  } catch (e) {
    log(e);
  }
}
"""),
    ),
    (
        "sb_f4",
        "F4_rethrow",
        0,
        _s(r"""
function again(fn) {
  try {
    fn();
  } catch (e) {
    throw e;
  }
}
"""),
    ),
    (
        "sb_f5",
        "F5_reenable_directive",
        0,
        _s(r"""
/* eslint-enable no-console */
function back(x) {
  return x;
}
"""),
    ),
    (
        "sb_f6",
        "F6_promise_catch_handler",
        0,
        _s(r"""
function report(job, onError) {
  job.start().catch(onError);
  job.stop().catch(err => console.error(err));
}
"""),
    ),
    (
        "sb_f7",
        "F7_secure_tls",
        0,
        _s(r"""
function secure(https) {
  return new https.Agent({ rejectUnauthorized: true });
}
"""),
    ),
    (
        "sb_m1",
        MIXED,
        4,
        _s(r"""
// eslint-disable-next-line no-unused-vars
function legacySync(path, cb) {
  let result = null;
  try {
    result = readSomething(path);
  } catch (e) {}
  // @ts-ignore
  result.extra = 1;
  const note = '// eslint-disable-line';
  /* eslint-disable no-console */
  console.log(result);
  /* eslint-enable no-console */
  if (note.length > 0) {
    cb(null, result);
  }
  return result;
}
"""),
    ),
    (
        "sb_m2",
        MIXED,
        3,
        _s(r"""
function fire(job, onError) {
  job.start().catch(() => {});
  job.log().catch(err => console.error(err));
  try {
    job.stop();
  } catch (e) {
    throw e;
  }
  try {
    job.reset();
  } catch (_) {
    /* ignore */
  }
  // @ts-expect-error legacy shape
  job.legacy = true;
  const text = "@ts-ignore";
  return text.length > 0 ? onError : null;
}
"""),
    ),
    (
        "sb_m3",
        MIXED,
        3,
        _s(r"""
function emit(x, sink) {
  sink.write(x); // eslint-disable-line no-console
  // the eslint-enable comment below is not a bypass
  /* eslint-enable */
  const words = 'eslint-disable and @ts-ignore are only words here';
  let value = null;
  try {
    value = sink.read();
  } catch (e) {}
  /* eslint-disable */
  const out = value || words;
  try {
    sink.flush();
  } catch (err) {
    sink.fail(err);
  }
  return out;
}
"""),
    ),
]

# ----------------------------------------------------------------------------------------------- state_mutation
CASES["state_mutation"] = [
    (
        "sm_p1",
        "P1_reassign",
        1,
        _s(r"""
function bump(count) {
  count = count + 1;
  return count;
}
"""),
    ),
    (
        "sm_p2",
        "P2_compound_member",
        1,
        _s(r"""
function add(self, n) {
  self.total += n;
}
"""),
    ),
    (
        "sm_p3",
        "P3_increment",
        1,
        _s(r"""
function next(counter) {
  counter++;
  return counter;
}
"""),
    ),
    (
        "sm_p4",
        "P4_array_push",
        1,
        _s(r"""
function collect(state, item) {
  state.items.push(item);
}
"""),
    ),
    (
        "sm_p5",
        "P5_map_set",
        1,
        _s(r"""
function remember(cache, k, v) {
  cache.set(k, v);
}
"""),
    ),
    (
        "sm_p6",
        "P6_computed_member",
        1,
        _s(r"""
function store(obj, key, value) {
  obj[key] = value;
}
"""),
    ),
    (
        "sm_p7",
        "P7_three_statements",
        3,
        _s(r"""
function churn(a, b, c) {
  a = 1;
  b += 2;
  c--;
  return a + b + c;
}
"""),
    ),
    (
        "sm_p8",
        "P8_destructuring_swap",
        1,
        _s(r"""
function swap(a, b) {
  [a, b] = [b, a];
  return [a, b];
}
"""),
    ),
    (
        "sm_f1",
        "F1_declarations",
        0,
        _s(r"""
function declare() {
  let x = 5;
  const o = { a: 1 };
  var z;
  return x + o.a;
}
"""),
    ),
    (
        "sm_f2",
        "F2_comparisons",
        0,
        _s(r"""
function compare(a, b) {
  return a == b || a === b || a >= b || a <= b || a != b;
}
"""),
    ),
    (
        "sm_f3",
        "F3_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "state.count = 0; x += 1; list.push(2)";
  const b = `a.b = ${n}`;
  return a + b;
}
"""),
    ),
    (
        "sm_f4",
        "F4_line_comment",
        0,
        _s(r"""
function quiet(x) {
  // x = 1; x++; list.push(x); m.set(k, v)
  return x;
}
"""),
    ),
    (
        "sm_f5",
        "F5_reads_only",
        0,
        _s(r"""
function read(map, list) {
  return map.get('k') + list.slice(1).map(x => x * 2).length + list.indexOf(3);
}
"""),
    ),
    (
        "sm_f6",
        "F6_default_param_and_object_literal",
        0,
        _s(r"""
function build(a = 1, b = { x: 2 }) {
  return { y: a, z: b.x };
}
"""),
    ),
    (
        "sm_f7",
        "F7_block_comment",
        0,
        _s(r"""
function quietTwo(o) {
  /* o.a = 1;
     o.b += 2;
     o.list.push(3); */
  return o;
}
"""),
    ),
    (
        "sm_m1",
        MIXED,
        5,
        _s(r"""
function applyEvents(state, events) {
  let applied = 0;
  const seen = new Set();
  for (const ev of events) {
    if (seen.has(ev.id)) {
      continue;
    }
    seen.add(ev.id);
    state.items[ev.key] = ev.value;
    state.version += 1;
    applied++;
  }
  const note = 'state.count = 0';
  // state.dirty = true
  state.log.push(note);
  return applied > 0 ? state : null;
}
"""),
    ),
    (
        "sm_m2",
        MIXED,
        5,
        _s(r"""
function reducer(state, action) {
  const next = { ...state };
  if (action.type === 'add') {
    next.items = next.items.concat(action.item);
    next.total += action.item.price;
  } else if (action.type === 'reset') {
    next.items = [];
    next.total = 0;
  }
  let label = 'idle';
  label = next.total > 0 ? 'busy' : label;
  const inRange = next.total >= 10 && next.total <= 20;
  const text = `total = ${next.total}`;
  return { ...next, label, inRange, text };
}
"""),
    ),
    (
        "sm_m3",
        MIXED,
        4,
        _s(r"""
function tally(words) {
  const counts = {};
  const order = [];
  let longest = '';
  for (const w of words) {
    if (!(w in counts)) {
      counts[w] = 0;
      order.push(w);
    }
    counts[w]++;
    if (w.length > longest.length) {
      longest = w;
    }
  }
  // order.sort(); counts.x = 1
  const sorted = order.slice();
  const text = "longest = w";
  return { counts, sorted, longest, text };
}
"""),
    ),
]

# ------------------------------------------------------------------------------------------------------------ test
CASES["test"] = [
    (
        "te_p1",
        "P1_describe",
        1,
        _s(r"""
describe('cart', () => {
  const x = 1;
});
"""),
    ),
    (
        "te_p2",
        "P2_it",
        1,
        _s(r"""
it('adds numbers', () => {
  const sum = 1 + 2;
});
"""),
    ),
    (
        "te_p3",
        "P3_expect_chain",
        1,
        _s(r"""
function check(value) {
  expect(value).toBe(3);
}
"""),
    ),
    (
        "te_p4",
        "P4_node_assert",
        1,
        _s(r"""
function verify(a, b) {
  assert.strictEqual(a, b);
}
"""),
    ),
    (
        "te_p5",
        "P5_fixture_hook",
        1,
        _s(r"""
beforeEach(() => {
  resetDatabase();
});
"""),
    ),
    (
        "te_p6",
        "P6_test_declaration",
        1,
        _s(r"""
test('parses input', () => {
  parse('a');
});
"""),
    ),
    (
        "te_p7",
        "P7_describe_it_expect",
        3,
        _s(r"""
describe('math', () => {
  it('doubles', () => {
    expect(double(2)).toEqual(4);
  });
});
"""),
    ),
    (
        "te_f1",
        "F1_line_comment",
        0,
        _s(r"""
function quiet(x) {
  // it('works', () => {}); expect(x).toBe(1); describe('a', f)
  return x;
}
"""),
    ),
    (
        "te_f2",
        "F2_string_and_template",
        0,
        _s(r"""
function text(n) {
  const a = "describe('x', () => { it('y', () => {}); })";
  const b = `expect(${n}).toBe(1)`;
  return a + b;
}
"""),
    ),
    (
        "te_f3",
        "F3_identifier",
        0,
        _s(r"""
function names(o) {
  const latest = o.latest;
  const contest = o.contest;
  const expected = o.expected;
  return digest(latest) + item(contest) + describeUser(expected);
}
"""),
    ),
    (
        "te_f4",
        "F4_regex_test_call",
        0,
        _s(r"""
function matches(re, s) {
  return re.test(s) && /a/.test(s);
}
"""),
    ),
    (
        "te_f5",
        "F5_it_as_variable",
        0,
        _s(r"""
function first(list) {
  const it = list[0];
  const test = it + 1;
  return test;
}
"""),
    ),
    (
        "te_f6",
        "F6_block_comment",
        0,
        _s(r"""
function quietTwo(x) {
  /* beforeEach(() => {});
     assert.equal(x, 1); */
  return x;
}
"""),
    ),
    (
        "te_f7",
        "F7_other_family_logging",
        0,
        _s(r"""
function other(logger, x) {
  logger.info('expect', x);
  console.log('test', x);
  return x;
}
"""),
    ),
    (
        "te_m1",
        MIXED,
        7,
        _s(r"""
describe('cart', () => {
  let cart;
  beforeEach(() => {
    cart = makeCart();
  });
  it('starts empty', () => {
    expect(cart.items.length).toBe(0);
  });
  it('adds an item', () => {
    cart.add({ id: 1, price: 5 });
    expect(cart.total()).toBe(5);
    assert.strictEqual(cart.items.length, 1);
  });
  // it('is skipped', () => {});
  const re = /it\(/;
  re.test('x');
});
"""),
    ),
    (
        "te_m2",
        MIXED,
        4,
        _s(r"""
function setupHelpers(db) {
  const seed = ['a', 'b', 'c'];
  const label = 'test(parse)';
  return seed.map(name => db.insert(name, label));
}

test('parses a list', () => {
  const out = setupHelpers(fakeDb);
  assert.deepStrictEqual(out.length, 3);
});

test('rejects empty input', () => {
  const out = setupHelpers(fakeDb);
  assert.ok(out.length > 0);
  // assert.ok(false)
});
"""),
    ),
    (
        "te_m3",
        MIXED,
        2,
        _s(r"""
describe('validator', () => {
  const rules = { min: 1, max: 9 };
  const text = "expect(x).toBe(1)";

  it('accepts a value in range', () => {
    const ok = rules.min <= 5 && 5 <= rules.max;
    const latest = text.length;
    return ok && latest > 0;
  });

  /* it('is commented out', () => {}); */
  const names = ['describe', 'it', 'expect'];
  names.forEach(n => n.length);
  const total = names.length + rules.max;
  const flag = total > 3 ? 'big' : 'small';
  return flag;
});
"""),
    ),
]


# Reviewer additions (added_after_run): a blind reviewer read only the contracts and the case files above.
ADDED["cleanup"] = [
    (
        "rv_cu_1",
        "RV_closeSync_revoke_vs_declaration_and_delete",
        2,
        _s(r"""
class Pool {
  close(fd) {
    return fd;
  }
}

function release(fd, u, cache, k) {
  fs.closeSync(fd);
  URL.revokeObjectURL(u);
  cache.delete(k);
}
"""),
    )
]
ADDED["events"] = [
    (
        "rv_ev_1",
        "RV_MessageChannel_postMessage_vs_Event_and_handler_prop",
        2,
        _s(r"""
function pipeOpen(evt, el, h) {
  evt.preventDefault();
  const ev = new Event('x');
  el.onmessage = h;
  const ch = new MessageChannel();
  ch.port1.postMessage(ev);
  return ch;
}
"""),
    )
]
ADDED["listeners"] = [
    (
        "rv_li_1",
        "RV_optional_call_listener_vs_introspection",
        1,
        _s(r"""
function probe(el, emitter, h) {
  el?.addEventListener('click', h);
  const n = emitter.listenerCount('click');
  const all = emitter.listeners('click');
  emitter.emit('on', n);
  return all;
}
"""),
    )
]
ADDED["reflection_metaprogramming"] = [
    (
        "rv_rf_1",
        "RV_setPrototypeOf_ownKeys_vs_entries_assign",
        2,
        _s(r"""
function morph(o, proto) {
  Object.setPrototypeOf(o, proto);
  const ks = Reflect.ownKeys(o);
  const es = Object.entries(o);
  const merged = Object.assign({}, o);
  return [ks, es, merged];
}
"""),
    )
]
ADDED["safety"] = [
    (
        "rv_sf_1",
        "RV_optional_catch_binding_vs_typeof_instanceof",
        2,
        _s(r"""
function coerce(x) {
  let v = 0;
  try {
    v = Number(x);
  } catch {
    v = typeof x === 'string' ? 1 : 2;
  }
  return x instanceof Error ? 0 : v;
}
"""),
    )
]
ADDED["safety_bypasses"] = [
    (
        "rv_sb_1",
        "RV_function_expr_swallow_vs_ts_check_and_prose",
        1,
        _s(r"""
// @ts-check
function ship(job, log) {
  job.send().catch(function () {});
  job.sync().catch(function (e) { log(e); });
  // note: eslint-disable would hide this, so we do not use it
  return process.env.NODE_ENV;
}
"""),
    )
]
ADDED["state_mutation"] = [
    (
        "rv_sm_1",
        "RV_prefix_decrement_length_delete_vs_default_destructure",
        3,
        _s(r"""
function reset(n, list, cache, k, o) {
  --n;
  list.length = 0;
  cache.delete(k);
  const { depth = 1 } = o;
  for (let i = 0; i < 3; ) {
    break;
  }
  return [n, depth, o.a === 1];
}
"""),
    )
]
ADDED["test"] = [
    (
        "rv_te_1",
        "RV_describe_skip_test_each_vs_bare_assert",
        2,
        _s(r"""
describe.skip('legacy', () => {
  test.each([1, 2])('doubles %i', (n) => {
    assert(n > 0);
  });
});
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
