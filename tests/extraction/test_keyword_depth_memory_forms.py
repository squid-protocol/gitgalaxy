"""memory_alloc (#12208): the request forms the V2 inventory named, what must stay uncounted."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_TESTS))

from _timing import assert_scales_linearly  # noqa: E402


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

JAVA_SITES = """var m = HashMap.newHashMap(16);
var s = LinkedHashSet.newLinkedHashSet(n);
var b = ch.map(FileChannel.MapMode.READ_ONLY, 0, n);
var b = channel.map(MapMode.READ_WRITE, 0, n);
var q = new ArrayBlockingQueue<>(100);
var w = new WeakHashMap<String, Integer>(64);
var h = new LinkedHashSet<>(expectedSize);""".splitlines()

# #12208 (slice 2): the stdlib requests of the GC languages.
PYTHON_SITES = """p = libc.malloc(n)
p = self.libc.realloc(p, n)
a = (ctypes.c_int * n)()
a = (c_char * len(data))(*data)
b = bytes(size)
b = bytes(16)
x = [0.0] * n
x = [False] * width
x = [-1] * n
x = [[]] * 3
a = multiprocessing.Array("i", 10)
a = mp.RawArray("d", n)
a = RawArray(c_int, n)""".splitlines()

SITES = {
    "python": PYTHON_SITES,
    "java": JAVA_SITES,
    "swift": """let a = Array<Int>(unsafeUninitializedCapacity: n) { buf, count in count = 0 }
let s = String(unsafeUninitializedCapacity: n) { _ in 0 }
let b = [UInt8].init(unsafeUninitializedCapacity: 16) { _, c in c = 0 }
let d = Data(repeating: 0, count: n)
let t = String(repeating: "-", count: 40)
var set = Set<Int>(minimumCapacity: n)
var m = Dictionary<String, Int>(minimumCapacity: 8)
var h = [String: Int](minimumCapacity: 8)
let md = NSMutableData(length: n)
let mc = NSMutableData(capacity: n)
let ma = NSMutableArray(capacity: 10)
let ms = NSMutableString(capacity: n)
let os = NSMutableOrderedSet(capacity: n)""".splitlines(),
    "kotlin": """val p = malloc(n.convert())
val p = calloc(n, 4u)
p = realloc(p, n)
val p = platform.posix.malloc(16u)
val p = aligned_alloc(16u, n)
posix_memalign(out.ptr, 16u, n)
val m = mmap(null, len, PROT_READ, MAP_SHARED, fd, 0)
val s = strdup(name)
val a = List(n) { it * 2 }
val b = MutableList<Int>(grid.size * 2) { 0 }
val c = List<List<Int>>(h) { row }
val d = List(n, ::square)
val o = ByteArrayOutputStream(1024)
val o = ByteArrayOutputStream(DEFAULT_BUFFER_SIZE)
val q = PriorityQueue<Node>(capacity)
val c = ConcurrentHashMap<String, Int>(64)
val w = WeakHashMap<Key, Int>(16)
val l = LinkedHashSet<Int>(expectedSize)
val v = Vector<Int>(100)
val a = allocArrayOf(bytes)
val v = allocPointerTo<ByteVar>()
val m = HashMap.newHashMap(16)
val b = ch.map(FileChannel.MapMode.READ_ONLY, 0, n)""".splitlines(),
    "csharp": """var f = MemoryMappedFile.CreateNew(name, n);
var f = MemoryMappedFile.CreateFromFile(path);
var p = Marshal.StringToHGlobalAnsi(s);
var p = Marshal.StringToCoTaskMemUTF8(s);
var p = Marshal.SecureStringToGlobalAllocUnicode(secret);
p = NativeMemory.AlignedRealloc(p, n, 16);
list.Capacity = count;
var a = ArrayPool<byte>.Shared.Rent(n);
var o = MemoryPool<byte>.Shared.Rent(n);
var a = _pool.Rent(n);
var q = new PriorityQueue<int, int>(capacity);
var d = new ConcurrentDictionary<string, int>(4, 100);""".splitlines(),
    "ruby": """p = Fiddle.malloc(n)
p = Fiddle.realloc(p, n)
a = [nil] * n
a = [0] * size
b = IO::Buffer.map(file, n)
b = IO::Buffer.string(16)""".splitlines(),
    "php": """$p = $ffi->new('int[10]');
$p = $this->ffi->new('char[64]');
$s = shm_attach($key, 1024);
$a = new \\SplFixedArray(10);
$a = SplFixedArray::fromArray($x);""".splitlines(),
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
    "python": """y = a[0] * n
y = row[-1] * w
def bytes(size):
b = n.to_bytes(4, "big")
b = bytes(data)
a = array.array("i", values)
libc.free(p)
x = [1, 2] * n""".splitlines(),
    "java": """SegmentAllocator allocator;
var m = HashMap.newHashMap(0);
var v = stream.map(x -> x);
var m = new HashMap<>();""".splitlines(),
    "swift": """init(minimumCapacity: Int) {
public init(unsafeUninitializedCapacity: Int) {
init(unsafeUninitializedCapacity capacity: Int) {
let s = String(describing: x)
let q = Queue(minimumCapacity: 4)
let t = Timer(repeating: 1)
let d = NSMutableData()
let a = NSMutableArray(array: other)""".splitlines(),
    "kotlin": """import platform.posix.malloc
external fun malloc(size: Int): Long
val p = arena.malloc(n)
import kotlinx.cinterop.allocArrayOf
val a = listOf(1, 2)
val e = List(0) { it }
class List(val head: Int) {
fun List(head: Int, tail: Int) {
val x = items.toList()
val o = ByteArrayOutputStream()
val v = Vector(0, 0)
val v = Vector(x, y)
val l = LinkedList<Int>()
val a: SegmentAllocator = x
val v = list.map { it }""".splitlines(),
    "csharp": """ref struct Cursor {
void F(scoped ref int x) {
MemoryPool<byte> pool;
var p = MemoryPool<byte>.Shared;
list.Capacity = 0;
if (list.Capacity == count) {
var c = list.Capacity;
var view = MemoryMappedFile.OpenExisting(name);""".splitlines(),
    "ruby": """GC.start
GC.disable
GC.enable
ObjectSpace.each_object(String)
Fiddle.free(p)
y = a[0] * n""".splitlines(),
    "php": """$o = $factory->new('x');
$a = new ArrayObject([]);
shm_detach($s);""".splitlines(),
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
        ("python", "(c_int * aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("java", "ch.map(                                                                 "),
        ("csharp", "ArrayPool<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("ruby", "[0]                                                                     "),
        ("php", "new                                                                     "),
        ("kotlin", "List(aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("kotlin", "MutableList<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("swift", "Set<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("swift", "(                                                                       "),
    ],
)
def test_the_new_arms_stay_linear(lang, unit):
    assert_scales_linearly(lambda n: _rule(lang).findall(unit * n), 4000, 16000, what=f"{lang} memory_alloc")
