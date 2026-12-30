"""memory_alloc (#12208): the request forms the V2 inventory named, what must stay uncounted, and the inventory itself."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TESTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_TESTS), str(_TESTS / "tools")]

import keyword_depth_ledger as kdl  # noqa: E402
from _timing import assert_scales_linearly  # noqa: E402

CORE = "python javascript java go rust csharp cpp ruby php kotlin swift c".split()

# C++ takes every C request.
C_SITES = """p = sbrk(4096);
rc = brk(end);
p = mremap(old, n, m, 0);
p = pvalloc(n);
p = reallocf(p, n);
s = strdupa(name);
s = strndupa(name, n);
s = _strdup(name);
w = wcsdup(wide);
p = _alloca(n);
p = _malloca(n);
p = _aligned_malloc(n, 16);
p = _aligned_realloc(p, n, 16);
id = shmget(key, n, 0600);
p = HeapAlloc(GetProcessHeap(), 0, n);
p = HeapReAlloc(heap, 0, p, n);
p = VirtualAlloc(NULL, n, MEM_COMMIT, PAGE_READWRITE);
p = VirtualAllocEx(proc, NULL, n, MEM_COMMIT, PAGE_READWRITE);
p = LocalAlloc(LPTR, n);
p = GlobalAlloc(GMEM_FIXED, n);
p = CoTaskMemAlloc(n);
p = CoTaskMemRealloc(p, n);
s = SysAllocStringLen(NULL, n);
p = kmemdup(src, n, GFP_KERNEL);
s = kstrdup(name, GFP_KERNEL);
p = kvmalloc_array(n, size, GFP_KERNEL);
p = kzalloc_node(n, GFP_KERNEL, nid);
page = alloc_pages(GFP_KERNEL, order);
addr = __get_free_pages(GFP_KERNEL, order);
v = dma_alloc_coherent(dev, n, &handle, GFP_KERNEL);""".splitlines()

SITES = {
    "c": C_SITES,
    "cpp": C_SITES,
    "rust": """let v = Vec::<u8>::with_capacity(n);
let m = HashMap::<String, Vec<u8>>::with_capacity(n);
let v = Vec::with_capacity_in(n, alloc);
let m = HashMap::with_capacity_and_hasher(n, state);
v.try_reserve_exact(n)?;
let b = Box::<[u8]>::new_uninit_slice(n);
let b = Box::new_zeroed();
let a = Arc::new_uninit_slice(n);
let r = Rc::try_new(value)?;
let b = Box::new_in(value, alloc);
let f = Box::pin(future);
let r = Rc::new_cyclic(build);
let p = libc::malloc(n);
let p = libc::mmap(addr, n, prot, flags, fd, 0);""".splitlines(),
    "go": """p := C.malloc(C.size_t(n))
p := C.calloc(n, size)
s := C.CString(name)
b := C.CBytes(payload)
m := reflect.MakeMapWithSize(t, n)
c := reflect.MakeChan(t, depth)""".splitlines(),
    "javascript": """const f = new Float16Array(1024);
const a = Array.from({ length: n }, (_, i) => i);
const b = Uint8Array.from({ length: size });
const c = Array(n).fill(0);
const d = new Array(rows).fill(null);""".splitlines(),
}

C_LOOKALIKES = """free(p);
kfree(p);
HeapFree(heap, 0, p);
VirtualFree(p, 0, MEM_RELEASE);
CoTaskMemFree(p);
SysFreeString(s);
mm->brk(x);
ops.sbrk(x);
size_t HeapAllocCount;
int alloc_pages_total = stats.pages;""".splitlines()

LOOKALIKES = {
    "c": C_LOOKALIKES,
    "cpp": C_LOOKALIKES,
    "rust": """let f: Box<dyn Fn()> = value;
tokio::pin!(future);
let n = v.capacity();
use libc::malloc;
libc::free(p);
let x = Widget::new(n);""".splitlines(),
    "go": """p := new(int)
C.free(unsafe.Pointer(s))
s := C.GoString(cs)
c := reflect.MakeChan(t, 0)
m := reflect.MakeMap(t)""".splitlines(),
    "javascript": """const a = Array.from(items);
const b = Array.from({ length: 0 });
const c = list.fill(0);
const d = Array.of(1, 2, 3);
const e = Array(a, b).fill(0);
const f = new Widget(n);""".splitlines(),
}


def _rule(lang):
    return LANGUAGE_DEFINITIONS[lang]["rules"]["memory_alloc"]


def _cases(table):
    langs = dict(table, typescript=table["javascript"])
    return [(lang, line) for lang, lines in langs.items() for line in lines]


@pytest.mark.parametrize("lang,line", _cases(SITES))
def test_a_request_is_counted_once(lang, line):
    assert len(list(_rule(lang).finditer(line))) == 1, line


@pytest.mark.parametrize("lang,line", _cases(LOOKALIKES))
def test_a_lookalike_is_not_counted(lang, line):
    assert not _rule(lang).search(line), line


@pytest.mark.parametrize(
    "lang,unit",
    [
        ("c", "devm_kaaaaaaaaaaaaaaaaaaaaaaaaa "),
        ("cpp", "sbrk  "),
        ("rust", "Box::<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("go", "reflect.MakeChan(aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("javascript", "Array(                                                                "),
    ],
)
def test_the_new_arms_stay_linear(lang, unit):
    assert_scales_linearly(lambda n: _rule(lang).findall(unit * n), 4000, 16000, what=f"{lang} memory_alloc")


def test_each_core_inventory_answers_every_taxonomy_group():
    # #12208 (V1, V2): a group with no form in a language needs its reason, and no inventory names an unknown group.
    data = kdl.all_cells()
    ledger = data["ledgers"]["memory_alloc"]
    groups = set(ledger["taxonomy"]["groups"])
    assert set(CORE) <= set(ledger["cells"])
    for lang in CORE:
        inventory = ledger["cells"][lang]["attest"]["inventory"]
        forms, absent = inventory["forms"], inventory.get("not_applicable", {})
        assert set(forms) | set(absent) == groups and not set(forms) & set(absent), lang
        assert all(forms.values()) and all(absent.values()), lang
        assert kdl.level_of(data, "memory_alloc", lang) == (4, 4), lang
