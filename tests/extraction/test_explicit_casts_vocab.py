"""explicit_casts conversion-call vocabulary per language (#12203): sites and the lookalikes beside them."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parent / "languages"))
from _strict_harness import assert_redos_immune  # type: ignore

SITES = {
    "java": [
        "PaymentEvent p = PaymentEvent.class.cast(raw);",
        "list.map(Event.class::cast);",
        "Class<? extends Task> t = raw.asSubclass(Task.class);",
        "String s = Arrays.toString(values);",
        "String s = Objects.toString(value);",
        "List<String> n = stream.toList();",
        "x = stream.collect(Collectors.toSet());",
        "x = stream.collect(Collectors.toMap(k, v));",
        "x = stream.collect(Collectors.toUnmodifiableList());",
        "String[] a = list.toArray(new String[0]);",
        "x = s.toArray(String[]::new);",
        "char[] c = name.toCharArray();",
        "byte[] b = big.toByteArray();",
        "BigInteger i = dec.toBigInteger();",
        "String s = dec.toPlainString();",
        "BigDecimal d = new BigDecimal(text);",
        "BigInteger i = new java.math.BigInteger(text);",
    ],
    "csharp": [
        "ref uint r = ref Unsafe.As<float, uint>(ref sample);",
        "var v = Unsafe.BitCast<float, int>(f);",
        "var s = MemoryMarshal.Cast<byte, int>(span);",
        "var b = MemoryMarshal.AsBytes(span);",
        "return accountId.ToString();",
        'var s = total.ToString("N2");',
        "var s = user?.ToString();",
        "var u = query.ToList();",
        "var u = await query.ToListAsync(token);",
        "var a = rows.ToArray();",
        "var d = rows.ToDictionary(r => r.Id);",
        "var h = rows.ToHashSet();",
        "var l = rows.ToLookup(r => r.Key);",
        "var i = rows.ToImmutableArray();",
        "var f = rows.ToFrozenSet();",
        "var c = name.ToCharArray();",
        "var n = decimal.ToInt32(amount);",
        "var d = new decimal(ratio);",
        "var s = new string(chars);",
        "var s = Convert.ToString(value);",
        "var s = BitConverter.ToString(bytes);",
    ],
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
    "java": [
        "public String toString() {",
        "Object[] toArray() {",
        "public int intValue() {",
        'String s = String.format("%d", id);',
        "if (o instanceof String text) {",
        "long total = count;",
        "int intValue = 0;",
        "x = map.getIntValue();",
        "BigDecimal limit = defaultLimit;",
        "logger.toStringBuilder();",
        "Class<PaymentEvent> c = PaymentEvent.class;",
        "deck.cast(spell);",
    ],
    "csharp": [
        "public override string ToString()",
        "var s = new string('-', 40);",
        "var s = new string(c, width);",
        'var s = string.Format("{0}", id);',
        "if (payload is string text) {",
        "long total = count;",
        "decimal limit = new decimal();",
        "var x = order.ToStringBuilder;",
        "Unsafe.Add(ref r, 1);",
        "var t = Task.ToListener();",
    ],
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


@pytest.mark.parametrize(
    ("lang", "line", "expected"),
    [
        ("java", "char[] c = ((String) o).toCharArray();", 2),
        ("java", "String s = bytes.toString(StandardCharsets.UTF_8);", 1),
        ("java", "String s = Integer.toString(n);", 1),
        ("csharp", "var s = new string(name.Reverse().ToArray());", 2),
        ("csharp", "var s = int.Parse(t).ToString();", 2),
    ],
)
def test_neighbouring_conversions(lang: str, line: str, expected: int) -> None:
    assert len(_hits(lang, line)) == expected, line


@pytest.mark.parametrize(
    ("lang", "payload"),
    [
        ("java", "." + " " * 50000 + "toList"),
        ("java", "Arrays.toString(" * 20000),
        ("java", "class" + " " * 50000 + "."),
        ("csharp", "new string(" + "a(" * 20000),
        ("csharp", "new string(a" + "(a)" * 20000),
        ("csharp", ".ToList<" + "a<" * 20000),
    ],
)
def test_conversion_arms_are_redos_immune(lang: str, payload: str) -> None:
    assert_redos_immune(LANGUAGE_DEFINITIONS[lang]["rules"]["explicit_casts"], payload)
