"""Proto `lean` (#10900): drop what a structured port declares but never uses, as a text pass over the finished Java.

Nothing here changes what the program does. Each rule states why:
- **Unreachable tail of `runAll`.** A paragraph that cannot return normally (no `return` in it, and a line at its top
  level is a `throw` or a call to another such paragraph) ends the program, so the calls after it never run. Only a
  plain `runAll` (its calls in order, no HANDLE exits) is cut.
- **Private methods nothing calls**, and the methods of a ports interface nothing calls (both declarations).
- **Dead stores.** A private item assigned but never read: its assignments go when the value is built by calls that
  only compute (`_PURE`); one assignment that does not qualify keeps the item. A byte `Field` only ever stored into is
  the same, when no other view of its storage is left and nothing names the storage but its image.
- **Round trips.** An item only ever copied out of its own bytes (`unpack_`, its initial value) and back into them
  (`pack_`): without it the bytes stay as they are, which is what the copy left. Any other use or store keeps it.
- **Storages with no view left**: the block, its image and the copy that fills it.
Repeated until nothing changes: a dropped method may hold the last read of a field.

Public members (the entries the harness and the callers use) are never dropped."""

from __future__ import annotations

import re
import textwrap
from collections import Counter

_RUN, _INIT = "runAll", "initialState"  # the port's own methods: every paragraph in order; the VALUE clauses
# (`(?<![^\n])` is `^` of re.M: the ReDoS check reads `^` as JavaScript does, after more characters than \n)
_WORD = re.compile(r"[A-Za-z_$][\w$]*")
# one scan: an apostrophe in a comment opens no literal, and a `//` in a literal no comment
# (the closing mark is optional, so that no start of an unclosed one is scanned to the end again and again)
_SKIP = re.compile(r'/\*(?:[^*]|\*(?!/))*(?:\*/)?|//[^\n]*|"(?:\\.|[^"\\\n])*"?|\'(?:\\.|[^\'\\\n])*\'?', re.S)
_METHOD = re.compile(
    r"(?<![^\n])(?P<ind> {4}| {8})(?P<mods>(?:@Override\n {4,8})?(?:private |public |static |final ){0,4})(?P<gen><[^>\n]+> )?"
    r"(?P<type>[\w.][\w.<>\[\], ?]*?) (?P<name>\w+)\((?P<args>[^)\n]*)\) \{",
    re.M,
)
_ITEM = re.compile(r"(?<![^\n])    private (?:String|BigDecimal|long|int|boolean) (\w+);[^\r\n]*\n", re.M)
_FIELD = re.compile(r"(?<![^\n])    private final Field (\w+) = Field\.\w+\((s_\w+), [^;\r\n]*\);[^\r\n]*\n", re.M)
_STORAGE = re.compile(r"(?<![^\n])    private final Storage (s_\w+) = [^;\r\n]*;\n", re.M)
# calls that read their arguments and compute: dropping one drops nothing else
_PURE = frozenset(
    [
        "valueOf",
        "binary",
        "packed",
        "zoned",
        "fit",
        "text",
        "displayNumber",
        "repeat",
        "toString",
        "longValue",
        "intValue",
        "now",
        "getYear",
        "getDayOfYear",
        "getHour",
        "getMinute",
        "getSecond",
        "asktime",
        "transid",
        "termid",
        "taskNumber",
        "resp",
        "resp2",
        "transferResp2",
        "calen",
        "fixedBytes",
        "BigDecimal",
    ]
)
_ENDS = re.compile(r"^ {8}(?:if \(true\) )?throw ")


def _bare(java: str) -> str:
    """The code with its comments and literals blanked (same lines)."""

    def blank(m: re.Match[str]) -> str:
        t = m.group(0)
        return "\n" * t.count("\n") if t[0] == "/" else '""'

    return _SKIP.sub(blank, java)


def _close(java: str, start: int) -> int | None:
    from gitgalaxy.tools.cobol_to_java.det.program import _method_end

    return _method_end(java, start)


def _methods(java: str) -> dict[str, tuple[int, int, str, str]]:
    """Each class-level method named once: (start, end, its modifiers, its body)."""
    found: dict[str, tuple[int, int, str, str]] = {}
    twice: set[str] = set()
    for m in _METHOD.finditer(java):
        if len(m.group("ind")) != 4:
            continue
        end = _close(java, m.end())
        if end is None:
            continue
        name = m.group("name")
        if name in found:
            twice.add(name)
        found[name] = (m.start(), end + 1, m.group("mods"), java[m.end() : end])
    return {k: v for k, v in found.items() if k not in twice}


def _never_return(methods: dict[str, tuple[int, int, str, str]]) -> set[str]:
    out: set[str] = set()
    bodies = {n: _bare(v[3]) for n, v in methods.items()}
    while True:
        more = {
            n
            for n, b in bodies.items()
            if n not in out
            and not re.search(r"\breturn\b", b)
            and any(
                _ENDS.match(ln) or ((c := re.fullmatch(r" {8}(\w+)\(\);\s*", ln)) and c.group(1) in out)
                for ln in b.splitlines()
            )
        }
        if not more:
            return out
        out |= more


def cut_unreachable(java: str) -> str:
    methods = _methods(java)
    run = methods.get(_RUN)
    if run is None:
        return java
    lines = run[3].splitlines(keepends=True)
    code = [ln for ln in lines if ln.strip()]
    if not all(re.fullmatch(r" {8}\w+\(\);\n|    ", ln) for ln in code):
        return java
    ends = _never_return(methods)
    for i, ln in enumerate(lines):
        if ln.strip()[:-3] in ends and any(x.strip() for x in lines[i + 1 :]):
            body = "".join(lines[: i + 1]) + "    "
            start = java.index(run[3], run[0])
            return java[:start] + body + java[start + len(run[3]) :]
    return java


def _with_comment(java: str, start: int) -> int:
    """The start of the `//` and Javadoc lines directly above the declaration at `start`."""
    while True:
        prev = java.rfind("\n", 0, start - 1) + 1
        line = java[prev:start].strip()
        if line.startswith("//") or line.startswith("@"):
            start = prev
        elif line.endswith("*/"):
            start = java.rfind("\n", 0, java.rfind("/**", 0, start)) + 1
        else:
            return start


def drop_uncalled(java: str) -> str:
    uses = Counter(_WORD.findall(_bare(java)))
    cuts = []
    for name, (start, end, mods, _body) in _methods(java).items():
        if "private" in mods and uses[name] == 1:
            cuts.append((_with_comment(java, start), end))
    # a ports interface's method: its declaration and the adapter's body, and no call
    for m in re.finditer(r"(?<![^\n])        [\w.<>\[\]]+ (\w+)\([^)\n]*\);\n", java, re.M):
        if uses[m.group(1)] != 2:
            continue
        body = re.search(rf"^        @Override\n        public [\w.<>\[\]]+ {m.group(1)}\([^)]*\) \{{", java, re.M)
        close = _close(java, body.end()) if body else None
        if body and close is not None:
            cuts += [(m.start(), m.end()), (body.start(), close + 1)]
    for start, end in sorted(cuts, reverse=True):
        while java[end : end + 1] == "\n":
            end += 1
        java = java[:start] + java[end:]
    return java


def _pure(expr: str) -> bool:
    bare = _bare(expr)
    return (
        "=" not in bare.replace("==", "")
        and "++" not in bare
        and "--" not in bare
        and "->" not in bare
        and all(c in _PURE for c in re.findall(r"\b(\w+)\s*\(", bare))
    )


def drop_dead_items(java: str) -> str:
    lines = java.splitlines(keepends=True)
    bare = _bare(java).splitlines()
    where: dict[str, list[int]] = {}
    for i, ln in enumerate(bare):
        for w in set(_WORD.findall(ln)):
            where.setdefault(w, []).append(i)
    dead: set[int] = set()
    for m in _ITEM.finditer(java):
        name = m.group(1)
        at = java.count("\n", 0, m.start())
        sets = [i for i in where.get(name, []) if i != at]
        if all(
            (a := re.fullmatch(rf"\s+{name} = (.*);\s*", bare[i])) is not None
            and not re.search(rf"\b{name}\b", a.group(1))
            and _pure(a.group(1))
            for i in sets
        ):
            dead.update([at, *sets])
    views: dict[str, list[tuple[str, int]]] = {}
    for m in _FIELD.finditer(java):
        views.setdefault(m.group(2), []).append((m.group(1), java.count("\n", 0, m.start())))
    for store, fields in views.items():
        decls = {at for _n, at in fields}
        others = [i for i in where.get(store, []) if i not in decls]
        plain = [
            i
            for i in others
            if re.match(rf"    private final Storage {store} =|\s+System\.arraycopy\(IMAGE_", lines[i])
        ]
        whole = len(plain) == len(others)
        for name, at in fields:
            sets = [i for i in where.get(name, []) if i != at]
            if not sets:
                dead.add(at)
            elif whole and _only_stored(lines, fields, where):
                dead.update([at, *sets])
    for m in _STORAGE.finditer(java):
        name = m.group(1)
        others = [i for i in where.get(name, []) if i not in dead]
        fill = re.compile(rf"    private final Storage {name} =|\s+System\.arraycopy\(IMAGE_{name}\b")
        if name in views or len(others) > 2 or not all(fill.match(lines[i]) for i in others):
            continue
        dead.update(others)
        image = where.get(f"IMAGE_{name}", [])
        head = next((i for i in image if lines[i].startswith("    private static final")), None)
        while head is not None:  # (an image is a declaration of several lines)
            dead.add(head)
            if lines[head].rstrip().endswith(";"):
                break
            head += 1
    out: list[str] = []
    for i, ln in enumerate(lines):
        if i in dead:
            while out and re.match(r"^    //", out[-1]) and re.match(r"^    private ", ln):
                out.pop()  # the item's own comments
            continue
        out.append(ln)
    return "".join(out)


_COPY = r"(?:Cobol\.(?:text|num)|DetCics\.areaText)\((Field\.\w+\([^()]*\)), CS\)(?:\.longValue\(\))?"
_BACK = (
    r"(?:Cobol\.(?:putText|putBinary|store)|DetCics\.areaPut)\((Field\.\w+\([^()]*\)), {name}(?:, false)?(?:, CS)?\)"
)


def drop_round_trips(java: str) -> str:
    """Items whose every read is its `pack_` line and every store its `unpack_` line, over one and the same Field, or its
    initial value (the value its bytes start with)."""
    lines = java.splitlines(keepends=True)
    bare = _bare(java).splitlines()
    spans: dict[str, tuple[int, int]] = {}
    for name, (start, end, _mods, _body) in _methods(java).items():
        spans[name] = (java.count("\n", 0, start), java.count("\n", 0, end))
    init = spans.get(_INIT, (0, -1))

    def sync(i: int, kind: str) -> bool:
        return any(a <= i <= b for n, (a, b) in spans.items() if n.startswith(f"{kind}_"))

    where: dict[str, list[int]] = {}
    for i, ln in enumerate(bare):
        for w in set(_WORD.findall(ln)):
            where.setdefault(w, []).append(i)
    dead: set[int] = set()
    for m in _ITEM.finditer(java):
        name, at = m.group(1), java.count("\n", 0, m.start())
        mine, views = {at}, set()
        for i in where.get(name, []):
            if i == at:
                continue
            out = re.fullmatch(rf"\s+{name} = {_COPY};\s*", bare[i])
            back = re.fullmatch(rf"\s+{_BACK.format(name=name)};\s*", bare[i])
            found = out if out and sync(i, "unpack") else back if back and sync(i, "pack") else None
            if found:
                views.add(found.group(1))
            elif not (init[0] <= i <= init[1] and re.fullmatch(rf"\s+{name} = [^;]*;\s*", bare[i])):
                break
            mine.add(i)
        else:
            if len(views) == 1:
                dead |= mine
    return "".join(ln for i, ln in enumerate(lines) if i not in dead)


def drop_empty_syncs(java: str) -> str:
    """An `unpack_` with nothing left to read goes with its calls; a `pack_` that only names its Field is that Field."""
    for name, (start, end, _mods, body) in _methods(java).items():
        code = [ln.strip() for ln in body.splitlines() if ln.strip()]
        if name.startswith("unpack_") and not code:
            java = java[: _with_comment(java, start)] + java[end:].lstrip("\n")
            return drop_empty_syncs(re.sub(rf"^ +{name}\(\);\n", "", java, flags=re.M))
        if name.startswith("pack_") and len(code) == 1 and (ret := re.fullmatch(r"return (\w+);", code[0])):
            java = java[: _with_comment(java, start)] + java[end:].lstrip("\n")
            java = re.sub(rf"^ +{name}\(\);\n", "", java, flags=re.M)
            return drop_empty_syncs(re.sub(rf"\b{name}\(\)", ret.group(1), java))
    return java


def _only_stored(lines: list[str], fields: list[tuple[str, int]], where: dict[str, list[int]]) -> bool:
    """Every view of one storage is only ever stored into, with a value that only computes."""
    for name, at in fields:
        for i in where.get(name, []):
            if i == at:
                continue
            m = re.fullmatch(
                rf"\s+(?:Cobol\.store\({name}, (.*), false, CS\)|{name}\.putRaw\((.*)\)|Cobol\.move\((.*), {name}, CS\));\n?",
                lines[i],
            )
            if m is None or re.search(rf"\b{name}\b", args := next(g for g in m.groups() if g)) or not _pure(args):
                return False
    return True


def apply(java: str) -> str:
    while True:
        out = drop_dead_items(drop_empty_syncs(drop_round_trips(drop_uncalled(cut_unreachable(java)))))
        if out == java:
            return java
        java = out


def name_unreached(java: str, paragraph_methods: dict[str, str]) -> tuple[str, list[str]]:
    """The paragraphs whose method `apply` dropped, named in a comment at the end of `runAll` (#8488: a reader who looks
    for a COBOL paragraph learns why it is not here)."""
    gone = [p for p, m in paragraph_methods.items() if not re.search(rf" {re.escape(m)}\(\) \{{", java)]
    run = re.search(r"^    private void runAll\(\) \{", java, re.M)
    end = _close(java, run.end()) if gone and run else None
    if end is None:
        return java, gone
    at = java.rfind("\n", 0, end) + 1
    lines = textwrap.wrap(", ".join(gone), 100, break_on_hyphens=False, break_long_words=False)
    note = ["        // COBOL paragraphs that no path reaches, left out:", *[f"        //   {ln}" for ln in lines]]
    return java[:at] + "\n".join(note) + "\n" + java[at:], gone
