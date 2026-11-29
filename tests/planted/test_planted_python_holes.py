# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for Python: families that have a Python rule but NO parser score in the baseline.

Protocol: docs/agents/planted-test-protocol.md (SOP-004-v1). Same shape and rules as tests/planted/test_planted_python.py:
every snippet parses with `ast.parse` (checked below); `CASES` is the blind set, `ADDED` the after-run set, `XFAIL` the
engine misses (strict, with an issue URL) and owner questions.
"""

from __future__ import annotations

import ast
import textwrap

import pytest

from tests.tools.family_planted_runner import run_snippet


def C(cid: str, cls: str, k: int, code: str) -> tuple[str, str, int, str]:
    return (cid, cls, k, textwrap.dedent(code).lstrip("\n"))


LANGUAGE = "python"

CASES: dict[str, list[tuple[str, str, int, str]]] = {}
ADDED: dict[str, list[tuple[str, str, int, str]]] = {}
XFAIL: dict[tuple[str, str], str] = {
    ("state_mutation", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9596",
    ("state_mutation", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9597",
    (
        "state_mutation",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "state_mutation",
        "m1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9596; owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "state_mutation",
        "m2",
    ): "owner-question OQ5 (do collection mutators .append/.pop count as state_mutation writes?); owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "state_mutation",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9596; https://github.com/squid-protocol/gitgalaxy/issues/9598; owner-question OQ5 (do collection mutators .append/.pop count as state_mutation writes?)",
    ("safety", "p4"): "owner-question OQ4 (is signal.signal(SIGTERM, h) an 'installed failure handler' for safety?)",
    ("safety", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9599",
    (
        "safety",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "safety",
        "m1",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("reflection_metaprogramming", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9600",
    (
        "reflection_metaprogramming",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "reflection_metaprogramming",
        "m1",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("reflection_metaprogramming", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9600",
    (
        "reflection_metaprogramming",
        "m3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("events", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9601",
    ("events", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9602",
    ("events", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9601",
    ("events", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9601",
    ("events", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9603",
    (
        "events",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("events", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9594",
    ("events", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9601",
    ("events", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9602",
    ("listeners", "p1"): "https://github.com/squid-protocol/gitgalaxy/issues/9604",
    ("listeners", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9605",
    ("listeners", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9605",
    (
        "listeners",
        "p4",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9604; https://github.com/squid-protocol/gitgalaxy/issues/9605",
    ("listeners", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9605",
    (
        "listeners",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("listeners", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9594",
    ("listeners", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9605",
    ("listeners", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9605",
    ("test", "p2"): "owner-question OQ6 (is `unittest.TestCase` / `@pytest.fixture` one test site or two?)",
    ("test", "p3"): "owner-question OQ6 (is `unittest.TestCase` / `@pytest.fixture` one test site or two?)",
    ("test", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9606",
    ("test", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9606",
    (
        "test",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "test",
        "m1",
    ): "owner-question OQ6 (is `unittest.TestCase` / `@pytest.fixture` one test site or two?); owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "test",
        "m2",
    ): "owner-question OQ6 (is `unittest.TestCase` / `@pytest.fixture` one test site or two?); owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "test",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9606; owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("safety_bypasses", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9607",
    ("safety_bypasses", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9607",
    ("safety_bypasses", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9607",
    (
        "safety_bypasses",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("safety_bypasses", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9608",
    (
        "safety_bypasses",
        "m3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("generics", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9609",
    (
        "generics",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "generics",
        "m1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9610; owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "generics",
        "m3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
}

# ---------------------------------------------------------------------------------------------------------------------
# state_mutation: an assignment statement (`x = v`, `obj.attr = v`, `d[k] = v`, augmented). Python contract (#2817):
# not call keywords, not parameter defaults, not `==`, not annotated `x: int = 1`.
# ---------------------------------------------------------------------------------------------------------------------
CASES["state_mutation"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def set_x(o):
            o.x = 1
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        def reset(self, cfg):
            self.count = 0
            self.items = []
            self.name = cfg.name
            result = self.count
            return result
        """,
    ),
    C(
        "p3",
        "P3_subscript_augmented",
        2,
        r"""
        def bump(d, x):
            d["k"] = x
            d["n"] += 1
        """,
    ),
    C(
        "p4",
        "P4_layout",
        4,
        r"""
        def layouts(a, b):
            a, b = b, a
            x = 1; y = 2
            cfg = {
                "a": 1,
                "b": 2,
            }
            return a, b, x, y, cfg
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        def init(self):
            self.a = 1
            self.b = 2
            self.c = 3
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # x = 1
            return x  # y = 2
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "x = 1; self.y = 2"
        """,
    ),
    C(
        "f5",
        "F5_comparisons",
        0,
        r"""
        def compare(a, b):
            return a == b, a != b, a <= b, a >= b, a < b
        """,
    ),
    C(
        "f6",
        "F6_keywords_and_defaults",
        0,
        r"""
        def configure(x=1, *, y=2):
            return build(x=x, y=y, z=3)
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Set x = 1 and self.y = 2 when ready."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_binders_not_assignments",
        0,
        r"""
        def binders(paths):
            import os as operating_system
            for p in paths:
                use(p)
            with open("f") as fh:
                use(fh)
            return lambda v=1: v
        """,
    ),
    C(
        "f9",
        "F9_annotation_only",
        0,
        r"""
        def annotated(x):
            y: int
            use(x, y)
        """,
    ),
    C(
        "m1",
        "M_mixed",
        6,
        r'''
        def update(self, row, opts=None):
            """Update state. The doc says self.n = 5 but this is prose."""
            # self.cache = {}  (old)
            self.rows = row
            self.n = len(row)
            label = "x = 1"
            if row == opts:
                return label
            self.log["last"] = row
            self.total += self.n
            done = self.n >= 10
            use(flag=done, count=3)
            record_step(1)
            record_step(2)
            record_step(3)
            return done, label
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        4,
        r"""
        def drain(queue, handler=None):
            # items = []   (removed)
            seen = 0
            while queue:
                item = queue.pop()
                if item is None:
                    continue
                handler(item)
            note = "seen = seen + 1"
            ok = queue == []
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            return ok, note, seen == 0
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r'''
        class Counter:
            def __init__(self, start=0):
                self.value = start
                self.history = []

            def tick(self, by=1):
                """Increment. `self.value = 0` resets."""
                self.history.append(self.value)
                self.value += by
                msg = f"now {self.value}"
                record_step(1)
                record_step(2)
                record_step(3)
                record_step(4)
                record_step(5)
                record_step(6)
                return msg, self.value == by
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# safety: a guarded region's opener, a typed handler, a runtime assertion or validation call, a handled-absence form,
# an installed failure handler. Not raising, not bare getattr, not type annotations.
# ---------------------------------------------------------------------------------------------------------------------
CASES["safety"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def check(x):
            assert x > 0
        """,
    ),
    C(
        "p2",
        "P2_try_typed_except",
        2,
        r"""
        def load(raw):
            try:
                return int(raw)
            except ValueError:
                return 0
        """,
    ),
    C(
        "p3",
        "P3_hasattr",
        1,
        r"""
        def has_name(o):
            return hasattr(o, "name")
        """,
    ),
    C(
        "p4",
        "P4_signal_handler",
        1,
        r"""
        def install(handler):
            signal.signal(signal.SIGTERM, handler)
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def both(a, b):
            assert a; assert b
        """,
    ),
    C(
        "p6",
        "P6_multi_typed_handler",
        2,
        r"""
        def parse(text):
            result = None
            try:
                result = convert(text)
            except (KeyError, ValueError) as exc:
                result = default_for(exc)
            return result
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # try: assert x
            y = x  # except ValueError: hasattr(x, "a")
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "try again; assert nothing; except for this"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            retry = 1
            entry = 2
            tryout = 3
            assertion_count = self.assertion_count
            return retry + entry + tryout + assertion_count
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_guards(o, x):
            name = getattr(o, "name")
            if x is None:
                raise ValueError("x")
            y: Optional[int] = x
            return name, y
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            print(x)
            return x ** 2
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Wrap in try/except ValueError and assert x; hasattr(x, 'a') too."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        def shadow(rows):
            assert_ok = rows[0]
            try_count = rows[1]
            return assert_ok + try_count
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r'''
        def fetch_profile(client, user_id):
            """Fetch a profile. See also try/except in the docs: prose."""
            assert user_id  # validate the id
            retry = 3
            entry = None
            try:
                entry = client.get(user_id)
            except TimeoutError:
                entry = None
            name = getattr(entry, "name", "")
            note = "try again"
            if hasattr(entry, "email"):
                note = entry.email
            record_step(1)
            record_step(2)
            return name, note, retry
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        def start(server, cfg):
            tryout = cfg.get("tryout")
            # signal.signal is called in main() already
            doc = "assert server"
            signal.signal(signal.SIGINT, server.stop)
            try:
                server.run(tryout)
            except OSError as err:
                server.log(err)
            if server is None:
                raise RuntimeError(doc)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return server
        """,
    ),
    C(
        "m3",
        "M_mixed",
        5,
        r'''
        def merge(a, b):
            """Merge two dicts; callers assert nothing."""
            assert a is not None
            assert b is not None
            out = dict(a)
            entry = None
            try:
                for key in b:
                    out[key] = b[key]
            except (TypeError, RuntimeError):
                out = {}
            label = "except KeyError"
            if hasattr(a, "keys"):
                entry = label
            record_step(1)
            return out, entry
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# reflection_metaprogramming: inspecting or altering a program's own structure at run time (getattr/setattr, inspect,
# dynamic type construction, __dict__). Not ordinary attribute access.
# ---------------------------------------------------------------------------------------------------------------------
CASES["reflection_metaprogramming"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def read(o):
            return getattr(o, "name")
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        def copy_fields(src, dst, names):
            count = 0
            first = getattr(src, names[0])
            setattr(dst, names[0], first)
            second = getattr(src, names[1])
            count += 1
            return count, second
        """,
    ),
    C(
        "p3",
        "P3_inspect",
        1,
        r"""
        def params(fn):
            return inspect.signature(fn)
        """,
    ),
    C(
        "p4",
        "P4_dynamic_type",
        1,
        r"""
        def make(name, base):
            return type(name, (base,), {})
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def two(a, b):
            return getattr(a, "x"), getattr(b, "y")
        """,
    ),
    C(
        "p6",
        "P6_dict_access",
        1,
        r"""
        def fields(o):
            return o.__dict__
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(o):
            # getattr(o, "x")
            y = o  # setattr(o, "x", 1)
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "use getattr or inspect.signature here"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            get_attribute = 1
            mygetattr = 2
            setattr_count = self.setattr_count
            return get_attribute + mygetattr + setattr_count
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def ordinary(o, d):
            name = o.name
            o.age = 3
            v = d.get("k")
            n = len(d)
            return name, v, n
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            print(x)
            return x ** 2
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(o):
            """Not getattr(o, 'x'), not setattr, not inspect.getmembers(o)."""
            return o
        ''',
    ),
    C(
        "f8",
        "F8_static_class",
        0,
        r"""
        class Dyn(Base):
            def getattr_safe(self, name):
                return self.table.get(name)
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r'''
        def serialize(obj, fields):
            """Dump fields. Docs mention getattr(obj, f) as prose."""
            out = {}
            get_attribute = obj.get_attribute
            for f in fields:
                out[f] = getattr(obj, f)  # setattr would be wrong
            label = "inspect.signature"
            extra = obj.__dict__
            names = obj.names
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            return out, label, extra, get_attribute, names
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        def build(registry, name, bases):
            cls = type(name, bases, {})
            registry[name] = cls
            # setattr(cls, "x", 1) was here
            doc = "type(name, bases, {})"
            mygetattr = registry.get(name)
            inspected = inspect.signature(cls)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            record_step(7)
            record_step(8)
            return cls, doc, mygetattr, inspected
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r'''
        def apply(cfg, target):
            """Apply cfg onto target."""
            applied = []
            for key, value in cfg.items():
                if getattr(target, key, None) is not None:
                    setattr(target, key, value)
                    applied.append(key)
            note = "getattr"
            name = target.name
            members = inspect.getmembers(target)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            return applied, note, name, members
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# events: publishing into or wiring up an event/message channel (emit, dispatch, publish, broker client construction).
# ---------------------------------------------------------------------------------------------------------------------
CASES["events"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def changed(emitter):
            emitter.emit("changed")
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        1,
        r"""
        class Orders:
            def place(self, order):
                self.store.save(order)
                payload = {"id": order.id, "total": order.total}
                label = order.label
                self.bus.publish("orders.placed", payload)
                self.last = label
                return order.id
        """,
    ),
    C(
        "p3",
        "P3_broker_client",
        1,
        r"""
        def connect(servers):
            return KafkaProducer(bootstrap_servers=servers)
        """,
    ),
    C(
        "p4",
        "P4_layout_multiline",
        1,
        r"""
        def notify(dispatcher, event):
            dispatcher.dispatch(
                event,
            )
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def two(bus):
            bus.publish("a"); bus.publish("b")
        """,
    ),
    C(
        "p6",
        "P6_django_signal_send",
        1,
        r"""
        def saved(user):
            post_save.send(sender=User, instance=user)
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(bus):
            # bus.publish("x")
            y = bus  # emitter.emit("y")
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "call bus.publish or emitter.emit later"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self, job):
            emitter_name = 1
            omit_list = []
            submit_id = submit(job)
            publisher_id = self.publisher_id
            published = True
            return emitter_name, omit_list, submit_id, publisher_id, published
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_events(q, items, cb):
            q.put(1)
            items.append(2)
            cb(3)
            logging.info("x")
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            print(x)
            return x ** 2
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(bus):
            """Do not bus.publish() or emitter.emit() here."""
            return bus
        ''',
    ),
    C(
        "f8",
        "F8_definition_named_emit",
        0,
        r"""
        class Sink:
            def emit(self, record):
                self.buf.append(record)

            def dispatch_count(self):
                return len(self.buf)
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r'''
        def checkout(cart, bus, audit):
            """Finish a cart. Docs: bus.publish(...) happens elsewhere."""
            published = False
            total = cart.total
            emitter_name = "orders"  # emitter.emit would go here
            if total > 0:
                bus.publish("cart.closed", total)
                published = True
            note = "dispatcher.dispatch"
            audit.append(note)
            if published:
                socketio.emit("done", total)
            record_step(1)
            record_step(2)
            record_step(3)
            return published
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        def boot(config):
            submit_id = config.get("submit")
            omit = config.get("omit")
            # KafkaProducer(...) is created in main()
            producer = KafkaProducer(bootstrap_servers=config["servers"])
            label = "bus.publish"
            queue = []
            queue.append(label)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            record_step(7)
            return producer, submit_id, omit, queue
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r'''
        def fanout(bus, items):
            """Publish every item (see bus.publish in the docs)."""
            sent = 0
            publisher_id = bus.id
            for item in items:
                bus.publish(item.topic, item)
                sent += 1
            dispatcher_count = len(items)
            post_save.send(sender=Item)
            note = "emit"
            bus.dispatch(note)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return sent, publisher_id, dispatcher_count
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# listeners: a registration to receive from an external broadcast (subscribe, on, bind, add_listener, signal handler).
# ---------------------------------------------------------------------------------------------------------------------
CASES["listeners"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def wire(bus, handler):
            bus.subscribe("topic", handler)
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        1,
        r"""
        class Panel:
            def build(self, button):
                self.label = "ok"
                self.count = 0
                button.bind("<Button-1>", self.on_click)
                self.ready = True
                return button
        """,
    ),
    C(
        "p3",
        "P3_on_handler",
        1,
        r"""
        def listen(emitter, cb):
            emitter.on("data", cb)
        """,
    ),
    C(
        "p4",
        "P4_os_signal",
        1,
        r"""
        def install(handler):
            signal.signal(signal.SIGINT, handler)
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def two(bus, a, b):
            bus.subscribe("a", a); bus.subscribe("b", b)
        """,
    ),
    C(
        "p6",
        "P6_receiver_decorator",
        1,
        r"""
        @receiver(post_save)
        def on_saved(sender, **kwargs):
            pass
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(bus):
            # bus.subscribe("x", cb)
            y = bus  # emitter.on("y", cb)
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "call bus.subscribe or emitter.on here"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            subscriber_count = 1
            online = self.online
            binding = 3
            listener_id = self.listener_id
            return subscriber_count, online, binding, listener_id, self.on_click
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_listening(bus, sock):
            bus.publish("t")
            sock.bind(("0.0.0.0", 80))
            return re.sub("a", "b", "c")
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            print(x)
            return x ** 2
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(bus):
            """Do not bus.subscribe() or emitter.on() or button.bind() here."""
            return bus
        ''',
    ),
    C(
        "f8",
        "F8_definition_named_subscribe",
        0,
        r"""
        class Hub:
            def subscribe(self, topic):
                self.topics.add(topic)

            def on_message(self, msg):
                return msg
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r'''
        def startup(app, bus, sock):
            """Wire the app. Docs: bus.subscribe(...) is prose."""
            subscriber_count = 0
            online = True
            sock.bind(("", 8080))
            bus.subscribe("config", app.reload)
            note = "emitter.on"
            signal.signal(signal.SIGTERM, app.stop)  # not bus.subscribe again
            if online:
                subscriber_count = 1
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            return subscriber_count, note
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        def attach(window, state):
            # window.bind("<Key>", old_handler)
            binding = state.binding
            listener_id = None
            window.bind("<Key>", state.on_key)
            label = "button.bind"
            state.bus.publish("attached")
            online = state.online
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            record_step(7)
            return binding, listener_id, label, online
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r'''
        def register(bus, store, handlers):
            """Register handlers; subscribe in docs only."""
            count = 0
            bus.subscribe("a", handlers[0])
            bus.subscribe("b", handlers[1])
            store.emitter.on("change", handlers[2])
            note = "bus.subscribe"
            sock = make_socket()
            sock.bind(("", 0))
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            return count, note, sock
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# test: a site that engages a testing framework (test case / fixture declaration, framework assertion, framework named).
# Python contract (#2626): a bare `assert` is not a test site.
# ---------------------------------------------------------------------------------------------------------------------
CASES["test"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def test_add():
            pass
        """,
    ),
    C(
        "p2",
        "P2_unittest_class",
        1,
        r"""
        class TestMath(unittest.TestCase):
            def helper(self):
                return 1
        """,
    ),
    C(
        "p3",
        "P3_fixture",
        1,
        r"""
        @pytest.fixture
        def client():
            return make_client()
        """,
    ),
    C(
        "p4",
        "P4_framework_assertion",
        1,
        r"""
        def check(self, a, b):
            self.assertEqual(a, b)
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def both(self, a, b):
            self.assertTrue(a); self.assertFalse(b)
        """,
    ),
    C(
        "p6",
        "P6_mock_patch",
        1,
        r"""
        @mock.patch("os.getcwd")
        def run(m):
            pass
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # def test_x(): self.assertEqual(x, 1)
            y = x  # import pytest
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "run pytest or unittest, then self.assertEqual"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            testing = 1
            latest = 2
            contest = 3
            protest = self.protest
            return testing + latest + contest + protest
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_framework(x):
            assert x
            if x is None:
                raise AssertionError("none")
            try:
                return int(x)
            except ValueError:
                return 0
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            print(x)
            return x ** 2
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Tests use pytest and self.assertEqual(); this is not a test."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_prefix_names",
        0,
        r"""
        def testify(witness):
            return witness

        def latest_version(rows):
            return rows[-1]
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        class TestOrders(unittest.TestCase):
            def test_total(self):
                order = make_order(3)
                testing = order.total
                self.assertEqual(testing, 3)
                # self.assertTrue(testing) was removed
                label = "pytest"
                assert order.total >= 0
                return label

            def helper(self, rows):
                latest = rows[-1]
                record_step(1)
                record_step(2)
                record_step(3)
                record_step(4)
                return latest
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r'''
        @pytest.fixture
        def db(tmp_path):
            """A scratch db. Mentions self.assertEqual only in prose."""
            path = tmp_path / "x.db"
            conn = connect(path)
            contest = 1
            note = "unittest"
            if contest:
                conn.execute("select 1")
            assert conn is not None
            return conn, note

        def helper(x):
            record_step(1)
            record_step(2)
            record_step(3)
            return testify(x)
        ''',
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r'''
        def test_parse(self):
            """Check parse()."""
            protest = parse("a=1")
            self.assertEqual(protest["a"], 1)
            self.assertIn("a", protest)
            note = "def test_x"
            value = protest.get("a")
            # self.assertFalse(value) is flaky
            self.assertIsNotNone(value)
            latest = note
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            return latest
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# safety_bypasses: opting out of a safety check -- escape-hatch type, unchecked cast, swallowed error, lint or
# type-checker suppression -- in the construct's own syntax.
# ---------------------------------------------------------------------------------------------------------------------
CASES["safety_bypasses"] = [
    C(
        "p1",
        "P1_any_type",
        1,
        r"""
        def load(raw: Any):
            return raw
        """,
    ),
    C(
        "p2",
        "P2_swallowed_error",
        1,
        r"""
        def cleanup(path):
            try:
                remove(path)
            except Exception:
                pass
        """,
    ),
    C(
        "p3",
        "P3_unchecked_cast",
        1,
        r"""
        def narrow(v):
            return typing.cast(int, v)
        """,
    ),
    C(
        "p4",
        "P4_type_ignore",
        1,
        r"""
        def attr(o):
            return o.missing  # type: ignore[attr-defined]
        """,
    ),
    C(
        "p5",
        "P5_noqa",
        1,
        r"""
        def long_line(a):
            return call_something_with_a_long_name(a, a, a, a, a, a, a, a)  # noqa: E501
        """,
    ),
    C(
        "p6",
        "P6_pylint_disable",
        1,
        r"""
        def risky(x):
            try:
                return int(x)
            except ValueError as exc:  # pylint: disable=broad-except
                return handle(exc)
        """,
    ),
    C(
        "f1",
        "F1_prose_comment",
        0,
        r"""
        def noop(x):
            # we ignore the noise here, any value is fine
            y = x  # many types accepted
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "add # type: ignore or # noqa to silence it"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self, votes):
            anyone = 1
            company = 2
            ignore_errors = self.ignore_errors
            noqa_count = 3
            return anyone + company + ignore_errors + noqa_count + cast_votes(votes)
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def handled(x, log):
            try:
                return int(x)
            except ValueError as exc:
                log.warning(exc)
                return 0
            except OSError:
                raise
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x: Optional[int]):
            time.sleep(1)
            print(x)
            return x
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Never use typing.cast(), Any, # type: ignore or # noqa here."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        def shadow(rows):
            cast = rows[0]
            noqa = rows[1]
            return cast + noqa
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r'''
        def sync(items, store: Any):
            """Sync items. Not typing.cast(x), not Any in this docstring."""
            company = store.company
            for item in items:
                try:
                    store.put(item)
                except OSError:
                    pass
            ignore_errors = False
            label = "# noqa"
            count = len(items)
            if count > 3 and company:
                ignore_errors = True
            record_step(1)
            record_step(2)
            return ignore_errors, label
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        def convert(raw, log):
            # the type-ignore marker is mentioned only in prose here
            anyone = raw
            try:
                value = int(raw)
            except ValueError as exc:
                log.error(exc)
                value = 0
            narrowed = typing.cast(str, raw)
            noqa_count = 0
            note = "Any"
            extra = anyone.thing  # type: ignore
            record_step(1)
            record_step(2)
            record_step(3)
            return value, narrowed, noqa_count, note, extra
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r'''
        def run(job, ctx: Any, hook: Any):
            """Run job. See Any and cast in the docs."""
            anyone = job.owner
            company = ctx.company
            ignore_errors = hook is None
            try:
                job.start()
            except RuntimeError:
                log_failure(job)
            msg = "typing.cast"
            if ignore_errors:
                return msg
            record_step(1)
            record_step(2)
            record_step(3)
            return anyone, company
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# generics: a type-parameter list on a declaration or an instantiation (list[int], Dict[str, int], Generic[T], [T]).
# Not indexing, slicing or list literals.
# ---------------------------------------------------------------------------------------------------------------------
CASES["generics"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def make():
            xs: list[int] = []
            return xs
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        class Box(Generic[T]):
            def __init__(self):
                self.items: list[T] = []
                self.size = 0

            def get(self):
                return self.items
        """,
    ),
    C(
        "p3",
        "P3_pep695",
        2,
        r"""
        def first[T](xs: list[T]):
            return xs[0]
        """,
    ),
    C(
        "p4",
        "P4_multi_arg",
        2,
        r"""
        def table(d: Dict[str, int], f: Callable[[int], str]):
            return d, f
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def two(b, d):
            a: list[int] = b; c: set[str] = d
            return a, c
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        1,
        r"""
        def qualified(x: typing.List[int]):
            return x
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # xs: List[int] = []
            y = x  # Dict[str, int]
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "List[int] and Dict[str, T] in a string"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            Lists = 1
            listing = self.listing
            dictionary = {}
            return Lists, listing, dictionary
        """,
    ),
    C(
        "f5",
        "F5_indexing",
        0,
        r"""
        def index(xs, d, matrix, i, j):
            a = xs[0]
            b = d["k"]
            c = xs[1:3]
            e = matrix[i][j]
            return a, b, c, e
        """,
    ),
    C(
        "f6",
        "F6_list_literals",
        0,
        r"""
        def literals(y):
            a = [1, 2, 3]
            b = [int, str]
            c = [v for v in y]
            return a, b, c
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Takes List[int] and returns Dict[str, int]."""
            return x
        ''',
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r'''
        class Registry(Generic[K, V]):
            """Holds items. Docs mention Dict[str, int] but this is prose."""

            def __init__(self):
                self.items: dict[K, V] = {}
                self.names = [1, 2, 3]

            def get(self, key):
                value = self.items[key]
                tail = self.names[1:]
                label = "List[int]"  # list[int] again
                return value, tail, label

            def keys(self) -> list[K]:
                record_step(1)
                record_step(2)
                record_step(3)
                record_step(4)
                return [k for k in self.items]
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r'''
        def group(rows: Sequence[int], key: int):
            """Group rows."""
            buckets = {}
            listing = []
            # buckets: Dict[str, list] = {}
            first = rows[0]
            last = rows[-1]
            note = "Dict[str, int]"
            parts = [first, last]
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            return buckets, listing, note, parts
        ''',
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r'''
        def convert(a: list[int], b: Optional[str], c: Tuple[int, int]):
            """Convert. (List[int] in prose.)"""
            Lists = a[0]
            matrix = [[1, 2], [3, 4]]
            cell = matrix[0][1]
            dictionary = {"a": Lists}
            tail: Mapping[str, int] = dictionary
            text = "Dict[str, T]"
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            record_step(7)
            return cell, tail, text, b, c
        ''',
    ),
]

XFAIL[("safety", "a1")] = "owner-question OQ8 (does try/finally count `try` and `finally` as two safety sites?)"
XFAIL[("reflection_metaprogramming", "a1")] = "owner-question OQ9 (do vars(o) / dir(o) count as reflection?)"
XFAIL[("test", "a1")] = "owner-question OQ6 (does a framework import count each framework word?)"

# Cases added after the run, from the independent blind review (reported as added_after_run, not in the headline).
ADDED.setdefault("state_mutation", []).append(
    C(
        "a1",
        "A_annotated_with_value",
        0,
        r"""
        def f():
            x: int = 1
            return x
""",
    )
)
ADDED.setdefault("safety", []).append(
    C(
        "a1",
        "A_try_finally",
        1,
        r"""
        def g():
            try:
                work()
            finally:
                done()
""",
    )
)
ADDED.setdefault("reflection_metaprogramming", []).append(
    C(
        "a1",
        "A_vars_dir",
        2,
        r"""
        def inspect_obj(o):
            a = vars(o)
            b = dir(o)
            return a, b
""",
    )
)
ADDED.setdefault("events", []).append(
    C(
        "a1",
        "A_qt_emit",
        1,
        r"""
        def done(self, v):
            self.changed.emit(v)
""",
    )
)
ADDED.setdefault("listeners", []).append(
    C(
        "a1",
        "A_server_listen",
        0,
        r"""
        def serve(server):
            server.listen(5)
            return server.accept()
""",
    )
)
ADDED.setdefault("test", []).append(
    C(
        "a1",
        "A_framework_named",
        2,
        r"""
        import pytest
        from unittest import TestCase
""",
    )
)
ADDED.setdefault("safety_bypasses", []).append(
    C(
        "a1",
        "A_bare_except_pass",
        1,
        r"""
        def f():
            try:
                b()
            except:
                pass
""",
    )
)
ADDED.setdefault("generics", []).append(
    C(
        "a1",
        "A_numpy_index",
        0,
        r"""
        def n(arr, i, j):
            return arr[i, j], arr[np.newaxis, :], df[["a", "b"]]
""",
    )
)


# ---------------------------------------------------------------------------------------------------------------------
# Tests (same shape as test_planted_python.py).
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
    ast.parse(code)


@pytest.mark.parametrize("fam,cid,k,code", _params())
def test_planted_count(fam, cid, k, code):
    assert run_snippet(LANGUAGE, fam, code) == k
