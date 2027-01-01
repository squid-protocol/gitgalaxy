"""Proto `initcalls` (#12841): INITIALIZE of a record is one call, `initializeWsRec();`, as a text pass over the finished
Java. The generator writes one line per elementary item at the statement's place; a record of forty items is forty lines
of byte writes in the middle of a paragraph.

The lines move into a private method as they are, in their order, and the call stands where they stood. So the rules of
INITIALIZE (FILLER and REDEFINES items untouched, REPLACING, tables, the typed items' packing) stay the generator's: this
pass knows none of them. Moving a run of statements into a method changes nothing when each is a plain statement and
names only members of the class; a run that does not meet both stays in place:
- each line is one statement at the comment's own indent, no control flow and no declaration;
- each bare name in it is a field of the class (never a local, a parameter or a lambda's).
Two INITIALIZEs with the same lines share a method. It is fewer lines in the paragraphs, not fewer runtime calls."""

from __future__ import annotations

import re

MIN_LINES = 3  # below this a call and its method say less than the lines do
_ANCHOR = "    /** The PROCEDURE DIVISION: its paragraphs in order"
_HEAD = re.compile(r"( {8,})// INITIALIZE (\S.*)")
_LEAVES = re.compile(r"(?:return|break|continue)\b")
_STATEMENT = re.compile(r"(?:[A-Za-z_]\w*(?:\.\w+)* = |[A-Za-z_][\w.]*\()")
_WORDS_NOT_NAMES = frozenset({"new", "true", "false", "null", "this", "byte", "int", "long"})
_LITERAL = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
_NAME = re.compile(r"(?<![\w.$])[a-z_]\w*(?!\w)(?!\s*\()")
_MEMBER = re.compile(
    r"(?<![^\n]) {4}(?:(?:private|public|protected|static|final) )+[\w.<>\[\], ?]+? (\w+)(?: = [^\n]*|;[^\n]*)"
)
_COBOL_WORD = re.compile(r"[A-Z0-9][A-Z0-9-]*")
_ENDS_TARGETS = frozenset({"REPLACING", "WITH", "FILLER", "ALL", "TO", "THEN", "DEFAULT"})


def _movable(line: str, members: set[str]) -> bool:
    if not line.endswith(";") or not _STATEMENT.match(line):
        return False
    bare = _LITERAL.sub('""', line)
    if "->" in bare or "{" in bare or bare.count(";") != 1:
        return False
    return all(n in members or n in _WORDS_NOT_NAMES for n in _NAME.findall(bare))


def _targets(cobol: str) -> list[str]:
    """The items the statement names, without subscripts, qualifiers and the phrases after them."""
    text = re.sub(r"\([^()]*\)", " ", cobol.upper())
    text = re.sub(r"\b(?:OF|IN) +[A-Z0-9-]+", " ", text)
    names: list[str] = []
    for w in text.replace(",", " ").replace(".", " ").split():
        if w in _ENDS_TARGETS or not _COBOL_WORD.fullmatch(w):
            break
        names.append(w)
    return names


def _method_name(targets: list[str]) -> str:
    def camel(n: str) -> str:
        return "".join(p[:1] + p[1:].lower() for p in n.split("-") if p)

    if len(targets) > 2:
        return f"initialize{camel(targets[0])}AndOthers"
    return "initialize" + "And".join(camel(t) for t in targets)


def apply(java: str) -> tuple[str, int]:
    """The port with its INITIALIZE runs as calls, and how many statements became one."""
    if java.count(_ANCHOR) != 1:
        return java, 0
    members = set(_MEMBER.findall(java))
    lines = java.split("\n")
    out: list[str] = []
    made: dict[tuple[str, ...], str] = {}
    docs: dict[str, str] = {}
    calls = 0
    i = 0
    while i < len(lines):
        out.append(lines[i])
        head = _HEAD.fullmatch(lines[i])
        i += 1
        if head is None:
            continue
        ind, cobol = head.group(1), head.group(2)
        run: list[str] = []
        j = i
        while j < len(lines) and lines[j].startswith(ind) and not lines[j][len(ind) :].startswith("//"):
            body = lines[j][len(ind) :]
            if _LEAVES.match(body):
                break
            run.append(body)
            j += 1
        targets = _targets(cobol)
        if len(run) < MIN_LINES or not targets or not all(_movable(x, members) for x in run):
            continue
        key = tuple(run)
        if key not in made:
            base = name = _method_name(targets)
            n = 2
            while name in docs or re.search(rf"\b{re.escape(name)}\b", java):
                name, n = f"{base}{n}", n + 1
            made[key] = name
            docs[name] = " and ".join(targets) if len(targets) < 3 else f"{targets[0]} and {len(targets) - 1} others"
        out.append(f"{ind}{made[key]}();")
        calls += 1
        i = j
    if not made:
        return java, 0
    methods = "".join(
        f"    /** INITIALIZE {docs[name]}. */\n    private void {name}() {{\n"
        + "".join(f"        {x}\n" for x in run)
        + "    }\n\n"
        for run, name in made.items()
    )
    return "\n".join(out).replace(_ANCHOR, methods + _ANCHOR), calls
