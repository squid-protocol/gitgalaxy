"""#10892: haskell, kotlin and fortran `memory_alloc` count requests for memory, never releases."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

DEALLOCATORS = [
    ("haskell", "free p"),
    ("haskell", "finally (free p) done"),
    ("haskell", "bracket (return p) free f"),
    ("kotlin", "nativeHeap.free(p)"),
    ("kotlin", "nativeHeap.free (p)"),
    ("fortran", "DEALLOCATE(x)"),
    ("fortran", "deallocate (x)"),
    ("fortran", "CALL FREE(p)"),
    ("fortran", "free (p)"),
]
ALLOCATORS = [
    ("haskell", "p <- malloc"),
    ("haskell", "allocaBytes 8 $ \\p -> f p"),
    ("kotlin", "nativeHeap.alloc<IntVar>()"),
    ("kotlin", "memScoped { }"),
    ("kotlin", "allocArray<IntVar>(4)"),
    ("fortran", "ALLOCATE(x(10))"),
    ("fortran", "CALL MOVE_ALLOC(a, b)"),
    ("fortran", "p = MALLOC(8)"),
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


def test_fortran_variable_named_free_is_not_cleanup():
    assert not _rules("fortran")["cleanup"].search("free_count = 3")
    assert not _rules("fortran")["cleanup"].search("x = free + 1")
