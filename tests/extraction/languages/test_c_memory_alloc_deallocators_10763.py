"""#10763: C `memory_alloc` counts requests for memory, never releases."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

C_RULES = LANGUAGE_DEFINITIONS["c"]["rules"]

DEALLOCATORS = [
    "free(p);",
    "free (p);",
    "kfree(x);",
    "vfree(x);",
    "devm_kfree(dev, x);",
    "kmem_cache_free(c, o);",
    "xidata->free(xidata->data);",
]
ALLOCATORS = [
    "malloc(n);",
    "calloc(n, 4);",
    "realloc(p, n);",
    "aligned_alloc(16, n);",
    "mmap(NULL, n, 0, 0, fd, 0);",
    "alloca(n);",
    "kmalloc(n, GFP_KERNEL);",
    "kzalloc(n, GFP_KERNEL);",
    "kcalloc(n, 4, GFP_KERNEL);",
    "krealloc(p, n, GFP_KERNEL);",
    "vmalloc(n);",
    "vzalloc(n);",
    "devm_kzalloc(dev, n, GFP_KERNEL);",
    "kmem_cache_alloc(c, GFP_KERNEL);",
    "kmem_cache_zalloc(c, GFP_KERNEL);",
]


@pytest.mark.parametrize("line", DEALLOCATORS)
def test_deallocator_is_not_an_allocation_site(line):
    assert not C_RULES["memory_alloc"].search(line)


@pytest.mark.parametrize("line", ALLOCATORS)
def test_allocator_still_counts(line):
    assert C_RULES["memory_alloc"].search(line)


@pytest.mark.parametrize("line", ["free(p);", "kfree(x);", "vfree(x);", "devm_kfree(d, x);", "kmem_cache_free(c, o);"])
def test_deallocator_still_counts_as_cleanup(line):
    assert C_RULES["cleanup"].search(line)
