"""#10909, proto `idioms`: house idioms that recur across an estate's programs become one Java form.

CardDemo's `9910-DISPLAY-IO-STATUS` (`Z-DISPLAY-IO-STATUS` in two of its eight batch programs), the paragraph that shows
a file status as four digits through a TWO-BYTES-BINARY / TWO-BYTES-ALPHA REDEFINES. The translated paragraph moves a byte through a binary
halfword, a zoned field and a group; the Java form is one method, `fileStatusNnnn(byte[])`, in the service.

The match is the finished paragraph itself, line by line (each COBOL statement's comment and the Java under it, the
names captured once and reused), so any paragraph that differs by one statement, one literal or one item is left as
translated. The helper items (TWO-BYTES-*, IO-STATUS-04*) are removed only when nothing outside the paragraph names
them: a word left over after the removal puts the whole program back as it was.

Behaviour kept byte for byte (checked against the paragraph, `tests/cobol_mainframe/test_det_house_idioms_10909.py`
runs both through javac):
- IO-STATUS NOT NUMERIC is a class test over both bytes, each decoded in the record charset;
- a status that is not numeric, or whose first byte is '9', shows that first byte and the value of the second byte
  (0..255) as three digits: the second byte lands in the low half of a 9(4) BINARY item and is MOVEd to a 999 item;
- any other status shows `00` and the two bytes.
The status check: CardDemo's programs test a file status through a flag, `IF status = '00' MOVE 0 TO APPL-RESULT
ELSE MOVE 12`, then `IF APPL-AOK CONTINUE ELSE <error>` (a read adds `'10'` -> 16 and `APPL-EOF`). The Java tests the
status itself and the flag goes, all or nothing: one other use of APPL-RESULT, or a success branch that performs a
paragraph which writes it, leaves the whole program as translated.

The read loop: inside `PERFORM UNTIL flag = 'Y'` a leading `IF flag = 'N'` with no ELSE always holds when the flag is
only ever set to the literals 'Y' and 'N', so it is dropped.

The file-error tail: `MOVE status TO IO-STATUS`, `PERFORM 9910-DISPLAY-IO-STATUS`, `PERFORM 9999-ABEND-PROGRAM`
(the `Z-` names too) becomes one call, `abendWithFileStatus(status)`. The site's own DISPLAY stays. Left as translated
unless there are two or more such tails, the display paragraph is the one rewritten above, the abend paragraph
throws, and no source shares IO-STATUS's storage (the source is now read before IO-STATUS is packed).

The incident report: the `WRITE-ERROR-MESSAGE` of GenApp and of the health programs built on it LINKs one error-queue program three times (the message, then the
commarea in either arm of an IF), and each LINK expands to the same CICS lines. They become one method,
`linkErrorQueue(link, writeBack)`. The paragraph's own head and every literal and item name are free. Left as
translated unless one paragraph, and only one, has exactly that shape: a HANDLE, another line in a block or another
program named keeps the whole program.

The checked LINK: in a program without HANDLE, every LINK is followed by the same lines (the task abended or ended,
EIBRESP and EIBRESP2, a condition no handler takes). Two or more become `linkReturned(ports.x())`; a site's own
`try` / `finally` that writes its record back stays around the call. A block that differs by one line, or whose reply
or exit variable is read later, stays as translated.

The known routine: CardDemo's assembler date routine COBDATFT is hand ported once in the runtime, on the record's
bytes. A call whose two type items were just set to the literal '2' (YYYY-MM-DD to YYYYMMDD) becomes
`compactDate(input, output)` on the typed Strings, and the record's `pack_` / `unpack_` go. Matched by the record's
layout, not by a name. Another type or layout, or any other use of the record's bytes, keeps the site as translated.
Off unless GITGALAXY_DET_PROTO=idioms."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_N = r"(?P<{0}>[a-z]\w*)"  # a camelCase Java id, captured once and reused


def _pattern() -> re.Pattern[str]:
    ids = {k: _N.format(k) for k in ("m", "st", "s1", "s2", "tb", "ta", "tr", "s4", "s43")}
    ids["para"] = "(?P<para>9910|Z)"
    body = (
        "    /** {para}-DISPLAY-IO-STATUS. */\n"
        "    private void {m}() {{\n"
        "        // IF IO-STATUS NOT NUMERIC OR IO-STAT1 = '9'\n"
        '        if ((!(Cobol.isNumeric(pack_{st}(), CS)) || {s1}.equals("9"))) {{\n'
        "            // MOVE IO-STAT1 TO IO-STATUS-04(1:1)\n"
        "            Cobol.move({s1}, {s4}.ref(1, Integer.valueOf(1)), CS);\n"
        "            // MOVE 0 TO TWO-BYTES-BINARY\n"
        "            pack_{ta}();\n"
        "            Cobol.move(D0, {tb}, CS);\n"
        "            unpack_{ta}();\n"
        "            // MOVE IO-STAT2 TO TWO-BYTES-RIGHT\n"
        "            {tr} = {s2};\n"
        "            // MOVE TWO-BYTES-BINARY TO IO-STATUS-0403\n"
        "            pack_{ta}();\n"
        "            Cobol.move({tb}, {s43}, CS);\n"
        "            // DISPLAY 'FILE STATUS IS: NNNN' IO-STATUS-04\n"
        '            Sysout.display("FILE STATUS IS: NNNN", Cobol.displayText({s4}, CS));\n'
        "        }} else {{\n"
        "            // MOVE '0000' TO IO-STATUS-04\n"
        '            Cobol.move("0000", {s4}, CS);\n'
        "            // MOVE IO-STATUS TO IO-STATUS-04(3:2)\n"
        "            pack_{st}();\n"
        "            Cobol.move({st}, {s4}.ref(3, Integer.valueOf(2)), CS);\n"
        "            // DISPLAY 'FILE STATUS IS: NNNN' IO-STATUS-04\n"
        '            Sysout.display("FILE STATUS IS: NNNN", Cobol.displayText({s4}, CS));\n'
        "        }}\n"
        "        // EXIT\n"
        "    }}\n"
    )
    # the template's own braces are doubled; escape everything else, then put the groups back
    parts = re.split(r"(\{\w+\})", body.replace("{{", "\0").replace("}}", "\1"))
    seen: set[str] = set()
    out = []
    for part in parts:
        m = re.fullmatch(r"\{(\w+)\}", part)
        if m is None:
            out.append(re.escape(part).replace("\0", r"\{").replace("\1", r"\}"))
        elif m.group(1) in seen:
            out.append(f"(?P={m.group(1)})")
        else:
            seen.add(m.group(1))
            out.append(ids[m.group(1)])
    return re.compile("".join(out))


_METHOD = _pattern()

HELPER = """    /** The file status as `FILE STATUS IS: NNNN` shows it (CardDemo's DISPLAY-IO-STATUS): a status that is not two
     *  digits, or starts with '9', is its first byte and the value of its second byte as three digits (the COBOL
     *  moves that byte through a halfword); any other status is `00` and its two bytes. */
    private static String fileStatusNnnn(byte[] status) {
        String text = new String(status, CS);
        boolean digits = text.chars().allMatch(c -> c >= '0' && c <= '9');
        if (!digits || text.charAt(0) == '9') {
            int second = status[1] & 0xFF;
            return text.substring(0, 1) + (second / 100) + (second / 10 % 10) + (second % 10);
        }
        return "00" + text;
    }
"""


def _word(name: str, text: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", text) is not None


def _upper_snake(camel: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Za-z])(?=[0-9])", "_", camel).upper()


def file_status_display(java: str) -> tuple[str, int]:
    """(java, 1) with the DISPLAY-IO-STATUS paragraph rewritten as one formatting method, else (java, 0)."""
    m = _METHOD.search(java)
    if m is None or len(_METHOD.findall(java)) != 1:
        return java, 0
    st, s1, s2 = m.group("st"), m.group("s1"), m.group("s2")
    if s1 == s2 or not _word(f"pack_{st}", java):
        return java, 0
    method = m.group("m")
    call = (
        f"    /** {m.group('para')}-DISPLAY-IO-STATUS. */\n"
        f"    private void {method}() {{\n"
        f"        // DISPLAY 'FILE STATUS IS: NNNN' for IO-STATUS (idiom: file status as four digits)\n"
        f'        Sysout.display("FILE STATUS IS: NNNN", fileStatusNnnn(pack_{st}().raw()));\n'
        f"    }}\n\n{HELPER}"
    )
    out = java[: m.start()] + call + java[m.end() :]
    # the items only the paragraph used: TWO-BYTES-BINARY / -ALPHA / -LEFT / -RIGHT and IO-STATUS-04 / -0403
    names = {m.group("tb"), m.group("ta"), m.group("tr"), m.group("s4"), m.group("s43")}
    stor = {_upper_snake(m.group("tb")), _upper_snake(m.group("s4"))}  # their storage, s_<NAME>
    left = re.search(r"    private String (\w+);  // TWO-BYTES-LEFT PIC X\n", out)
    if left is None:
        return java, 0
    names.add(left.group(1))
    for s in sorted(stor):
        names |= {f"s_{s}", f"IMAGE_s_{s}"}
    for s_ in stor:  # (an item of the same storage that nothing reads, still declared at this point)
        names |= set(re.findall(rf"    private final Field (\w+) = Field\.\w+\(s_{re.escape(s_)},", out))
    removals = [
        rf"    private static final byte\[\] IMAGE_s_(?:{'|'.join(map(re.escape, stor))}) = Base64\.getDecoder\(\)\.decode\(String\.join\(\"\",\n            \"[A-Za-z0-9+/=]*\"\)\);\n",
        rf"    private final Storage s_(?:{'|'.join(map(re.escape, stor))}) = new Storage\(IMAGE_s_\w+\.length\);\n",
        rf"    private final Field \w+ = Field\.\w+\(s_(?:{'|'.join(map(re.escape, stor))}),[^\n]*;\n",
        rf"    private String (?:{'|'.join(map(re.escape, [left.group(1), m.group('tr')]))});  // [^\n]*\n",
        rf"        System\.arraycopy\(IMAGE_s_(?:{'|'.join(map(re.escape, stor))}), 0, s_\w+\.bytes, 0, IMAGE_s_\w+\.length\);\n",
        rf"        (?:{'|'.join(map(re.escape, [left.group(1), m.group('tr')]))}) = \"\\000\";\n",
        rf"    /\*\* [^\n]*\*/\n    private (?:Field|void) (?:pack|unpack)_{re.escape(m.group('ta'))}\(\) \{{\n(?:        [^\n]*\n)*    \}}\n\n?",
    ]
    for pat in removals:
        out = re.sub(pat, "", out)
    if any(_word(n, out) for n in names) or any(_word(f"{p}_{m.group('ta')}", out) for p in ("pack", "unpack")):
        return java, 0  # something else names a helper item: leave the program as translated
    return out, 1


# --- the status check and the read loop --------------------------------------------------------------------------


@dataclass
class _Block:
    """A braced statement: each part is its header line (`if (c) {`, `} else {`) and its body; `end` closes it."""

    parts: list[tuple[str, list]] = field(default_factory=list)
    end: str = ""


def _parse(lines: list[str], i: int = 0) -> tuple[list, int]:
    """The statements from line i up to the `}` that closes their block; a line is a str, a braced one a _Block."""
    out: list = []
    while i < len(lines):
        text = lines[i].strip()
        if text.startswith("}") and text != "}}":
            break
        if not text.endswith("{") or text.startswith(("//", "/*", "*")):
            out.append(lines[i])
            i += 1
            continue
        block = _Block()
        while i < len(lines):
            head = lines[i]
            body, i = _parse(lines, i + 1)
            block.parts.append((head, body))
            if i >= len(lines) or not lines[i].strip().endswith("{"):
                break
        block.end = lines[i] if i < len(lines) else ""
        i += 1
        out.append(block)
    return out, i


def _render(nodes: list) -> list[str]:
    out: list[str] = []
    for n in nodes:
        if isinstance(n, str):
            out.append(n)
            continue
        for head, body in n.parts:
            out.append(head)
            out += _render(body)
        out.append(n.end)
    return out


def _is_code(node) -> bool:
    return not isinstance(node, str) or (bool(node.strip()) and not node.strip().startswith("//"))


def _code(nodes: list) -> list:
    return [n for n in nodes if _is_code(n)]


def _heads(node) -> list[str]:
    return [h.strip() for h, _ in node.parts] if isinstance(node, _Block) else []


def _if_else(node) -> tuple[str, list, list] | None:
    """(condition, then, else) of an `if` with exactly one `else`."""
    heads = _heads(node)
    if len(heads) != 2 or heads[1] != "} else {" or not (heads[0].startswith("if (") and heads[0].endswith(") {")):
        return None
    return heads[0][4:-3], node.parts[0][1], node.parts[1][1]


def _set_flag(body: list) -> tuple[int, list] | None:
    """(value, the statements after it) of a body that starts by setting applResult: MOVE, ADD or SUBTRACT."""
    at = [k for k, n in enumerate(body) if _is_code(n)]
    if not at or not isinstance(body[at[0]], str):
        return None
    first = body[at[0]].strip()
    m = re.fullmatch(r"applResult = (\d+)L;", first)
    if m:
        return int(m[1]), body[at[0] + 1 :]
    if len(at) < 2 or not isinstance(body[at[1]], str):
        return None
    second = body[at[1]].strip()
    add = re.fullmatch(r"BigDecimal (\w+) = D(\d+)\.add\(BigDecimal\.ZERO\);", first)
    if add and second == f"applResult = Cobol.binary({add[1]}, 9, true, false, CS);":
        return int(add[2]), body[at[1] + 1 :]
    sub = re.fullmatch(r"BigDecimal (\w+) = BigDecimal\.valueOf\(applResult\);", first)
    zero = "applResult = Cobol.binary(BigDecimal.valueOf(applResult).subtract({0}), 9, true, false, CS);"
    if sub and second == zero.format(sub[1]):
        return 0, body[at[1] + 1 :]
    return None


def _only_flag(body: list, value: int) -> bool:
    got = _set_flag(body)
    return got is not None and got[0] == value and not _code(got[1])


def _status_if(node) -> tuple[str, list, str | None] | None:
    """(condition of success, what success does, condition of end of file or None) of the IF that sets the flag."""
    heads = _heads(node)
    if not heads or not (heads[0].startswith("if (") and heads[0].endswith(") {")):
        return None
    ok = _set_flag(node.parts[0][1])
    if ok is None or ok[0] != 0:
        return None
    cond = heads[0][4:-3]
    if len(heads) == 3 and heads[2] == "} else if (true) {" and heads[1].startswith("} else if ("):  # EVALUATE
        if not (_only_flag(node.parts[1][1], 16) and _only_flag(node.parts[2][1], 12)):
            return None
        return cond, ok[1], heads[1][len("} else if (") : -3]
    two = _if_else(node)
    if two is None:
        return None
    other = two[2]
    if _only_flag(other, 12):
        return cond, ok[1], None
    inner = _if_else(_code(other)[0]) if len(_code(other)) == 1 else None
    if inner is None or not (_only_flag(inner[1], 16) and _only_flag(inner[2], 12)):
        return None
    return cond, ok[1], inner[0]


def _shift(nodes: list, by: int) -> list[str]:
    """The nodes' lines moved `by` columns left (negative: right)."""
    return [(x[by:] if by > 0 else " " * -by + x) if x.strip() else x for x in _render(nodes)]


_EQUALS = re.compile(r'\A\(?Cobol\.compare\((?P<x>.+), "(?P<lit>\w\w)", CS\) == 0\)?')


def _equals(cond: str) -> tuple[str, str] | None:
    m = _EQUALS.fullmatch(cond)
    if m is None or (cond.startswith("(") != cond.endswith("== 0)")) or "||" in cond or "&&" in cond:
        return None
    return m.group("x"), m.group("lit")


def _not(cond: str) -> str:
    eq = _equals(cond)
    return f'Cobol.compare({eq[0]}, "{eq[1]}", CS) != 0' if eq else f"!({cond})"


def _merge(flag_if, aok, writers: set[str]) -> list[str] | None:
    """The flag IF and `IF APPL-AOK` as one IF on the status itself, or None when they are not the idiom."""
    status, tested = _status_if(flag_if), _if_else(aok)
    if status is None or tested is None or tested[0] != "isApplAok()":
        return None
    cond, ok, eof_cond = status
    success = (ok if _code(ok) else []) + (tested[1] if _code(tested[1]) else [])
    if set(re.findall(r"\b(\w+)\(", "\n".join(_render(success)))) & writers:
        return None  # a paragraph performed on success would change the flag before APPL-AOK reads it
    pad = " " * (len(aok.end) - len(aok.end.lstrip()))
    failed = tested[2]
    if eof_cond is None:
        head = [f"{pad}if ({cond}) {{", *_render(success), f"{pad}}} else {{"] if success else []
        return (head or [f"{pad}if ({_not(cond)}) {{"]) + _render(failed) + [f"{pad}}}"]
    first, second = _equals(cond), _equals(eof_cond)
    if not (first and second and first[0] == second[0] and first[1] != second[1]):
        return None  # two tests of one status against two literals: they cannot both hold
    inner = _if_else(_code(failed)[0]) if len(_code(failed)) == 1 else None
    if inner is None or inner[0] != "isApplEof()":
        return None
    _, at_end, error = inner
    body = [*_shift(at_end, 4)]
    if success:
        out = [f"{pad}if ({cond}) {{", *_render(success), f"{pad}}} else if ({eof_cond}) {{", *body]
        return [*out, f"{pad}}} else {{", *_shift(error, 4), f"{pad}}}"]
    out = [f"{pad}if ({eof_cond}) {{", *body, f"{pad}}} else if ({_not(cond)}) {{"]
    return [*out, *_shift(error, 4), f"{pad}}}"]


def _rewrite_checks(nodes: list, writers: set[str], counted: list[int]) -> list:
    for n in nodes:
        if isinstance(n, _Block):
            n.parts = [(h, _rewrite_checks(b, writers, counted)) for h, b in n.parts]
    out: list = []
    for n in nodes:
        if _heads(n)[:1] == ["if (isApplAok()) {"]:
            at = next((k for k in range(len(out) - 1, -1, -1) if _is_code(out[k])), None)
            merged = _merge(out[at], n, writers) if at is not None else None
            if merged is not None:
                del out[at:]  # the flag IF and the comments between it and APPL-AOK
                out += merged
                counted[0] += 1
                continue
        out.append(n)
    return out


_METHOD_HEAD = re.compile(r"^    (?:private|public|protected)[^=(\w](?:[^=(]*[^=(\w])?(\w+)\(")


def _flag_writers(nodes: list) -> set[str]:
    """The methods that set applResult, directly or through a method they call."""
    bodies: dict[str, str] = {}

    def walk(items: list) -> None:
        for n in items:
            if not isinstance(n, _Block):
                continue
            m = _METHOD_HEAD.match(n.parts[0][0])
            if m:
                bodies[m[1]] = "\n".join(_render(n.parts[0][1]))
            else:
                walk(n.parts[0][1])

    walk(nodes)
    writers = {name for name, body in bodies.items() if "applResult =" in body}
    while True:
        more = {name for name, body in bodies.items() if set(re.findall(r"\b(\w+)\(", body)) & writers} - writers
        if not more:
            return writers
        writers |= more


# what is left of the flag once every read of it is gone: MOVE 8 / ADD 8 before the I/O, the item and its 88s
_DEAD = (
    r"(?m)^ +// (?:MOVE|ADD) 8 [^\n]*APPL-RESULT\n",
    r"(?m)^ +applResult = 8L;\n",
    r"(?m)^ +BigDecimal (\w+) = D8\.add\(BigDecimal\.ZERO\);\n +applResult = Cobol\.binary\(\1, 9, true, false, CS\);\n",
)
_DECLARED = (
    r"(?m)^    private long applResult;[^\n]*\n",
    r"(?m)^    /\*\* 88 APPL-\w+ of APPL-RESULT\. \*/\n    private boolean isAppl\w+\(\) \{ return [^\n]*\}\n\n?",
)


def status_checks(java: str) -> tuple[str, int]:
    """(java, n) with n flag-encoded status checks as direct tests and APPL-RESULT gone, else (java, 0)."""
    if "applResult" not in java:
        return java, 0
    nodes, _ = _parse(java.split("\n"))
    if "\n".join(_render(nodes)) != java:
        return java, 0
    counted = [0]
    out = "\n".join(_render(_rewrite_checks(nodes, _flag_writers(nodes), counted)))
    for pattern in _DEAD:
        out = re.sub(pattern, "", out)
    # initialState's own `applResult = 0L;` is the one set outside a paragraph
    out = re.sub(r"(?m)^        applResult = 0L;\n", "", out, count=1)
    for pattern in _DECLARED:
        out = re.sub(pattern, "", out)
    if not counted[0] or any(_word(n, out) for n in ("applResult", "isApplAok", "isApplEof")):
        return java, 0
    return out, counted[0]


_LOOP = re.compile(r'while \(!\((?P<flag>[a-z]\w*)\.equals\("Y"\)\)\) \{')


def _rewrite_loops(nodes: list, java: str, counted: list[int]) -> list:
    out: list = []
    for n in nodes:
        if isinstance(n, _Block):
            n.parts = [(h, _rewrite_loops(b, java, counted)) for h, b in n.parts]
            m = _LOOP.fullmatch(n.parts[0][0].strip())
            body = n.parts[0][1]
            guard = next((k for k, x in enumerate(body) if _is_code(x)), None)
            if m and guard is not None and _heads(body[guard]) == [f'if ({m.group("flag")}.equals("N")) {{']:
                sets = re.findall(rf"(?<!\w){m.group('flag')}\s*=(?!=)\s*([^\n]*)", java)
                if sets and '"N";' in sets and set(sets) <= {'"Y";', '"N";'}:
                    body[guard : guard + 1] = _shift(body[guard].parts[0][1], 4)
                    counted[0] += 1
        out.append(n)
    return out


def read_loops(java: str) -> tuple[str, int]:
    """(java, n) with n read loops' always-true `IF flag = 'N'` guard dropped."""
    nodes, _ = _parse(java.split("\n"))
    if "\n".join(_render(nodes)) != java:
        return java, 0
    counted = [0]
    out = "\n".join(_render(_rewrite_loops(nodes, java, counted)))
    return (out, counted[0]) if counted[0] else (java, 0)


# --- the file-error tail -----------------------------------------------------------------------------------------

_ABEND_HELPER = "abendWithFileStatus"
_PARAMETER = "shownStatus"  # refused when taken: idiomatic.py sizes a sender by its name
_SHOWS = re.compile(
    r"    private void (?P<show>\w+)\(\) \{\n[^\n]*\n"
    r'        Sysout\.display\("FILE STATUS IS: NNNN", fileStatusNnnn\(pack_(?P<io>\w+)\(\)\.raw\(\)\)\);\n'
)


def _storage(name: str, java: str) -> str | None:
    """The storage a Field is declared on, or None when it is not declared as a view of one."""
    m = re.search(rf"(?m)^    private final Field {name} = Field\.\w+\((s_\w+),", java)
    return m.group(1) if m else None


def _throws_abend(method: str, java: str) -> bool:
    m = re.search(rf"(?m)^    private void {method}\(\) \{{\n(?P<body>(?:        [^\n]*\n)*)    \}}\n", java)
    return m is not None and "        if (true) throw CobolAbend." in m.group("body")


def _tail(lines: list[str], i: int, io: str, show: str) -> tuple[int, str, str, list[str]] | None:
    """(end, abend method, source, the comments) of the tail that starts at line i, else None."""
    body = lines[i].lstrip(" ")
    pad, k = lines[i][: len(lines[i]) - len(body)], i + 1
    if not pad or re.fullmatch(r"// MOVE \S+ TO [A-Z0-9-]+", body) is None:
        return None

    def take(pattern: str) -> re.Match[str] | None:
        nonlocal k
        m = re.fullmatch(pad + pattern, lines[k]) if k < len(lines) else None
        k += m is not None
        return m

    if not take(rf"pack_{io}\(\);"):
        return None
    packed = take(r"pack_(\w+)\(\);")
    put = take(rf'Cobol\.move\((?:([a-z]\w*)|("[^"\\]*")), {io}, CS\);')
    if put is None or (packed is not None and packed.group(1) != put.group(1)):
        return None
    take(rf"unpack_{io}\(\);")
    first = take(r"// PERFORM (?:9910|Z)-DISPLAY-IO-STATUS")
    if first is None or not take(rf"{show}\(\);"):
        return None
    second = take(r"// PERFORM (?:9999|Z)-ABEND-PROGRAM")
    abend = take(r"(\w+)\(\);")
    if second is None or abend is None:
        return None
    name = put.group(1)
    source = put.group(2) if name is None else f"pack_{name}()" if packed else name
    return k, abend.group(1), source, [lines[i], first.group(0), second.group(0)]


def file_error_tails(java: str) -> tuple[str, int]:
    """(java, n) with n `status to IO-STATUS, show it, abend` tails as one call each, else (java, 0)."""
    shown = _SHOWS.search(java)
    if shown is None or _word(_ABEND_HELPER, java) or _word(_PARAMETER, java) or HELPER not in java:
        return java, 0
    io, show = shown.group("io"), shown.group("show")
    lines = java.split("\n")
    out: list[str] = []
    abends: set[str] = set()
    sources: set[str] = set()
    count = i = 0
    while i < len(lines):
        tail = _tail(lines, i, io, show)
        if tail is None:
            out.append(lines[i])
            i += 1
            continue
        i, abend, source, comments = tail
        pad = comments[0][: len(comments[0]) - len(comments[0].lstrip())]
        out += [*comments, f"{pad}{_ABEND_HELPER}({source});"]
        abends.add(abend)
        sources.add(source)
        count += 1
    if count < 2 or len(abends) != 1:
        return java, 0
    abend = abends.pop()
    mine = _storage(io, java)
    literals = {s for s in sources if s.startswith('"')}
    fields = {s.removeprefix("pack_").removesuffix("()") for s in sources - literals}
    if mine is None or not _throws_abend(abend, java) or any(_storage(f, java) in (None, mine) for f in fields):
        return java, 0
    if any(f"pack_{f}()" in sources and f"    private Field pack_{f}() {{" not in java for f in fields):
        return java, 0
    unpack = f"        unpack_{io}();\n" if f"    private void unpack_{io}() {{" in java else ""
    helpers = "".join(
        f"    /** A file error: the status goes to IO-STATUS, is shown, and the program abends. */\n"
        f"    private void {_ABEND_HELPER}({kind} {_PARAMETER}) {{\n"
        f"        pack_{io}();\n"
        f"        Cobol.move({_PARAMETER}, {io}, CS);\n"
        f"{unpack}"
        f"        {show}();\n"
        f"        {abend}();\n"
        f"    }}\n\n"
        for kind, used in (("Field", fields), ("String", literals))
        if used
    )
    return "\n".join(out).replace(HELPER, f"{HELPER}\n{helpers.rstrip()}\n", 1), count


# --- the incident report -----------------------------------------------------------------------------------------

_QUEUE_HELPER = "linkErrorQueue"
# one LINK in a program without HANDLE, as translated (indented as the `try` is)
_LINK = (
    "try {",
    "    String @R = ports.@P();",
    "    String @E = task.abendExit();",
    '    if (@E != null) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");',
    "    if (task.ended()) throw abended();",
    "    Cobol.store(eibresp, BigDecimal.valueOf(DetCics.resp(@R)), false, CS);",
    "    Cobol.store(eibresp2, BigDecimal.valueOf(task.transferResp2()), false, CS);",
    "    if (DetCics.resp(@R) != 0) {",
    "        int to = condition(DetCics.condition(DetCics.resp(@R)));",
    '        if (to >= 0) throw new IllegalStateException("a HANDLE exit in a program without HANDLE");',
    "    }",
    "} finally {",
    "    @U();",
    "}",
)
_LINK_EIB = (
    *_LINK[:5],
    "    eibresp = DetCics.resp(@R);",
    "    eibresp2 = task.transferResp2();",
    *_LINK[7:],
)
# (the program is a literal, or a data name as the health programs write it)
_LINKS_TO = re.compile(r"\A// EXEC CICS LINK PROGRAM\(('?[\w-]+'?)\) COMMAREA\(([A-Z0-9-]+)\) [^\n]*END-EXEC")


@dataclass
class _Link:
    """One translated LINK: the lines of its `try` statement, and what it names."""

    start: int
    program: str
    record: str
    port: str
    write_back: str
    plain_eib: bool = False

    @property
    def end(self) -> int:
        return self.start + len(_LINK)


def _link(lines: list[str], i: int) -> _Link | None:
    """The LINK whose `try {` is line i, with its comment and pack_ line above it, else None."""
    if i < 2 or i + len(_LINK) > len(lines) or lines[i].strip() != "try {":
        return None
    pad = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    said = _LINKS_TO.fullmatch(lines[i - 2].strip())
    packed = re.fullmatch(r"\Apack_(\w+)\(\);", lines[i - 1].strip())
    sent = re.fullmatch(r"String (\w+) = ports\.(\w+)\(\);", lines[i + 1].strip())
    checked = re.fullmatch(r"String (\w+) = task\.abendExit\(\);", lines[i + 2].strip())
    if not (said and packed and sent and checked):
        return None
    names = {"@R": sent[1], "@P": sent[2], "@E": checked[1], "@U": f"unpack_{packed[1]}"}
    for template, plain_eib in ((_LINK, False), (_LINK_EIB, True)):
        ok = True
        for offset, want in enumerate(template):
            for mark, name in names.items():
                want = want.replace(mark, name)
            if lines[i + offset] != pad + want:
                ok = False
                break
        if ok:
            return _Link(i, said[1], said[2], sent[2], f"unpack_{packed[1]}", plain_eib)
    return None


def _queue_helper(plain_eib: bool = False) -> str:
    # the sites pass lambdas, not method references: idiomatic.py's leaf test reads `name(` as the call (#10909)
    names = {"@R": "reply", "@E": "exit", "ports.@P()": "link.get()", "@U()": "writeBack.run()"}
    template = _LINK_EIB if plain_eib else _LINK
    body = "\n".join(f"        {line}" for line in template)
    for mark, name in names.items():
        body = body.replace(mark, name)
    return (
        "    /** LINKs the error-queue program and writes the record it was passed back to its items. */\n"
        f"    private void {_QUEUE_HELPER}(java.util.function.Supplier<String> link, Runnable writeBack) {{\n"
        f"{body}\n"
        "    }"
    )


def _is_report(lines: list[str], links: list[_Link]) -> bool:
    """One program, linked with record A, then with record B in each arm of an if/else."""
    if len(links) != 3 or len({x.program for x in links}) != 1:
        return False
    first, then, other = links
    if first.record == then.record or then.record != other.record:
        return False
    arm = lines[then.start][: -len("try {") - 4] + "} else {"
    return arm in lines[then.end : other.start]


def incident_reports(java: str) -> tuple[str, int]:
    """(java, 3) with the incident report's three LINKs as calls of one method, else (java, 0)."""
    if _word(_QUEUE_HELPER, java):
        return java, 0
    lines = java.split("\n")
    reports: list[tuple[int, list[_Link]]] = []  # (the paragraph's closing line, its LINKs)
    links: list[_Link] = []
    for i, line in enumerate(lines):
        if line == "    }":
            if _is_report(lines, links):
                reports.append((i, links))
            links = []
        elif (found := _link(lines, i)) is not None:
            links.append(found)
    if len(reports) != 1:
        return java, 0
    close, links = reports[0]
    out = [*lines[: close + 1], "", *_queue_helper(links[0].plain_eib).split("\n"), *lines[close + 1 :]]
    for x in reversed(links):
        pad = lines[x.start][: -len("try {")]
        out[x.start : x.end] = [f"{pad}{_QUEUE_HELPER}(() -> ports.{x.port}(), () -> {x.write_back}());"]
    return "\n".join(out), len(links)


# --- the checked LINK --------------------------------------------------------------------------------------------

_CHECKED_HELPER = "linkReturned"
# what follows a LINK's port call: the statements of `_LINK`'s `try`
_CHECKED = tuple(line[4:] for line in _LINK[1:-3])
_CHECKED_EIB = tuple(line[4:] for line in _LINK_EIB[1:-3])
_PORT_CALL = re.compile(r"\A( +)String (\w+) = (ports\.\w+\(\)|link\.get\(\));")


def _checked(lines: list[str], i: int) -> tuple[str, str, bool] | None:
    """(indent, port call, plain_eib) when line i starts a LINK's call and checks, and nothing later reads what they declare."""
    sent = _PORT_CALL.fullmatch(lines[i])
    if sent is None or i + len(_CHECKED) > len(lines):
        return None
    pad, reply, call = sent.groups()
    declared = re.fullmatch(rf"{pad}String (\w+) = task\.abendExit\(\);", lines[i + 1])
    if declared is None:
        return None
    matched_eib: bool | None = None
    for template, plain_eib in ((_CHECKED, False), (_CHECKED_EIB, True)):
        if all(
            lines[i + offset] == pad + want.replace("ports.@P()", call).replace("@R", reply).replace("@E", declared[1])
            for offset, want in enumerate(template)
        ):
            matched_eib = plain_eib
            break
    if matched_eib is None:
        return None
    # the report's helper is a LINK by construction; anywhere else the statement's own comment says so
    said = next((x.strip() for x in reversed(lines[:i]) if x.strip().startswith(("// ", "/**"))), "")
    if call != "link.get()" and not said.startswith("// EXEC CICS LINK "):
        return None
    for line in lines[i + len(_CHECKED) :]:
        if line == "    }":  # the method's end
            break
        if _word(reply, line) or _word(declared[1], line):
            return None
    return pad, call, matched_eib


def _checked_helper(plain_eib: bool = False) -> list[str]:
    template = _CHECKED_EIB if plain_eib else _CHECKED
    body = [f"        {line}".replace("String @R = ports.@P();", "") for line in template]
    body = [line.replace("@R", "reply").replace("@E", "exit") for line in body if line.strip()]
    return [
        "    /** What follows every LINK: a task that abended or ended goes no further, then EIBRESP and EIBRESP2. */",
        f"    private void {_CHECKED_HELPER}(String reply) {{",
        *body,
        "    }",
    ]


def checked_links(java: str) -> tuple[str, int]:
    """(java, n) with what follows n >= 2 LINKs as one method's call, else (java, 0)."""
    if _word(_CHECKED_HELPER, java):
        return java, 0
    lines = java.split("\n")
    found = {i: hit for i in range(len(lines)) if (hit := _checked(lines, i)) is not None}
    if len(found) < 2:  # one site: a helper says nothing the site did not
        return java, 0
    plain_eib = next(iter(found.values()))[2]
    if any(hit[2] != plain_eib for hit in found.values()):
        return java, 0
    close = next(k for k in range(min(found), len(lines)) if lines[k] == "    }")
    shift = close + 1
    helper = _checked_helper(plain_eib)
    lines[shift:shift] = ["", *helper]
    grown = len(helper) + 1
    for i in sorted(found, reverse=True):
        pad, call, _ = found[i]
        at = i + grown if i > close else i
        lines[at : at + len(_CHECKED)] = [f"{pad}{_CHECKED_HELPER}({call});"]
    return "\n".join(lines), len(found)


# --- the known routine -------------------------------------------------------------------------------------------

_DATE_HELPER = "compactDate"
_COBDATFT = re.compile(r"\A( +)com\.[\w.]+\.cobolrt\.le\.Cobdatft\.call\((\w+)\);")
_PUT = re.compile(r" {8}Cobol\.putText\(Field\.alphanumeric\((s_\w+), (\d+), (\d+), false\), (\w+), CS\);")
# input type, input date, output type, output date: (offset, length) in the record the routine is passed
_LAYOUT = [("0", "1"), ("1", "20"), ("21", "1"), ("22", "20")]

DATE_HELPER = """    /** COBDATFT from type 2 to type 2: the YYYY-MM-DD input as YYYYMMDD; the rest of the output field stays. */
    private static String compactDate(String isoDate, String outDate) {
        return isoDate.substring(0, 4) + isoDate.substring(5, 7) + isoDate.substring(8, 10) + outDate.substring(8);
    }"""


def _date_record(java: str, record: str) -> tuple[str, list[str]] | None:
    """(storage, the four items) when the record is typed Strings in COBDATFT's layout and nothing reads its bytes."""
    storage = _storage(record, java)
    pack = re.search(
        rf"(?m)^    private Field pack_{record}\(\) \{{\n(?P<body>(?:        [^\n]*\n)*?)        return {record};\n    \}}\n",
        java,
    )
    if storage is None or pack is None:
        return None
    body = pack.group("body").splitlines()
    puts = [m for line in body if (m := _PUT.fullmatch(line)) is not None]
    if len(puts) < 4 or len(puts) != len(body) or any(x[1] != storage for x in puts):
        return None
    if [(x[2], x[3]) for x in puts[:4]] != _LAYOUT or any(int(x[2]) < 42 for x in puts[4:]):
        return None
    # every other line naming the storage is its own declaration, a view nothing uses, or a typed field's copy
    for line in java.split("\n"):
        if not _word(storage, line) or _PUT.fullmatch(line):
            continue
        view = re.match(r"    private final Field (\w+) = ", line)
        own = f"private final Storage {storage} = " in line or line.startswith(
            f"        System.arraycopy(IMAGE_{storage}, "
        )
        read = re.fullmatch(rf" {{8}}\w+ = Cobol\.text\(Field\.alphanumeric\({storage}, \d+, \d+, false\), CS\);", line)
        unused = view and view[1] != record and len(re.findall(rf"(?<!\w){view[1]}(?!\w)", java)) == 1
        if not (own or read or unused or (view and view[1] == record)):
            return None
    return storage, [x[4] for x in puts[:4]]


def known_routines(java: str) -> tuple[str, int]:
    """(java, n) with n COBDATFT date calls as `compactDate` on the typed items, else (java, 0)."""
    if ".cobolrt.le.Cobdatft.call(" not in java or _word(_DATE_HELPER, java):
        return java, 0
    lines = java.split("\n")
    sites: dict[str, list[int]] = {}
    for i, line in enumerate(lines):
        if (m := _COBDATFT.fullmatch(line)) is not None:
            sites.setdefault(m[2], []).append(i)
    done: dict[int, str] = {}  # the call's line: what replaces pack_, the call and unpack_
    gone: list[str] = []
    for record, at in sites.items():
        found = _date_record(java, record)
        if found is None:
            continue
        _, (in_type, in_date, out_type, out_date) = found
        # the record's own uses: its declaration, pack_'s return and these calls; pack_ / unpack_ only around them
        counts = {record: 2 + len(at), f"pack_{record}": 1 + len(at), f"unpack_{record}": 1 + len(at)}
        if any(len(re.findall(rf"(?<!\w){name}(?!\w)", java)) != n for name, n in counts.items()):
            continue
        for i in at:
            pad = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
            if lines[i - 1] != f"{pad}pack_{record}();" or lines[i + 1] != f"{pad}unpack_{record}();":
                break
            before = [x for x in lines[max(0, i - 12) : i - 1] if _is_code(x)][-2:]
            if sorted(before) != sorted(f'{pad}{name} = "2";' for name in (in_type, out_type)):
                break  # another type is refused by the runtime: the call stays
        else:
            done.update(dict.fromkeys(at, f"{out_date} = {_DATE_HELPER}({in_date}, {out_date});"))
            gone.append(record)
    if not done:
        return java, 0
    helper_after = next(k for k in range(max(done), len(lines)) if lines[k] == "    }")
    lines[helper_after + 1 : helper_after + 1] = ["", *DATE_HELPER.split("\n")]
    for i in sorted(done, reverse=True):
        lines[i - 1 : i + 2] = [lines[i][: len(lines[i]) - len(lines[i].lstrip())] + done[i]]
    out = "\n".join(lines)
    for record in gone:
        out = re.sub(
            rf"    /\*\* [^\n]*\*/\n    private (?:Field|void) (?:pack|unpack)_{record}\(\) \{{\n(?:        [^\n]*\n)*?    \}}\n\n?",
            "",
            out,
        )
    return out, len(done)


def apply(java: str) -> tuple[str, int]:
    """(java, number of rewrites) with every house idiom in its one Java form."""
    total = 0
    passes = (file_status_display, status_checks, read_loops, file_error_tails, incident_reports, checked_links)
    for idiom in (*passes, known_routines):
        java, n = idiom(java)
        total += n
    return java, total
