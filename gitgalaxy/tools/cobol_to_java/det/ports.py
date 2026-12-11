"""#10906 (proto `ports`, GITGALAXY_DET_PROTO=ports): the ports scaffold. Each EXEC CICS file control command and LINK
leaves the rules code as one call on a small interface (`CicsPorts`); the adapter (`CicsAdapter`, an inner class, so it
reaches the program's fields) holds the exact Java the translator emitted for the command before. The proof is
unchanged: the adapter body IS the old statement list. Moving the rules over typed records onto the ports is the
cleanup pass's job (#10920); this stage only gives it the seam.

A command whose lines cannot move into a method of their own stays inline (a `return` / `break` / `continue` leaves the
enclosing method or loop), and is counted in `skipped`."""

from __future__ import annotations

import re
from typing import Any

# EXEC CICS verbs that become a port method: file control, and LINK (a LINK stays a real LINK behind the port: the
# equivalence cases compare LINK events)
FILE_VERBS = {"READ", "WRITE", "REWRITE", "DELETE", "STARTBR", "READNEXT", "READPREV", "RESETBR", "ENDBR", "UNLOCK"}
PORT_VERBS = FILE_VERBS | {"LINK"}
_LEAVES = re.compile(
    r"\b(?:return|break|continue|yield)\b|\x00"
)  # \x00: a typed-group pack token resolved at the call site (after_statement)
_DECL = re.compile(r"^\s*(?:final\s+)?([A-Za-z_][\w.]*(?:<[^>=]*>)?(?:\[\])*)\s+([A-Za-z_]\w*)\s*=[^=]")
_LITERAL = re.compile(r"""^\(?\s*['"]([A-Za-z0-9-]+)['"]\s*\)?$""")


class Ports:
    """The port methods collected while one program is translated."""

    def __init__(self) -> None:
        self.methods: list[tuple[str, str, list[str]]] = []  # (method name, return type, body lines at 12 spaces)
        self.skipped = 0
        self._names: dict[str, int] = {}

    def _name(self, verb: str, target: str | None) -> str:
        base = verb.lower() + "".join(w.capitalize() for w in re.split(r"[^A-Za-z0-9]+", target or "") if w)
        n = self._names[base] = self._names.get(base, 0) + 1
        return base if n == 1 else f"{base}{n}"

    def wrap(self, text: str, lines: list[str], ind: str) -> list[str]:
        """`lines` (one command's Java at indent `ind`) as a call on the port, or unchanged when it cannot move."""
        words = text.split()
        verb = words[2].upper() if len(words) > 2 and words[1].upper() == "CICS" else ""
        if verb not in PORT_VERBS or not lines:
            return lines
        # the command's own lines end where the injected abend exit begins (`task.abendExit()` ... `return GOTO | n`):
        # that tail leaves the enclosing method, so it stays at the call site after the port call
        cut = next((i for i, ln in enumerate(lines) if "abendExit(" in ln), len(lines))
        lines, tail = lines[:cut], lines[cut:]
        if not lines or any(_LEAVES.search(ln) for ln in lines):
            self.skipped += 1
            return [*lines, *tail]
        body = [("            " + ln[len(ind) :]) if ln.startswith(ind) else ln for ln in lines]
        # a local the body declares and the lines after it read (LINK's result) comes back as the port's return value
        after = "\n".join(tail)
        decls = (m2.groups() for m2 in map(_DECL.match, body) if m2)
        used = [(t, v) for t, v in decls if re.search(rf"\b{v}\b", after)]
        if len(used) > 1:
            self.skipped += 1
            return [*lines, *tail]
        opt = re.search(r"\b(?:PROGRAM|FILE|DATASET)\s*(\([^)]*\))", text, re.I)
        m = _LITERAL.match(opt.group(1)) if opt else None
        name = self._name(verb, m.group(1) if m else None)
        if used:
            rtype, var = used[0]
            self.methods.append((name, rtype, [*body, f"            return {var};"]))
            return [f"{ind}{rtype} {var} = ports.{name}();", *tail]
        self.methods.append((name, "void", body))
        return [f"{ind}ports.{name}();", *tail]

    def members(self) -> list[str]:
        """The Java class members: the interface, the adapter and the field that binds them ([] with no port)."""
        if not self.methods:
            return []
        out = [
            "    /** The CICS file control and LINK commands of this program, one method each (proto `ports`). */",
            "    interface CicsPorts {",
            *[f"        {r} {n}();" for n, r, _ in self.methods],
            "    }",
            "",
            "    /** The ports' adapter: each body is the exact command the det port emits. */",
            "    private final class CicsAdapter implements CicsPorts {",
        ]
        for n, r, body in self.methods:
            out += ["        @Override", f"        public {r} {n}() {{", *body, "        }", ""]
        out[-1:] = ["    }", "", "    private final CicsPorts ports = new CicsAdapter();", ""]
        return out


def for_gen(gen: Any) -> Ports | None:
    """The program's Ports under proto `ports`, else None (the switch is read once per translation)."""
    from gitgalaxy.tools.cobol_to_java.det.program import proto

    return Ports() if proto("ports") else None
