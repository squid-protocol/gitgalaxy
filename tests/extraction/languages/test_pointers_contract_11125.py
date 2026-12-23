# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""
The `pointers` contract (gitgalaxy/standards/signal_contracts.py; #11125):
a site that takes, holds or dereferences a raw memory address.

An arrow of a return type is not one, and neither is an integer size type.
Rust counted every `->` (14 of 15 hits false, #10796); C++ counted the arrow of
a trailing or lambda return type; C and C++ counted `size_t` and `ptrdiff_t`.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _strict_harness import assert_redos_immune


def _hits(lang: str, code: str) -> int:
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["pointers"].findall(code))


NO_SITE = [
    ("rust", "fn main() -> u8 { 0 }"),
    ("rust", "let f = |x: u8| -> u8 { x };"),
    ("rust", "fn apply(f: fn(u8) -> u8, g: impl Fn() -> bool) {}"),
    ("rust", "fn get<'a>(s: &'a S) -> &'a str { &s.name }"),
    ("cpp", "auto area() -> int { return 0; }"),
    ("cpp", "auto size() const -> std::size_t;"),
    ("cpp", "auto run() noexcept -> void;"),
    ("cpp", "auto at(int i) override -> T;"),
    ("cpp", "auto f = [](int a) -> int { return a; };"),
    ("cpp", "auto g = [x]() mutable -> int { return x; };"),
    ("cpp", "auto h = [] -> int { return 1; };"),
    ("cpp", "requires(T t) { { t.size() } -> std::integral; };"),
    ("cpp", "size_t n = 0; ptrdiff_t d = 0;"),
    ("c", "size_t n = 0; ptrdiff_t d = 0;"),
]

SITE = [
    ("rust", "let p: *const u8 = std::ptr::null();", 2),
    ("rust", "fn take(p: *mut u8) -> NonNull<u8> {", 2),
    ("cpp", "node->next = head->next;", 2),
    ("cpp", "get()->run(); items[0]->stop();", 2),
    ("cpp", "T* operator->();", 1),
    ("cpp", "std::uintptr_t raw; intptr_t off;", 2),
    ("c", "node->next = NULL;", 1),
    ("c", "uintptr_t raw; intptr_t off;", 2),
]


@pytest.mark.parametrize(("lang", "code"), NO_SITE)
def test_arrows_and_size_types_are_not_pointer_sites(lang, code):
    assert _hits(lang, code) == 0


@pytest.mark.parametrize(("lang", "code", "want"), SITE)
def test_raw_address_sites_still_count(lang, code, want):
    assert _hits(lang, code) == want


@pytest.mark.parametrize("lang", ["rust", "c", "cpp"])
@pytest.mark.parametrize("payload", ["->" * 20000, ") " * 20000 + "->", "const " * 20000, "* const " * 10000])
def test_pointers_rules_are_redos_immune(lang, payload):
    assert_redos_immune(LANGUAGE_DEFINITIONS[lang]["rules"]["pointers"], payload)
