"""explicit_casts conversion-call vocabulary per language (#12203): sites and the lookalikes beside them."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

SITES = {
    "go": [
        "n, err := strconv.Atoi(s)",
        "s := strconv.Itoa(n)",
        "v, _ := strconv.ParseUint(s, 10, 64)",
        "s := strconv.FormatInt(n, 16)",
        "buf = strconv.AppendBool(buf, ok)",
        "d, err := time.ParseDuration(s)",
        "t, _ := time.ParseInLocation(layout, s, loc)",
        "ip := net.ParseIP(s)",
        "a := netip.MustParseAddrPort(s)",
        "v := x.(Shape)",
    ],
    "php": [
        "$n = intval($s);",
        "$n = \\floatval($s);",
        "$c = chr(65);",
        "$n = hexdec($s);",
        "$a = iterator_to_array($it);",
        "$b = filter_input(INPUT_GET, 'flag', FILTER_VALIDATE_BOOL);",
        "$n = filter_var(trim($s), FILTER_VALIDATE_INT);",
        "$s = Status::tryFrom($raw);",
        "$d = Carbon::createFromFormat('Y-m-d', $raw);",
        "$d = date_create_immutable_from_format('Y', $raw);",
        "$t = strtotime($raw);",
        "$d = date_create($raw);",
    ],
    "ruby": [
        "a = x.to_s",
        "a = x&.to_i",
        "a = rows.map(&:to_h)",
        "a = x.to_set",
        "a = x.chr",
        "d = Time.zone.parse(s)",
        "d = DateTime.strptime(s, fmt)",
    ],
    "kotlin": [
        "val n = s.toLongOrNull()",
        "val h = n.toString(16)",
        "val b = s.toBooleanStrictOrNull()",
        "val a = items.toTypedArray()",
        "val m = pairs.toMutableMap()",
        "val l = names.map(String::toInt)",
        "val e = Level.valueOf(s)",
        "val e = enumValueOf<Level>(s)",
        "val c = ArrayList<String>(source)",
        "val c = TreeMap(headers)",
    ],
    "swift": [
        "let n = UInt8(value)",
        "let a = Array(ids)",
        "let s = Set<Int>(ids)",
        "let d = Dictionary(uniqueKeysWithValues: pairs)",
        "let m = Mode(rawValue: raw)",
        "let m = Outer.Mode(rawValue: raw)",
        "let p = unsafeDowncast(x, to: View.self)",
    ],
    "python": [
        "arr = raw.astype(np.float32)",
        "a = arr.tolist()",
        "h = digest.hex()",
        "n = int.from_bytes(b, 'big')",
        "b = n.to_bytes(4, 'big')",
        "b = bytes.fromhex(s)",
        "f = float.fromhex(s)",
        "d = date.fromisoformat(s)",
        "d = datetime.strptime(s, fmt)",
        "d = datetime.fromtimestamp(ts)",
        "d = date.fromordinal(n)",
        "z = complex(a, b)",
        "s = frozenset(xs)",
        "b = bytearray(n)",
        "b = bytearray(s, 'utf-8')",
        "v = memoryview(buf)",
        "c = chr(65)",
        "n = ord(c)",
        "h = hex(n)",
        "o = oct(n)",
        "b = bin(n)",
    ],
    "embedded_python": [
        "arr = raw.astype(np.float32)",
        "a = arr.tolist()",
        "h = digest.hex()",
        "n = int.from_bytes(b, 'big')",
        "b = n.to_bytes(4, 'big')",
        "b = bytes.fromhex(s)",
        "f = float.fromhex(s)",
        "d = date.fromisoformat(s)",
        "d = datetime.strptime(s, fmt)",
        "d = datetime.fromtimestamp(ts)",
        "d = date.fromordinal(n)",
        "z = complex(a, b)",
        "s = frozenset(xs)",
        "b = bytearray(n)",
        "b = bytearray(s, 'utf-8')",
        "v = memoryview(buf)",
        "c = chr(65)",
        "n = ord(c)",
        "h = hex(n)",
        "o = oct(n)",
        "b = bin(n)",
    ],
    "javascript": [
        "const s = n.toString();",
        "const h = n.toString(16);",
        "const s = ok ? id.toString() : '';",
        "const t = Date.parse(raw);",
        "const o = Object.fromEntries(pairs);",
        "const c = String.fromCharCode(65);",
        "const c = String.fromCodePoint(...points);",
        "const n = s.charCodeAt(0);",
        "const n = s.codePointAt(i);",
    ],
    "typescript": [
        "const s = n.toString();",
        "const h = n.toString(16);",
        "const s = ok ? id.toString() : '';",
        "const t = Date.parse(raw);",
        "const o = Object.fromEntries(pairs);",
        "const c = String.fromCharCode(65);",
        "const c = String.fromCodePoint(...points);",
        "const n = s.charCodeAt(0);",
        "const n = s.codePointAt(i);",
    ],
}

LOOKALIKES = {
    "go": [
        "switch x.(type) {",
        "s := strconv.Quote(name)",
        "parser.ParseFloat(s)",
        "t := time.Now()",
    ],
    "php": [
        "function intval($x) {}",
        "$n = $math->intval($s);",
        "$c = Text::chr(65);",
        "$ok = filter_var($mail, FILTER_VALIDATE_EMAIL);",
        "$d = new DateTime();",
        "$d = date_create();",
    ],
    "ruby": [
        "def to_s",
        "def self.to_h",
        "a = x.to_json",
        "a = x.to_yaml",
        "o.to_s = 1",
        "d = parser.parse(s)",
        "r = (1..to_i)",
    ],
    "kotlin": [
        "val p = key to value",
        "val c = ArrayList<String>()",
        "val c = HashMap<String, Int>(16)",
        "val c = ArrayList<Row>(rows.size)",
        "val c = TreeSet(comparator)",
        "x.together()",
        "val v = map.valueFor(k)",
    ],
    "swift": [
        "if item is Clip {",
        "case is NetworkError:",
        'let s = String(format: "%.2f", d)',
        'let s = String(repeating: "-", count: 8)',
        "let a = Array(repeating: 0, count: 4)",
        "let a = Array<Int>()",
        "let o = Options(rawValue: 1 << 0)",
        'let n = Notification.Name(rawValue: "ready")',
        "init?(rawValue: String) {",
    ],
    "python": [
        "def hex(self):",
        "def ord(value):",
        "s = obj.bin(x)",
        "n = my_chr(x)",
        "f = fig.complex(x)",
        "t = arr.astype",
        "s = x.tolist_cache(y)",
    ],
    "embedded_python": [
        "def hex(self):",
        "def ord(value):",
        "s = obj.bin(x)",
        "n = my_chr(x)",
        "f = fig.complex(x)",
        "t = arr.astype",
        "s = x.tolist_cache(y)",
    ],
    "javascript": [
        "toString() {",
        "const s = Object.prototype.toString.call(x);",
        "const h = b.toString('hex');",
        'const e = b.toString("base64url");',
        "const t = Date.now();",
        "const e = Object.entries(o);",
        "x.charCodeAtSafe(0);",
    ],
    "typescript": [
        "toString() {",
        "const s = Object.prototype.toString.call(x);",
        "const h = b.toString('hex');",
        'const e = b.toString("base64url");',
        "const t = Date.now();",
        "const e = Object.entries(o);",
        "x.charCodeAtSafe(0);",
    ],
}


def _hits(lang: str, line: str) -> list:
    return list(LANGUAGE_DEFINITIONS[lang]["rules"]["explicit_casts"].finditer(line))


@pytest.mark.parametrize(("lang", "line"), [(lang, line) for lang, lines in SITES.items() for line in lines])
def test_a_conversion_is_counted_once(lang: str, line: str) -> None:
    assert len(_hits(lang, line)) == 1, line


@pytest.mark.parametrize(("lang", "line"), [(lang, line) for lang, lines in LOOKALIKES.items() for line in lines])
def test_a_lookalike_is_left_alone(lang: str, line: str) -> None:
    assert not _hits(lang, line), line
