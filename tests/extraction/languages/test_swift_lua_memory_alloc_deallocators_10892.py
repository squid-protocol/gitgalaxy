"""#10892: swift and lua `memory_alloc` count requests for memory, never releases."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

DEALLOCATORS = [
    ("swift", "free(p)"),
    ("swift", "free (p)"),
    ("swift", "Darwin.free(p)"),
    ("swift", "p.deallocate()"),
    ("swift", "p.deallocate ()"),
    ("swift", "p.deallocate(capacity: n)"),
    ("swift", "buffer.baseAddress?.deallocate()"),
    ("lua", "ffi.C.free(p)"),
    ("lua", "ffi.gc(p, ffi.C.free)"),
]
ALLOCATORS = [
    ("swift", "malloc(n)"),
    ("swift", "calloc(n, 4)"),
    ("swift", "ManagedBuffer<Int, Int>"),
    ("swift", "UnsafeMutablePointer<Int>.allocate(capacity: 1)"),
    ("lua", "ffi.C.malloc(n)"),
    ("lua", "ffi.C.calloc(n, 4)"),
    ("lua", "ffi.C.realloc(p, n)"),
    ("lua", "collectgarbage()"),
]


def _rules(lang):
    return LANGUAGE_DEFINITIONS[lang]["rules"]


@pytest.mark.parametrize("lang,line", DEALLOCATORS)
def test_deallocator_is_not_an_allocation_site(lang, line):
    assert not _rules(lang)["memory_alloc"].search(line)


@pytest.mark.parametrize("lang,line", DEALLOCATORS)
def test_deallocator_still_counts_as_cleanup(lang, line):
    assert _rules(lang)["cleanup"].search(line)


@pytest.mark.parametrize("lang,line", ALLOCATORS)
def test_allocator_still_counts(lang, line):
    assert _rules(lang)["memory_alloc"].search(line)


def test_swift_deallocate_declaration_is_not_a_cleanup_site():
    assert not _rules("swift")["cleanup"].search("func deallocate() {")


def test_lua_guarded_allocation_counts_once():
    assert len(_rules("lua")["memory_alloc"].findall("ffi.gc(ffi.C.malloc(n), ffi.C.free)")) == 1
