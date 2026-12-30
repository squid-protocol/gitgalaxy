"""#12200: the wave-1 `bitwise_ops` forms the Swift, C++ and Rust rules missed, the PHP type unions its rule counted,
and the lookalikes beside them.

Each form runs through the real pipeline inside a function. A count of 0 is a lookalike the rule must leave alone.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

WRAP = {
    "swift": ("func f() {\n", "\n}\n"),
    "cpp": ("void f() {\n", "\n}\n"),
    "rust": ("fn f() {\n", "\n}\n"),
    "php": ("<?php\nfunction f() {\n", "\n}\n"),
}

CASES = [
    ("swift", 1, "let masked = flags & readMask"),
    ("swift", 1, "let mode = baseMode | nonBlockFlag"),
    ("swift", 1, "let set = Mask.read | Mask.write"),
    ("swift", 1, "let low = FLAGS & mask"),
    ("swift", 1, "let top = UInt8(x) & 0x0F"),
    ("swift", 1, "perms &= allowedMask"),
    ("swift", 1, "roles |= adminFlag"),
    ("swift", 1, "let inv = ~mask"),
    ("swift", 2, "let cleared = flags & ~mask"),
    ("swift", 0, "typealias C = Codable & Sendable"),
    ("swift", 0, "func g(_ x: any Sendable & AnyObject) {}"),
    ("swift", 0, "struct F: ~Copyable {}"),
    ("swift", 0, "if 0..<10 ~= code {}"),
    ("swift", 0, "swap(&left, &right)"),
    ("swift", 0, "let ok = a && b || c"),
    ("cpp", 1, "masked = header_flags & kCompressBit;"),
    ("cpp", 1, "perms = read_perm | write_perm;"),
    ("cpp", 1, "uint32_t perms = readFlag | writeFlag;"),
    ("cpp", 1, "return lhs | rhs;"),
    ("cpp", 1, "auto v = s->mode & other;"),
    ("cpp", 1, "auto v = words[i] & other;"),
    ("cpp", 1, "mode = std::ios::in | std::ios::binary;"),
    ("cpp", 1, "value = input & MASK;"),
    ("cpp", 2, "masked = flags & ~mask;"),
    ("cpp", 2, "x = (a & ~mask);"),
    ("cpp", 0, "const Widget & w = make();"),
    ("cpp", 0, "Widget & operator=(const Widget & other);"),
    ("cpp", 0, "auto g = [](const Widget & w) { return 1; };"),
    ("cpp", 0, "std::function<void(const Widget & w)> cb;"),
    ("cpp", 0, "auto odd = nums | std::views::filter(is_odd);"),
    ("cpp", 0, "return nums | views::reverse;"),
    ("cpp", 0, "auto out = nums | take(3);"),
    ("cpp", 0, "ok = a && b || c;"),
    ("cpp", 0, 'log << "x = a & b";'),
    ("rust", 1, "let clear: u32 = !0x00FF_u32;"),
    ("rust", 1, "let inv = !0u8;"),
    ("rust", 1, "let top = !u32::MAX;"),
    ("rust", 1, "let inv = !(x as u64);"),
    ("rust", 0, "if !ready {}"),
    ("rust", 0, "if a != 0 {}"),
    ("rust", 0, 'println!("{}", 1);'),
    ("rust", 0, "if !(x as u32 == y) {}"),
    ("rust", 0, "if !(0..5).contains(&x) {}"),
    ("rust", 0, "let empty = !is_set(x);"),
    ("php", 0, "try { a(); } catch (TimeoutException | ConnectException $e) {}"),
    ("php", 0, "try { a(); } catch (\\A\\X | \\B\\Y | Z $e) {}"),
    ("php", 0, "try { a(); } catch (A |\n B $e) {}"),
    ("php", 0, "$g = function (int | string $x) {};"),
    ("php", 0, "$g = fn(Countable & ArrayAccess $x) => $x;"),
    ("php", 0, "$g = function (int | string ...$x) {};"),
    ("php", 0, "$g = function (int | null &$x) {};"),
    ("php", 0, "$g = function ($x): int | string { return $x; };"),
    ("php", 1, "$m = $a | MASK;"),
    ("php", 1, "$m = E_ALL & $level;"),
    ("php", 2, "$m = $a | B & $c;"),
    ("php", 1, "$m = $a | include $file;"),
    ("php", 1, "if ($a | FLAG) { b(); }"),
    ("php", 1, "$m ^= $byte;"),
]


@pytest.mark.parametrize(("lang", "expected", "code"), CASES)
def test_bitwise_form(lang: str, expected: int, code: str) -> None:
    head, tail = WRAP[lang]
    source = head + "  " + code + tail
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=source
    )
    found = res["equations"].get("bitwise_ops", 0)
    assert found == expected, f"{found} hits, expected {expected}: {code}"
