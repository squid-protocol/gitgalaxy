# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for Python: the ten families that already have a parser score (calibration).

Protocol: docs/agents/planted-test-protocol.md (SOP-004-v1). Every snippet parses with `ast.parse` (checked below).
Each case is (id, class, k, code): `k` is the exact number of the family's constructs the contract says the snippet holds.
Snippets are scored through Prism(...).split_streams() + StructuralExtractor(...).splice() reading `equations[family]`.
`CASES` is the blind set (committed before the rule was read). `ADDED` holds cases written after seeing results or by the
independent review (reported separately). `XFAIL` maps (family, case id) to the issue (or owner-question note) for engine misses.
Python's real forms only: `#` comments, docstrings, triple-quoted strings, f-strings, backslash continuation.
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
    (
        "branch",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "branch",
        "f9",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "branch",
        "m1",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "branch",
        "m2",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("branch", "m3"): "owner-question OQ2 (does a comprehension `for` count as a branch loop?)",
    (
        "short_circuit",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "short_circuit",
        "m1",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "short_circuit",
        "m2",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "short_circuit",
        "m3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("bitwise_ops", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9585",
    ("bitwise_ops", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9585",
    ("bitwise_ops", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9585",
    ("bitwise_ops", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9585",
    ("bitwise_ops", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9585",
    ("debug_prints", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9586",
    (
        "debug_prints",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("debug_prints", "f5"): "https://github.com/squid-protocol/gitgalaxy/issues/9587",
    ("debug_prints", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9587",
    ("debug_prints", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9586",
    ("io", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9593",
    ("io", "p4"): "owner-question OQ3 (is terminal input() an io site, or only debug_prints'?)",
    (
        "io",
        "p6",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9590; https://github.com/squid-protocol/gitgalaxy/issues/9593",
    (
        "io",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "io",
        "m3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("panics_and_aborts", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9588",
    (
        "panics_and_aborts",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("panics_and_aborts", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9589",
    (
        "panics_and_aborts",
        "m2",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "panics_and_aborts",
        "m3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("regex_execution", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9590",
    (
        "regex_execution",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("regex_execution", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9591",
    (
        "regex_execution",
        "m1",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "regex_execution",
        "m2",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9591; owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("thread_sleeps", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9592",
    ("thread_sleeps", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9590",
    (
        "thread_sleeps",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("thread_sleeps", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9594",
    (
        "thread_sleeps",
        "m2",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "thread_sleeps",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9592; owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    (
        "time_date_logic",
        "f3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("time_date_logic", "f5"): "https://github.com/squid-protocol/gitgalaxy/issues/9595",
    (
        "time_date_logic",
        "m1",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
    ("time_date_logic", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9595",
    (
        "time_date_logic",
        "m3",
    ): "owner-question OQ1 (a keyword inside a string literal: STREAM_CONTRACT says it counts, a fake-out expects 0; no issue filed)",
}

# ---------------------------------------------------------------------------------------------------------------------
# branch: an if/elif/else arm, a match and its case arms. Not try/except/assert/raise, not boolean operators.
# ---------------------------------------------------------------------------------------------------------------------
CASES["branch"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def sign(x):
            if x < 0:
                return -1
            return 1
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        def classify_order(order):
            total = order.total
            status = "new"
            if total > 1000:
                status = "large"
            elif total > 100:
                status = "medium"
            elif total > 10:
                status = "small"
            else:
                status = "tiny"
            order.status = status
            return status
        """,
    ),
    C(
        "p3",
        "P3_match_case",
        3,
        r"""
        def handle(cmd):
            match cmd:
                case "go":
                    return 1
                case _:
                    return 0
        """,
    ),
    C(
        "p4",
        "P4_layout",
        4,
        r"""
        def deep(a, b, c):
            def inner(v):
                if v: return 1
                return 0
            if a:
                if b:
                    if c:
                        return inner(a)
            return 0
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        def checks(a, b, c):
            out = []
            if a:
                out.append("a")
            if b:
                out.append("b")
            if c:
                out.append("c")
            return out
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # if x: return 1
            y = x  # else: y = 0
            # elif y:
            return y
        """,
    ),
    C(
        "f2",
        "F2_comment_block",
        0,
        r"""
        def stub(key):
            # if the cache is cold
            # else we fall back to disk
            # elif nothing is found
            # match the key; case closed
            return key
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def sql_text():
            q = "select case when a then b else c end"
            msg = 'if x: y  # else z'
            return q + msg
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def counters(self):
            elif_count = 1
            iffy = 2
            else_branch = 3
            case_id = self.match_count
            return elif_count + iffy + else_branch + case_id + self.elsewhere()
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def guarded(path):
            try:
                data = load(path)
            except ValueError:
                raise
            finally:
                release(path)
            assert data is not None
            return not data
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def mixed_ops(a, b, c):
            total = a & b
            flag = a and b or c
            time.sleep(1)
            print(total, flag)
            return total
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Return x.

            if x is negative, else raise; elif zero return None.
            """
            return x
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        def soft_keywords(rows):
            match = rows[0]
            case = rows[1]
            return match + case
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        def spliced():
            msg = "if a then b \
        else c"
            total = 1 + \
                2
            return msg, total
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r'''
        def route(request, user):
            """Pick a handler. if this were code it would branch, else not."""
            path = request.path  # if path is empty we use /
            handler = None
            method_if = request.method
            if path == "/":
                handler = home
            elif path == "/admin":
                handler = admin
            else:
                handler = missing
            msg = "elif is not a path"
            try:
                result = handler(request)
            except KeyError:
                result = None
            if result is None:
                return not_found(msg)
            return result
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        def parse_flag(text, default):
            # else branch is handled below; if text is None we bail
            flag_if = text
            assert text is not None
            value = text.strip().lower()
            token = "if else elif"
            match value:
                case "yes":
                    return True
                case "no":
                    return False
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return default and token
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        def summarize(items, limit):
            count = len(items)
            label = "items"  # if count > 1 pluralise
            shown = items[:limit]
            if count > limit:
                label = "many " + label
            else:
                label = "few " + label
            elsewhere = [x for x in shown]
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            return {"label": label, "shown": elsewhere, "count": count}
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# short_circuit: `and` / `or` (right operand evaluated only if the left does not decide). Not not, &, |, any/all.
# ---------------------------------------------------------------------------------------------------------------------
CASES["short_circuit"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def both(a, b):
            return a and b
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        def can_edit(user, doc):
            if user is None:
                return False
            name = user.name
            role = user.role
            owner = doc.owner
            if user.active and role == "admin" or owner == name:
                return True
            return False
        """,
    ),
    C(
        "p3",
        "P3_or_default",
        1,
        r"""
        def label(name):
            name = name or "anonymous"
            return name
        """,
    ),
    C(
        "p4",
        "P4_layout",
        3,
        r"""
        def layouts(items, a, b):
            keep = [x for x in items if x and x.ok]
            pick = lambda p, q: p or q
            ready = (
                a
                and b
            )
            return keep, pick, ready
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def first_set(a, b, c):
            return a or b or c
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(a, b):
            # a and b
            x = a  # or b
            return x
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "salt and pepper, or sugar"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            android = 1
            order = 2
            band_or_solo = 3
            sandbox = self.and_gate
            orange = self.or_value
            return android + order + band_or_solo + sandbox + orange
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_short(a, b, c):
            x = not a
            y = a & b
            z = a | b
            w = a < b < c
            v = any([a, b])
            u = all([a, b])
            return x, y, z, w, v, u
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(a):
            if a:
                return 1
            elif a > 3:
                return 2
            time.sleep(1)
            return 3 if a else 4
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(a, b):
            """Return a.

            Not a and b, or neither: the sentence is prose.
            """
            return a
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        def shadow(rows):
            or_ = rows[0]
            and_ = rows[1]
            return or_ + and_
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r'''
        def authorize(request, user, policy):
            """Grant access. The doc says a and b or c but that is prose."""
            token = request.headers.get("token")  # token or None
            ok = user is not None
            band_or_none = policy.band
            if ok and token:
                scope = policy.scope or "read"
            else:
                scope = "none"
            label = "this and that"
            flags = policy.flags & 0xFF
            if not ok:
                return None
            if flags > 3 and band_or_none:
                return scope
            return label
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r'''
        def clean(rows, default):
            """Drop empties."""
            out = []
            cutoff = default or 10
            for row in rows:
                # keep row and row.id
                if row is None:
                    continue
                if row.id > cutoff:
                    out.append(row)
            sandbox = len(out)
            note = "or else"
            record_step(1)
            record_step(2)
            record_step(3)
            return out if sandbox else note
        ''',
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        def validate(form):
            errors = []
            name = form.get("name") or ""
            email = form.get("email") or ""
            if not name:
                errors.append("name")
            if "@" not in email:
                errors.append("email")
            age = form.get("age")
            ok = age is not None and age > 0 and age < 130
            order = len(errors)
            msg = "bad and wrong"  # and or
            record_step(1)
            record_step(2)
            record_step(3)
            return ok, order, msg
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# bitwise_ops: << >> & | ^ ~ and their augmented forms between value operands. Not type unions, **, %, and/or.
# ---------------------------------------------------------------------------------------------------------------------
CASES["bitwise_ops"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def low(x):
            return x & 0xFF
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        7,
        r"""
        def pack(r, g, b):
            r = r & 0xFF
            g = g & 0xFF
            b = b & 0xFF
            value = (r << 16) | (g << 8) | b
            return value
        """,
    ),
    C(
        "p3",
        "P3_rare_forms",
        3,
        r"""
        def rare(x, y):
            a = x ^ y
            b = ~x
            c = y >> 3
            return a, b, c
        """,
    ),
    C(
        "p4",
        "P4_augmented",
        4,
        r"""
        def augmented(flags, mask):
            flags |= mask
            flags &= ~0x1
            flags <<= 2
            return flags
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def twice(a, b, c):
            return a ^ b ^ c
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # x << 2 | 1
            y = x  # & mask
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "a & b << 2 | c ^ d ~e >> 1"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            shift_left = 1
            bitand = 2
            or_mask = 3
            return shift_left + bitand + or_mask + self.xor_count
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def near(a, b, items: int | None = None):
            p = a ** b
            q = a % b
            r = a and b
            s = a or b
            t = a // b
            u = not a
            return p, q, r, s, t, u, items
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def others(a):
            if a:
                time.sleep(1)
            print(a)
            return a * 2 + 1 - 3 / 4
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Mask with x & 0xFF, shift x << 2, or x | y.  ~x and x ^ y too."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_decorator_matmul",
        0,
        r"""
        def products(a, b, *args, **kwargs):
            c = a @ b
            d = [*args]
            e = {**kwargs}
            return c, d, e
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r'''
        def checksum(data, seed):
            """Fold bytes. Not bit twiddling in this docstring: x << 2 | y."""
            acc = seed  # acc & 0xFF is kept below
            width = 8
            mask = 0xFFFF
            for b in data:
                acc = (acc << 1) ^ b
                acc = acc & mask
            label = "a|b"
            size: int | None = None
            total = acc % 255
            if total > width and label:
                size = total
            record_step(1)
            record_step(2)
            return acc | 0x1, size
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        def pick_flags(opts, defaults):
            enabled = 0
            names = ["a", "b"]
            # enabled |= 1 << 3   (old code)
            for name in names:
                if name in opts:
                    enabled = enabled or 1
            has = enabled & 0x1
            note = "set & unset"
            shift = defaults ** 2
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            return has, note, shift, ~enabled
        """,
    ),
    C(
        "m3",
        "M_mixed",
        7,
        r'''
        def rgb565(r, g, b):
            """Convert 8-bit channels to 565. The text x >> 3 is just prose."""
            red = r >> 3
            green = g >> 2
            blue = b >> 3
            out = (red << 11) | (green << 5)
            out = out | blue
            msg = f"packed {out:04x} & done"
            bit_or = 0
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            return out, msg, bit_or
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# debug_prints: console/diagnostic output for a developer (print, pprint, trace dumps). Not file-addressed, not logging.
# ---------------------------------------------------------------------------------------------------------------------
CASES["debug_prints"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def show(x):
            print(x)
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        def load_config(path, defaults):
            cfg = dict(defaults)
            text = read_text(path)
            print("loading", path)
            for line in text.splitlines():
                key, _, value = line.partition("=")
                cfg[key.strip()] = value.strip()
            print(f"loaded {len(cfg)} keys")
            return cfg
        """,
    ),
    C(
        "p3",
        "P3_pprint_trace",
        2,
        r"""
        def dump(obj):
            pprint(obj)
            traceback.print_exc()
        """,
    ),
    C(
        "p4",
        "P4_layout",
        3,
        r"""
        def layouts(items):
            show = lambda v: print(v)
            for item in items:
                if item:
                    print(item)
            return show, print(
                "multi",
                "line",
            )
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def two(a, b):
            print(a); print(b)
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        1,
        r"""
        def qualified(x):
            builtins.print(x)
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # print(x)
            y = x  # print("debug")
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "call print(x) to see it, then pprint(y)"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self, doc):
            blueprint = make()
            my_print(doc)
            self.print_total = 1
            printer = Printer()
            return blueprint, printer.run(), print_report(doc), self.pprint_width
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_console(log_f, out, logger, msg):
            print(msg, file=log_f)
            logger.info(msg)
            logging.debug(msg)
            out.write(msg)
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(path):
            time.sleep(1)
            f = open(path)
            return json.loads(f.read())
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Example usage:

            >>> print(x)
            >>> pprint(x)
            """
            return x
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        def shadow(rows):
            print_ = rows[0]
            pprint_style = rows[1]
            return print_ + pprint_style
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r'''
        def sync(client, items):
            """Push items. Example: print(items) in a REPL."""
            logger = get_logger()
            sent = 0
            print("starting sync")
            for item in items:
                logger.info("sending %s", item)
                client.send(item)  # print(item) when debugging
                sent += 1
            blueprint = "print(sent)"
            if sent == 0:
                pprint(items)
            print(f"sent={sent}", blueprint)
            record_step(1)
            record_step(2)
            return sent
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        def export(rows, out_path):
            report = []
            with open(out_path, "w") as fh:
                for row in rows:
                    print(row, file=fh)
                    report.append(row)
            logging.info("wrote %d", len(report))
            label = "print_me"
            my_print = len(report)
            if my_print > 100:
                print("large export", label)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return report
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r'''
        def trace(step, state):
            # print(state) was here before
            state["n"] = state.get("n", 0) + 1
            pprint(state)
            if step > 3:
                print("step", step)
            traceback.print_stack()
            doc = """print(state) is shown as text"""
            printer = state.get("printer")
            if printer:
                print(doc)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return state
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# io: an operation that moves data between the program and a file, stream, socket, device, terminal or external store.
# One snippet holds one operation per planted site; in-memory buffers and path arithmetic are not io.
# ---------------------------------------------------------------------------------------------------------------------
CASES["io"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def opener(path):
            f = open(path)
            return f
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        1,
        r"""
        def count_lines(path):
            total = 0
            blanks = 0
            for line in open(path):
                total += 1
                if not line.strip():
                    blanks += 1
            ratio = blanks / total if total else 0
            return total, blanks, ratio
        """,
    ),
    C(
        "p3",
        "P3_network_call",
        1,
        r"""
        def fetch(url):
            return urllib.request.urlopen(url)
        """,
    ),
    C(
        "p4",
        "P4_terminal_input",
        1,
        r"""
        def ask():
            return input("name? ")
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def two_files(p1, p2):
            a = open(p1); b = open(p2)
            return a, b
        """,
    ),
    C(
        "p6",
        "P6_aliased",
        1,
        r"""
        def aliased(url):
            import urllib.request as ur
            return ur.urlopen(url)
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(path):
            # open(path)
            x = path  # input("x")
            return x
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text(name):
            return "failed to open " + name
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self, door):
            reopen = door.is_open
            open_count = 3
            opener_id = self.openings
            return reopen, open_count, opener_id, open_door(door)
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def in_memory(a, b):
            buf = io.StringIO()
            p = os.path.join(a, b)
            s = json.dumps({"a": a})
            return buf, p, s, len(s), sorted([a, b])
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            y = x ** 2
            if y > 3:
                raise ValueError(y)
            return y
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(path):
            """Callers do open(path) or input() themselves; this returns path."""
            return path
        ''',
    ),
    C(
        "m1",
        "M_mixed",
        1,
        r'''
        def sync_config(path, url):
            """Read a local file then post it. Example: open(path)."""
            reopen = False
            cfg = {}
            with open(path) as fh:
                cfg["text"] = ""
            label = "open the file and urlopen it"
            key = os.path.join(path, "x")
            blob = json.dumps(cfg)  # open(blob) is not meant
            if reopen:
                cfg["again"] = key
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return label, blob
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        def pipeline(src, dst, url):
            data = open(src)
            name = input("tag: ")
            payload = io.BytesIO(b"x")
            tmp = os.path.join(dst, name)
            is_open = payload.closed
            # open(dst) would clobber
            doc = "open(dst)"
            resp = requests.get(url)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            return data, tmp, is_open, doc, resp
        """,
    ),
    C(
        "m3",
        "M_mixed",
        1,
        r'''
        def read_one(path):
            """Return the first line of path (opened lazily)."""
            parts = os.path.split(path)
            stem = parts[1]
            opener_ref = None
            count = 0
            handle = open(path, "r", encoding="utf-8")
            opened_at = "not open yet"
            sig = stem.upper() + opened_at
            total = count + len(sig)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            return handle, opener_ref, total
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# panics_and_aborts: a raise or a process-exit call that ends the current execution context. Not handlers or warnings.
# ---------------------------------------------------------------------------------------------------------------------
CASES["panics_and_aborts"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def fail(msg):
            raise ValueError(msg)
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        def load(path, strict):
            if not path:
                raise ValueError("path required")
            data = read(path)
            if strict and not data:
                raise RuntimeError("empty file: " + path)
            cleaned = data.strip()
            return cleaned
        """,
    ),
    C(
        "p3",
        "P3_exit_calls",
        3,
        r"""
        def stop(code):
            if code == 1:
                sys.exit(1)
            if code == 2:
                os._exit(2)
            raise SystemExit(code)
        """,
    ),
    C(
        "p4",
        "P4_reraise_chain",
        2,
        r"""
        def wrap(x):
            try:
                return convert(x)
            except KeyError as exc:
                raise ConfigError("bad") from exc
            except ValueError:
                raise
        """,
    ),
    C(
        "p5",
        "P5_builtin_exit",
        1,
        r"""
        def quit_now():
            exit(3)
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # raise ValueError(x)
            y = x  # sys.exit(1)
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "will raise an error then sys.exit(1)"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            raised = True
            raise_on_error = self.raise_on_error
            exits = []
            ok = self.exit_code
            return raised, raise_on_error, exits, ok, self.__exit__
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_aborting(x):
            warnings.warn("careful")
            logging.error("bad %s", x)
            try:
                return int(x)
            except ValueError:
                return None
            finally:
                cleanup()
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            if x:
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
            """This function does not raise ValueError and never calls sys.exit()."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        def shadow(rows):
            exit = rows[0]
            panic = rows[1]
            return exit + panic
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r'''
        def connect(host, port, retries):
            """Open a link. Callers must raise if it fails, so this does not."""
            attempts = 0
            raised = None
            while attempts < retries:
                try:
                    return dial(host, port)
                except OSError as exc:
                    raised = exc  # raise later
                attempts += 1
            logging.error("gave up on %s", host)
            if raised is not None:
                raise ConnectionError(host) from raised
            record_step(1)
            record_step(2)
            raise TimeoutError("no attempts made")
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        def main(argv):
            args = parse(argv)
            exits = args.exits
            msg = "calling sys.exit(2) is not done here"
            warnings.warn(msg)
            try:
                run(args)
            except KeyboardInterrupt:
                print("interrupted")
            finally:
                flush()
            # os._exit(1) was removed
            if exits:
                sys.exit(0)
            record_step(1)
            return 0
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r'''
        def check_all(items):
            """Validate. See raise_on_error; docs say raise ValueError."""
            raise_on_error = True
            seen = set()
            for item in items:
                if item in seen:
                    raise ValueError("duplicate")
                seen.add(item)
            if not seen:
                raise LookupError("nothing")
            note = "exit(1)"
            if raise_on_error and len(seen) > 99:
                exit(1)
            record_step(1)
            record_step(2)
            return note
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# regex_execution: a regex match/search/sub/split/compile/findall call. Not str.split/replace/startswith, fnmatch.
# ---------------------------------------------------------------------------------------------------------------------
CASES["regex_execution"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def is_num(s):
            return re.match(r"\d+", s)
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        def parse_version(text):
            text = text.strip()
            m = re.search(r"(\d+)\.(\d+)", text)
            if m is None:
                return None
            major = int(m.group(1))
            minor = int(m.group(2))
            tail = re.sub(r"\s+", " ", text[m.end():])
            return major, minor, tail
        """,
    ),
    C(
        "p3",
        "P3_split_findall",
        2,
        r"""
        def tokens(s):
            parts = re.split(r"[,;]", s)
            nums = re.findall(r"\d+", s)
            return parts, nums
        """,
    ),
    C(
        "p4",
        "P4_compile_and_use",
        2,
        r"""
        PAT = re.compile(r"^[a-z]+$")
        def check(word):
            return PAT.fullmatch(word)
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def twice(a, b):
            return re.match("x", a), re.match("y", b)
        """,
    ),
    C(
        "p6",
        "P6_aliased_import",
        1,
        r"""
        from re import sub as resub
        def squeeze(s):
            return resub(r"\s+", " ", s)
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(s):
            # re.match(r"x", s)
            y = s  # re.sub("a", "b", s)
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "use re.compile or re.search for this"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self, s):
            pre_search = 1
            rematch = 2
            subtotal = self.sub_total
            core = self.core.subs
            return pre_search, rematch, subtotal, core
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def not_regex(s):
            a = s.split(",")
            b = s.replace("a", "b")
            c = s.startswith("x")
            d = fnmatch.fnmatch(s, "*.py")
            e = "x" in s
            return a, b, c, d, e, s.find("y")
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(s):
            time.sleep(1)
            return json.loads(s)
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(s):
            """Callers use re.match(pattern, s) or re.sub(a, b, s) for this."""
            return s
        ''',
    ),
    C(
        "f8",
        "F8_method_named_search",
        0,
        r"""
        class Index:
            def search(self, key):
                return self.table.get(key)

            def find(self, key):
                return self.index.search(key)
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r'''
        def normalize(lines):
            """Clean lines. Docs mention re.sub(x, y, s) but it is prose."""
            out = []
            header = re.compile(r"^#+\s")
            for line in lines:
                line = line.strip()  # re.match would be slower
                if header.match(line):
                    continue
                line = line.replace("\t", " ")
                out.append(re.sub(r"\s+", " ", line))
            subtotal = len(out)
            note = "re.compile"
            record_step(1)
            record_step(2)
            record_step(3)
            return out, subtotal, note
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        def route(path, table):
            parts = path.split("/")
            key = parts[1] if len(parts) > 1 else ""
            hit = table.search(key)
            rematch = None
            if fnmatch.fnmatch(key, "a*"):
                rematch = re.match(r"a(.*)", key)
            # re.findall(...) was used before
            doc = "re.split"
            sub_path = re.split(r"/+", path)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            return hit, rematch, doc, sub_path
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r'''
        def scrub(text, rules):
            """Apply rules. (re.sub is prose here.)"""
            result = text.lower()
            for pat, rep in rules:
                result = re.sub(pat, rep, result)
            words = re.findall(r"\w+", result)
            first = re.search(r"\d", result)
            pre_search = 0
            if first:
                pre_search = first.start()
            parts = re.split(r"\n", result)
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return words, pre_search, parts, result.split()
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# thread_sleeps: a call that blocks the current thread or forces a delay (sleep, timed wait, timer deferral).
# ---------------------------------------------------------------------------------------------------------------------
CASES["thread_sleeps"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def pause():
            time.sleep(1)
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        1,
        r"""
        def poll(client, job):
            status = client.status(job)
            attempts = 0
            while status != "done":
                attempts += 1
                if attempts > 50:
                    return None
                time.sleep(0.5)
                status = client.status(job)
            return status
        """,
    ),
    C(
        "p3",
        "P3_async_sleep",
        1,
        r"""
        async def tick():
            await asyncio.sleep(2)
        """,
    ),
    C(
        "p4",
        "P4_timed_wait",
        1,
        r"""
        def wait_for(event):
            return event.wait(timeout=2.0)
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def twice():
            time.sleep(0.1); time.sleep(0.2)
        """,
    ),
    C(
        "p6",
        "P6_aliased",
        1,
        r"""
        from time import sleep as nap
        def rest():
            nap(1)
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # time.sleep(5)
            y = x  # await asyncio.sleep(1)
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "going to time.sleep(5) soon"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self):
            sleeper = Worker()
            sleepy_time = 3
            self.sleep_ms = 5
            return sleeper, sleepy_time, self.bedsleep
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        def clocks(q, ev):
            a = time.time()
            b = time.perf_counter()
            c = q.get_nowait()
            ev.set()
            return a, b, c
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(s):
            delay = datetime.timedelta(seconds=5)
            print(delay)
            return s
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Does not call time.sleep(1) or asyncio.sleep(1); returns x."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_method_def_named_sleep",
        0,
        r"""
        class Worker:
            def sleep(self):
                self.state = "idle"
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r'''
        def retry(fn, tries):
            """Retry fn. Never time.sleep(9) in the docstring."""
            delay = 1
            sleeper = None
            for n in range(tries):
                try:
                    return fn()
                except OSError:
                    time.sleep(delay)  # backoff
                    delay *= 2
            note = "asyncio.sleep"
            stamp = time.time()
            sleeper = threading.Event().wait(timeout=delay)
            record_step(1)
            record_step(2)
            return note, stamp, sleeper
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        async def heartbeat(conn, period):
            sleepy_time = period
            while conn.alive:
                await conn.ping()
                # await asyncio.sleep(1) in old code
                await asyncio.sleep(sleepy_time)
            deadline = time.monotonic() + 5
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            record_step(7)
            record_step(8)
            return deadline, "time.sleep"
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r'''
        def staged(steps):
            """Run steps with pauses."""
            results = []
            ev = threading.Event()
            for step in steps:
                results.append(step())
                time.sleep(0.01)
            ev.wait(5)
            timer = threading.Timer(3.0, ev.set)
            self_sleep = "sleep(1)"
            timer.start()
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            return results, self_sleep
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# time_date_logic: instantiating or computing with a clock or calendar value (now, today, timedelta, strftime, tz).
# ---------------------------------------------------------------------------------------------------------------------
CASES["time_date_logic"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        def stamp():
            return datetime.now()
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        def deadline_text(hours):
            now = datetime.now()
            deadline = now + timedelta(hours=hours)
            label = deadline.strftime("%Y-%m-%d %H:%M")
            return label
        """,
    ),
    C(
        "p3",
        "P3_epoch_and_today",
        2,
        r"""
        def epochs():
            a = time.time()
            b = date.today()
            return a, b
        """,
    ),
    C(
        "p4",
        "P4_parse",
        1,
        r"""
        def parse(text):
            return datetime.strptime(text, "%Y-%m-%d")
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        def span():
            t0, t1 = time.time(), time.time()
            return t1 - t0
        """,
    ),
    C(
        "p6",
        "P6_aliased",
        2,
        r"""
        import datetime as dt
        from datetime import timedelta as td
        def window():
            start = dt.datetime.now()
            return start + td(days=2)
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # datetime.now()
            y = x  # time.time() + timedelta(days=1)
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def text():
            return "created via datetime.now() at time.time()"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def names(self, row):
            runtime = 1
            my_datetime = row[0]
            uptime = self.uptime_s
            date_str = row[1]
            return runtime, my_datetime, uptime, date_str, self.timestamp_field
        """,
    ),
    C(
        "f5",
        "F5_annotations_only",
        0,
        r"""
        def age(born: datetime.date, at: datetime.datetime) -> datetime.timedelta:
            return born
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
            """Not datetime.now(), not timedelta(days=1), not time.time(): prose."""
            return x
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        def shadow(rows):
            time = rows[0]
            date = rows[1]
            return time + date
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r'''
        def audit_entry(user, action):
            """Record an audit row (see datetime.now() in the docs: prose)."""
            runtime = 0  # time.time() measured elsewhere
            created = datetime.now()
            expires = created + timedelta(days=30)
            ts = expires.strftime("%s")
            date_str = "date.today()"
            row = {"user": user, "action": action, "ts": ts, "d": date_str}
            time_sleep = row
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            return row, runtime, time_sleep
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        def elapsed(fn, args):
            start = time.time()
            result = fn(*args)
            end = time.time()
            uptime = end - start
            print("done", uptime)
            time.sleep(0.01)
            label: datetime.timedelta = None
            record_step(1)
            record_step(2)
            record_step(3)
            record_step(4)
            record_step(5)
            record_step(6)
            record_step(7)
            return result, uptime, label
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r'''
        def rotate(path, keep_days):
            """Archive old logs."""
            today = date.today()
            cutoff = today - timedelta(days=keep_days)
            my_datetime = "datetime.utcnow()"
            names = [p for p in os.listdir(path)]
            kept = []
            for name in names:
                when = datetime.fromtimestamp(os.stat(name).st_mtime)
                if when < cutoff:
                    kept.append(name)
            # date.today() is cached above
            record_step(1)
            record_step(2)
            record_step(3)
            return kept, my_datetime, tz_label(cutoff)
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# decorators: an @decorator line attached to the declaration it precedes. Not `a @ b`, not emails, not manual wrapping.
# ---------------------------------------------------------------------------------------------------------------------
CASES["decorators"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        @cache
        def square(x):
            return x * x
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        class Views:
            @app.route("/users")
            @login_required
            def users(self, request):
                rows = self.db.query("users")
                page = request.args.get("page", 1)
                total = len(rows)
                return render("users.html", rows=rows, page=page, total=total)
        """,
    ),
    C(
        "p3",
        "P3_class_and_property",
        3,
        r"""
        @dataclass(frozen=True)
        class Point:
            x: int
            y: int

            @property
            def norm(self):
                return self.x + self.y

            @staticmethod
            def origin():
                return Point(0, 0)
        """,
    ),
    C(
        "p4",
        "P4_multiline_and_factory",
        2,
        r"""
        def retrying(times):
            def deco(fn):
                @functools.wraps(fn)
                def inner(*a, **kw):
                    return fn(*a, **kw)
                return inner
            return deco

        @retrying(
            times=3,
        )
        def run():
            pass
        """,
    ),
    C(
        "p5",
        "P5_qualified_attribute",
        1,
        r"""
        @pytest.mark.parametrize("n", [1, 2])
        def test_n(n):
            assert n
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        def noop(x):
            # @cache
            y = x  # @property
            return y
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        def contact():
            return "mail joe@example.com or use @dataclass"
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        def manual(fn):
            decorated = wrap(fn)
            decorators = [wrap, cache]
            return decorated, decorators
        """,
    ),
    C(
        "f5",
        "F5_matmul",
        0,
        r"""
        def products(a, b):
            c = a @ b
            c @= b
            return c
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        def other(x):
            time.sleep(1)
            if x:
                print(x)
            return lambda y: y + x
        """,
    ),
    C(
        "f7",
        "F7_docstring",
        0,
        r'''
        def documented(x):
            """Use @cache or @dataclass here.

            :param x: value
            @param y: ignored
            """
            return x
        ''',
    ),
    C(
        "f8",
        "F8_annotations",
        0,
        r"""
        def typed(x: int, y: "str" = "a") -> None:
            z: list[int] = [x]
            return None
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r'''
        class Service:
            """Docs: the @cache decorator is described here, not applied."""

            @staticmethod
            def parse(raw):
                email = "ops@example.com"  # @property is not used
                decorated = wrap(raw)
                return email, decorated

            @cache
            def lookup(self, key):
                value = self.table.get(key)
                note = "@staticmethod"
                return value, note

            @property
            def size(self):
                record_step(1)
                return len(self.table)
        ''',
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        def make_handlers(app):
            # @app.route would be the usual way
            def index():
                return "home"

            @app.route("/a")
            def a():
                return "a"

            @app.route("/b")
            def b():
                x = [[1, 2], [3, 4]]
                y = x[0] @ x[1]
                return "b" + str(y)

            record_step(1)
            record_step(2)
            record_step(3)
            return index, a, b
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r'''
        @dataclass
        class Config:
            name: str
            retries: int = 3

            @classmethod
            def from_env(cls, env):
                decorators = env.get("DECORATORS")
                return cls(env["NAME"], decorators)

            @functools.lru_cache(maxsize=None)
            def expensive(self, n):
                text = "@dataclass"
                return n * 2, text

            @abc.abstractmethod
            def run(self):
                record_step(1)
                """Run. See @property for details."""
        ''',
    ),
]

XFAIL[("branch", "a1")] = "owner-question OQ7 (does a ternary `a if c else b` count 1 or 2 branch hits?)"
XFAIL[("bitwise_ops", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9585"
XFAIL[("io", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9594"
XFAIL[("time_date_logic", "a1")] = "https://github.com/squid-protocol/gitgalaxy/issues/9611"

# Cases added after the run, from the independent blind review (reported as added_after_run, not in the headline).
ADDED.setdefault("branch", []).append(
    C(
        "a1",
        "A_loops_ternary",
        3,
        r"""
        def pick(xs, n):
            while n > 0:
                n -= 1
            for x in xs:
                use(x)
            return xs[0] if xs else None
""",
    )
)
ADDED.setdefault("short_circuit", []).append(
    C(
        "a1",
        "A_walrus_continuation",
        4,
        r"""
        def ready(a, b, c):
            while a and b:
                a = a.next
            ok = a \
                and c
            assert ok or b, "no"
            if (n := f(a)) and n > 1:
                return n
            return None
""",
    )
)
ADDED.setdefault("bitwise_ops", []).append(
    C(
        "a1",
        "A_bit_test",
        5,
        r"""
        def bit(x, n, m):
            on = (x >> n) & 1
            mask = ~(1 << n)
            x ^= m
            return on, mask, x
""",
    )
)
ADDED.setdefault("debug_prints", []).append(
    C(
        "a1",
        "A_reference_not_call",
        0,
        r"""
        def wire(xs):
            cb = print
            return cb
""",
    )
)
ADDED.setdefault("panics_and_aborts", []).append(
    C(
        "a1",
        "A_abort_quit",
        3,
        r"""
        def die(code):
            if code == 1:
                os.abort()
            if code == 2:
                quit()
            raise NotImplementedError
""",
    )
)
ADDED.setdefault("regex_execution", []).append(
    C(
        "a1",
        "A_finditer_subn",
        3,
        r"""
        def scan(s):
            for m in re.finditer(r"\d", s):
                use(m)
            ok = re.fullmatch(r"x+", s)
            out, n = re.subn(r"a", "b", s)
            return ok, out, n
""",
    )
)
ADDED.setdefault("thread_sleeps", []).append(
    C(
        "a1",
        "A_sleep_as_data",
        0,
        r"""
        def cfg():
            return {"sleep": 5, "sleep_ms": 10, "timeout": 3}
""",
    )
)
ADDED.setdefault("time_date_logic", []).append(
    C(
        "a1",
        "A_constructors",
        2,
        r"""
        def c():
            a = datetime(2024, 1, 1)
            b = date(2020, 1, 2)
            return a, b
""",
    )
)
ADDED.setdefault("decorators", []).append(
    C(
        "a1",
        "A_matmul_parens",
        0,
        r"""
        def mm(a, b, c):
            y = (a
                 @ b)
            return y @ c
""",
    )
)
ADDED.setdefault("io", []).append(
    C(
        "a1",
        "A_method_named_open",
        0,
        r"""
        class Door:
            def open(self):
                self.state = "open"
            def read_state(self):
                return self.state
""",
    )
)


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
    ast.parse(code)


@pytest.mark.parametrize("fam,cid,k,code", _params())
def test_planted_count(fam, cid, k, code):
    assert run_snippet(LANGUAGE, fam, code) == k
