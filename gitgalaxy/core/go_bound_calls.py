"""Go calls a flat regex cannot name: import aliases and method calls on typed values (#9810, #9815, #9821, #9827).

Go's family rules are vocabularies of package-qualified spellings (`fmt.Println`, `time.Sleep`, `reflect.ValueOf`). Two
shapes lie outside them:

* an import that renames its package (`import f "fmt"`, `import t "time"`): `f.Println(x)` is `fmt.Println(x)`;
* a method call on a value whose type only the declaration shows: `t.In(loc)` and `now.Sub(d)` on a `time.Time`,
  `f.SetInt(7)` on a `reflect.Value`, `l.Info("up")` on a `*zap.Logger`, `s.logger.Errorf(...)`.

This module reads one file segment and reports the call spans the family's own rule did not see, as
`{family: [(start, end), ...]}`. Two texts are read: `code` (strings intact, for the import lines' path strings) and
`safe` (the same length, string and comment content blanked, for every call match). A value is "bound" to a kind by a
declaration of its type (`t time.Time`, `v reflect.Value`, `l *zap.Logger`) or by assignment from a constructor of the
kind (`now := time.Now()`, `v := reflect.ValueOf(x).Elem()`) or from a deriving method of a bound value
(`f := v.Field(i)`, `end := start.Add(d)`), inside the enclosing top-level function only. Bounded and linear: every
pattern uses disjoint character classes, a call's closing paren is found by one bounded walk.
"""

from __future__ import annotations

import itertools
import re
from typing import Any

# alias -> package: only packages whose rules the aliasing matters for
_ALIAS_PACKAGES = frozenset(
    {
        "fmt",
        "os",
        "time",
        "regexp",
        "log",
        "runtime",
        "io",
        "ioutil",
        "http",
        "net",
        "filepath",
        "bufio",
        "syscall",
        "exec",
    }
)
# the families whose rule is a `pkg.Name` vocabulary of those packages
ALIAS_FAMILIES = (
    "debug_prints",
    "io",
    "thread_sleeps",
    "time_date_logic",
    "regex_execution",
    "panics_and_aborts",
    "telemetry",
)

_IMPORT_SPEC = re.compile(r'(?m)^[ \t]*(?:import[ \t]+)?([A-Za-z_]\w*)[ \t]+"([\w./~+-]{1,200})"[ \t]*(?://[^\n]*)?$')
_PREFILTER_IMPORT = re.compile(r"\bimport\b")


def alias_bindings(code: str) -> dict[str, str]:
    """Local alias -> package name for the renaming imports of `code`, restricted to `_ALIAS_PACKAGES`."""
    if not _PREFILTER_IMPORT.search(code):
        return {}
    out: dict[str, str] = {}
    for m in _IMPORT_SPEC.finditer(code):
        alias, path = m.group(1), m.group(2)
        pkg = path.rsplit("/", 1)[-1]
        if alias != pkg and pkg in _ALIAS_PACKAGES:
            out[alias] = pkg
    return out


def _alias_hits(code: str, safe: str, rules: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
    hits: dict[str, list[tuple[int, int]]] = {}
    for alias, pkg in alias_bindings(code).items():
        call = re.compile(r"(?<![\w.])" + re.escape(alias) + r"\.([A-Za-z_]\w*)")
        for m in call.finditer(safe):
            probe = pkg + "." + m.group(1) + safe[m.end() : m.end() + 40]
            for fam in ALIAS_FAMILIES:
                rule = rules.get(fam)
                if rule is not None and rule.match(probe):
                    hits.setdefault(fam, []).append((m.start(), m.end()))
    return hits


# ---- typed values -------------------------------------------------------------------------------------------------

_NAMES = r"([A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*)"
_LOG_LEVEL = r"(?:Debug|Info|Warn|Warning|Error|Trace|Print|Notice)(?:f|ln|w)?"


class _Kind:
    def __init__(
        self,
        family: str,
        trigger: str,
        type_re: str,
        ctor_re: str,
        count: frozenset[str] | re.Pattern[str] | None,
        derive: frozenset[str] | None,
    ) -> None:
        self.family = family
        self.trigger = re.compile(trigger)
        self.type_re = re.compile(_NAMES + r"[ \t]+\*?(?:" + type_re + r")\b")
        self.ctor = re.compile(r"(?<![\w.])(?:" + ctor_re + r")[ \t]*\(")
        self.count = count
        self.derive = derive

    def counts(self, method: str) -> bool:
        if self.count is None:
            return True
        if isinstance(self.count, frozenset):
            return method in self.count
        return bool(self.count.fullmatch(method))


_REFLECT = _Kind(
    "reflection_metaprogramming",
    r"\breflect\.",
    r"reflect\.(?:Value|Type|StructField|Method)",
    r"reflect\.[A-Z]\w*",
    None,
    frozenset(
        {
            "Field",
            "FieldByName",
            "FieldByIndex",
            "Elem",
            "Index",
            "MapIndex",
            "Method",
            "MethodByName",
            "Addr",
            "Type",
            "Slice",
        }
    ),
)
_TIME = _Kind(
    "time_date_logic",
    r"\btime\.",
    r"time\.(?:Time|Duration|Location)",
    r"time\.(?:Now|Parse|ParseInLocation|Date|Unix|UnixMilli|Since|Until|LoadLocation)",
    frozenset({"Format", "In", "Add", "Sub", "AddDate", "Unix", "UnixMilli", "Truncate"}),
    frozenset({"Add", "AddDate", "In", "Truncate", "Round", "UTC", "Local"}),
)
_LOGGER = _Kind(
    "telemetry",
    r"(?i:logger|zap\.|slog\.|logrus\.|zerolog\.)",
    r"(?:zap|zerolog|logrus|slog)\.\w*(?:Logger|Entry|Event)",
    r"zap\.(?:L|S)|logrus\.With\w*|slog\.With",
    re.compile(_LOG_LEVEL),
    frozenset(
        {"With", "WithField", "WithFields", "WithError", "WithContext", "WithGroup", "Named", "Sugar", "WithOptions"}
    ),
)
_KINDS = (_REFLECT, _TIME, _LOGGER)

_METHOD_CALL = re.compile(r"[ \t]*\.[ \t]*([A-Za-z_]\w*)[ \t]*\(")
_ASSIGN = re.compile(
    r"(?:^|[;{(])[ \t]*(?:(?:if|for|switch|var)[ \t]+)?([A-Za-z_]\w*)(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*[ \t]*(?::=|=)[ \t]*&?",
    re.M,
)
_CHAIN_HEAD = re.compile(r"([A-Za-z_]\w*)[ \t]*\.[ \t]*([A-Za-z_]\w*)[ \t]*\(")
_LOGGER_NAME = re.compile(r"(?<![\w])(?:[A-Za-z_]\w*\.)*((?:[A-Za-z_]\w*)?[Ll]ogger\w*)(?=[ \t]*\.)")
_FUNC_LINE = re.compile(r"(?m)^func\b")
_MAX_WALK = 4000


def _close(s: str, open_idx: int) -> int:
    """Index just past the `)` matching the `(` at `open_idx`, or -1 (bounded walk)."""
    depth = 0
    end = min(len(s), open_idx + _MAX_WALK)
    for i in range(open_idx, end):
        ch = s[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    return -1


def _walk_chain(s: str, pos: int, kind: _Kind, out: list[tuple[int, int]]) -> bool:
    """Follow `.M(...)` links from `pos`; record the counted ones. True when the chain's value stays of the kind."""
    stays = True
    while True:
        m = _METHOD_CALL.match(s, pos)
        if not m:
            return stays
        method = m.group(1)
        if kind.counts(method):
            out.append((pos, m.end()))
        close = _close(s, m.end() - 1)
        if kind.derive is not None and method not in kind.derive:
            return False
        if close < 0:
            return False
        pos = close
        stays = True


def _kind_hits(chunk: str, base: int, kind: _Kind, out: list[tuple[int, int]]) -> None:
    bound: set[str] = set()
    for tm in kind.type_re.finditer(chunk):
        bound.update(n.strip() for n in tm.group(1).split(","))
    if kind is _LOGGER:
        for lm in _LOGGER_NAME.finditer(chunk):
            if lm.group(1) != "log":
                tail = lm.end()
                local: list[tuple[int, int]] = []
                _walk_chain(chunk, tail, kind, local)
                out.extend((a + base, b + base) for a, b in local)
    # a constructor call, then its chain; an assignment from one (or from a deriving method of a bound name) binds
    for _ in range(3):
        grew = False
        for am in _ASSIGN.finditer(chunk):
            name = am.group(1)
            if name in bound:
                continue
            rest = am.end()
            cm = kind.ctor.match(chunk, rest)
            if cm:
                close = _close(chunk, cm.end() - 1)
                if close > 0:
                    probe: list[tuple[int, int]] = []
                    if _walk_chain(chunk, close, kind, probe):
                        bound.add(name)
                        grew = True
                continue
            hm = _CHAIN_HEAD.match(chunk, rest)
            if hm and hm.group(1) in bound and (kind.derive is None or hm.group(2) in kind.derive):
                close = _close(chunk, hm.end() - 1)
                probe = []
                if close > 0 and _walk_chain(chunk, close, kind, probe):
                    bound.add(name)
                    grew = True
        if not grew:
            break
    for cm in kind.ctor.finditer(chunk):
        close = _close(chunk, cm.end() - 1)
        if close > 0:
            local = []
            _walk_chain(chunk, close, kind, local)
            out.extend((a + base, b + base) for a, b in local)
    for name in bound:
        for nm in re.finditer(r"(?<![\w.])" + re.escape(name) + r"(?=[ \t]*\.)", chunk):
            local = []
            _walk_chain(chunk, nm.end(), kind, local)
            out.extend((a + base, b + base) for a, b in local)


def extra_hits(code: str, safe: str, rules: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
    """`{family: [(start, end), ...]}` for the aliased-package and typed-value calls of one Go segment."""
    hits = _alias_hits(code, safe, rules)
    active = [k for k in _KINDS if k.trigger.search(safe)]
    if active:
        starts = [m.start() for m in _FUNC_LINE.finditer(safe)]
        bounds = [0, *starts, len(safe)] if not starts or starts[0] != 0 else [*starts, len(safe)]
        for a, b in itertools.pairwise(bounds):
            chunk = safe[a:b]
            for kind in active:
                fam_hits: list[tuple[int, int]] = []
                _kind_hits(chunk, a, kind, fam_hits)
                if fam_hits:
                    hits.setdefault(kind.family, []).extend(fam_hits)
    for fam, spans in hits.items():
        hits[fam] = sorted(set(spans))
    return hits
