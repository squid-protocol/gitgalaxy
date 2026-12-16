"""#10906 (`ports`): the ports scaffold, the structured style's default since #10913 (GITGALAXY_DET_PROTO=-ports turns
it off). Each external command (EXEC CICS, EXEC SQL,
EXEC DLI / CBLTDLI, an MQI call, a native OPEN, CLOSE, READ, WRITE or REWRITE) leaves the rules code as one call on a
small interface (`CicsPorts`, `SqlPorts`, `FilePorts`, `DliPorts`, `MqPorts`); the adapter (an inner class, so it
reaches the program's fields) holds the exact Java the translator emitted for the command before. The proof is
unchanged: the adapter body IS the old statement list. Moving the rules over typed records onto the ports is the
cleanup pass's job (#10920); this stage only gives it the seam.

A synced typed group the body uses is still packed before the call and unpacked after it (CALL_MARK).

What tests a command's outcome and can leave the method (the condition jump, the abend exit, a WHENEVER, an AT END or
INVALID KEY phrase) stays at the call site: the adapter takes the statements before it. CICS flow control (HANDLE,
RETURN, XCTL, ABEND ...) is the rules' own control flow and stays inline; any other command whose lines cannot move
into a method of their own stays inline too, and is counted in `skipped`."""

from __future__ import annotations

import re

# EXEC CICS commands that are the program's control flow, not a call on the outside: they stay in the rules code
FLOW_VERBS = {"HANDLE", "IGNORE", "PUSH", "POP", "RETURN", "XCTL", "ABEND"}
# the options whose literal names a port method (sendMapX, writeqTsQ); the first one the command states
_TARGETS = ("PROGRAM", "FILE", "DATASET", "MAP", "QUEUE", "QNAME", "CONTAINER", "TRANSID")
_LEAVES = re.compile(r"\b(?:return|break|continue|yield)\b|\x00")  # \x00: a marker only the call site can resolve
_JUMPS = re.compile(r"\bthrow new Jump\(")  # a structured program's HANDLE jump (det/gen.Gen.jump)
_PACK = re.compile(r"\x00PACK:([^\x00]*)\x00")  # a synced group's bytes (gen.after_statement)
# a port call whose adapter body uses synced groups: gen.after_statement packs and unpacks them around the call
CALL_MARK = re.compile(r"\x00PORT:(\w+)\x00")
_DECL = re.compile(r"^\s*(?:final\s+)?([A-Za-z_][\w.]*(?:<[^>=]*>)?(?:\[\])*)\s+([A-Za-z_]\w*)\s*=[^=]")
_LAMBDA = re.compile(r"->\s*\{[^{}]*\}")  # a one-line lambda body: its `return` leaves only the lambda
_THIS = re.compile(r"\bthis\b")  # in the adapter, `this` would name the adapter
_QUOTED = re.compile(r"'(?:[^']|'')*'")
_LITERAL = re.compile(r"""^\(?\s*['"]([A-Za-z0-9-]+)['"]\s*\)?$""")


# family -> (interface, adapter, field, what the interface's Javadoc names)
FAMILIES = {
    "cics": ("CicsPorts", "CicsAdapter", "ports", "EXEC CICS commands"),
    "sql": ("SqlPorts", "SqlAdapter", "sqlPorts", "EXEC SQL statements"),
    "file": ("FilePorts", "FileAdapter", "filePorts", "file OPEN, CLOSE, READ, WRITE and REWRITE verbs"),
    "dli": ("DliPorts", "DliAdapter", "dliPorts", "DL/I calls and EXEC DLI commands"),
    "mq": ("MqPorts", "MqAdapter", "mqPorts", "MQI calls"),
}


def sql_name(text: str) -> tuple[str, str | None]:
    """(verb, the cursor or table it works on) of one EXEC SQL statement, for its port method's name."""
    sql = re.sub(r"(?is)^\s*EXEC\s+SQL\b|\bEND-EXEC\b.*$", "", text)
    words = _QUOTED.sub("''", sql).upper().split()
    verb = words[0] if words else "SQL"
    flat = " ".join(words)
    name = r"([A-Z0-9_$#@.-]+)"
    pattern = {
        "SELECT": rf"\bFROM {name}",
        "WITH": None,
        "INSERT": rf"\bINTO {name}",
        "UPDATE": rf"^UPDATE {name}",
        "DELETE": rf"^DELETE (?:FROM )?{name}",
        "OPEN": rf"^OPEN {name}",
        "CLOSE": rf"^CLOSE {name}",
        "PREPARE": rf"^PREPARE {name}",
        "EXECUTE": rf"^EXECUTE (?!IMMEDIATE\b){name}",
    }.get(verb)
    if verb == "FETCH":  # FROM cursor, else the word before INTO (or a FETCH that only positions: the last word)
        pattern = rf"\bFROM {name}" if " FROM " in flat else rf"{name} INTO\b" if " INTO " in flat else rf"{name}$"
    m = re.search(pattern, flat) if pattern else None
    return verb, m.group(1).split(".")[-1] if m else None


def _outcome_start(lines: list[str], ind: str) -> int:
    """Where one command's own statements end: the first statement at `ind` that can leave the method (a `return`, or
    `throw new Jump`: a structured program's HANDLE jump) or that asks for the injected abend exit, else len(lines). A nested
    line or a `}` line belongs to the statement above it."""
    start = 0
    for i, ln in enumerate(lines):
        if ln.startswith(ind) and not ln[len(ind) :].startswith((" ", "}")):
            start = i
        code = _LAMBDA.sub("->", _PACK.sub(r"\1", ln))
        if "abendExit(" in ln or _LEAVES.search(code) or _JUMPS.search(code):
            return start
    return len(lines)


class Ports:
    """The port methods collected while one program is translated."""

    def __init__(self) -> None:
        self.methods: list[tuple[str, str, list[str]]] = []  # (method name, return type, body lines at 12 spaces)
        self.families: dict[str, str] = {}  # method name -> its family (FAMILIES)
        self.packs: dict[str, tuple[str, list[str]]] = {}  # method name -> (its body's pack tokens, its body)
        self.skipped = 0
        self._names: dict[str, int] = {}

    def _name(self, verb: str, target: str | None) -> str:
        parts = [w for w in re.split(r"[^A-Za-z0-9]+", f"{verb} {target or ''}") if w]
        base = parts[0].lower() + "".join(w.capitalize() for w in parts[1:])
        n = self._names.get(base, 0)
        while True:  # a numbered repeat (ALPHA, again) must not take the name of a target spelled so (ALPHA2)
            n += 1
            name = base if n == 1 else f"{base}{n}"
            if name not in self.families:
                break
        self._names[base] = n
        return name

    def wrap(self, text: str, lines: list[str], ind: str) -> list[str]:
        """`lines` (one EXEC CICS command's Java at indent `ind`) as a call on the port, or unchanged."""
        from gitgalaxy.tools.cobol_to_java.det import cics

        if [w.upper() for w in text.split()[1:2]] != ["CICS"]:
            return lines
        words, opts = cics.parse_exec(text)
        if not words or words[0] in FLOW_VERBS:
            return lines
        cut = _outcome_start(lines, ind)
        self.skipped += bool(lines) and not cut  # its first statement already leaves: nothing to move
        literals = (_LITERAL.match(opts[k] or "") for k in _TARGETS if k in opts)
        target = next((m.group(1) for m in literals if m), None)
        return self._port("cics", cics.command_key(words, opts), target, lines[:cut], lines[cut:], ind)

    def dli(self, verb: str, target: str | None, lines: list[str], ind: str) -> list[str]:
        """`lines` (one EXEC DLI command or CBLTDLI call) as a call on the port."""
        return self._port("dli", verb, target, lines, [], ind)

    def mq(self, verb: str, lines: list[str], ind: str) -> list[str]:
        """`lines` (one MQI call) as a call on the port."""
        return self._port("mq", verb, None, lines, [], ind)

    def sql(self, text: str, lines: list[str], cut: int, ind: str) -> list[str]:
        """`lines` (one EXEC SQL statement's Java): the first `cut` are the statement, the rest (the planned abend,
        the WHENEVER tests) stay at the call site."""
        verb, target = sql_name(text)
        return self._port("sql", verb, target, lines[:cut], lines[cut:], ind)

    def file(self, verb: str, select: str, lines: list[str], ind: str, after: str = "") -> list[str]:
        """`lines` (one file verb on one file) as a call on the port; `after`: the status local the call site's
        phrases (AT END, INVALID KEY ...) read, which the port then returns."""
        return self._port("file", verb, select, lines, [], ind, after)

    def _port(
        self, family: str, verb: str, target: str | None, lines: list[str], tail: list[str], ind: str, after: str = ""
    ) -> list[str]:
        if not lines:
            return [*lines, *tail]
        # one EXEC / file verb is a simple statement, so a pack token is the group's bytes by name: the body names
        # them, and after_statement still packs them before the call and unpacks them after it
        packs = "".join(m.group(0) for ln in lines for m in _PACK.finditer(ln))
        plain = [_PACK.sub(r"\1", ln) for ln in lines]
        code = [_LAMBDA.sub("->", ln) for ln in plain]
        if any(_LEAVES.search(ln) or _THIS.search(ln) for ln in code):
            self.skipped += 1
            return [*lines, *tail]
        body = [("            " + ln[len(ind) :]) if ln.startswith(ind) else ln for ln in plain]
        # a local the body declares and the lines after it read (LINK's result) comes back as the port's return value
        read = "\n".join([*tail, after])
        decls = (m2.groups() for m2 in map(_DECL.match, body) if m2)
        used = [(t, v) for t, v in decls if re.search(rf"\b{v}\b", read)]
        if len(used) > 1:
            self.skipped += 1
            return [*lines, *tail]
        name = self._name(verb, target)
        self.families[name] = family
        field = FAMILIES[family][2]
        mark = ""
        if packs:
            self.packs[name] = (packs, body)
            mark = f"\x00PORT:{name}\x00"
        if used:
            rtype, var = used[0]
            self.methods.append((name, rtype, [*body, f"            return {var};"]))
            return [f"{ind}{rtype} {var} = {field}.{name}();{mark}", *tail]
        self.methods.append((name, "void", body))
        return [f"{ind}{field}.{name}();{mark}", *tail]

    def members(self) -> list[str]:
        """The Java class members: per family in use, the interface, the adapter and the field that binds them."""
        out: list[str] = []
        for family, (interface, adapter, field, what) in FAMILIES.items():
            methods = [m for m in self.methods if self.families[m[0]] == family]
            if not methods:
                continue
            out += [
                f"    /** The {what} of this program, one method each (proto `ports`). */",
                f"    interface {interface} {{",
                *[f"        {r} {n}();" for n, r, _ in methods],
                "    }",
                "",
                "    /** The ports' adapter: each body is the exact command the det port emits. */",
                f"    private final class {adapter} implements {interface} {{",
            ]
            for n, r, body in methods:
                out += ["        @Override", f"        public {r} {n}() {{", *body, "        }", ""]
            out[-1:] = ["    }", "", f"    private final {interface} {field} = new {adapter}();", ""]
        return out


def for_program(structured: bool = False) -> Ports | None:
    """The program's Ports where `ports` is on, else None (the switch is read once per translation)."""
    from gitgalaxy.tools.cobol_to_java.det.program import proto

    return Ports() if proto("ports", structured) else None
