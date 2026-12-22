"""#10909, proto `idioms`: house idioms that recur across an estate's programs become one Java form.

Slice 1: CardDemo's `9910-DISPLAY-IO-STATUS` (six batch programs), the paragraph that shows a file status as four
digits through a TWO-BYTES-BINARY / TWO-BYTES-ALPHA REDEFINES. The translated paragraph moves a byte through a binary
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
Off unless GITGALAXY_DET_PROTO=idioms."""

from __future__ import annotations

import re

_N = r"(?P<{0}>[a-z]\w*)"  # a camelCase Java id, captured once and reused


def _pattern() -> re.Pattern[str]:
    ids = {k: _N.format(k) for k in ("m", "st", "s1", "s2", "tb", "ta", "tr", "s4", "s43")}
    body = (
        "    /** 9910-DISPLAY-IO-STATUS. */\n"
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

HELPER = """    /** The file status as `FILE STATUS IS: NNNN` shows it (CardDemo's 9910-DISPLAY-IO-STATUS): a status that is not two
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
    """(java, 1) with the 9910-DISPLAY-IO-STATUS paragraph rewritten as one formatting method, else (java, 0)."""
    m = _METHOD.search(java)
    if m is None or len(_METHOD.findall(java)) != 1:
        return java, 0
    st, s1, s2 = m.group("st"), m.group("s1"), m.group("s2")
    if s1 == s2 or not _word(f"pack_{st}", java):
        return java, 0
    method = m.group("m")
    call = (
        f"    /** 9910-DISPLAY-IO-STATUS. */\n"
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
