"""gitgalaxy#8010: a token counted by two keyword rules makes their co-occurrence definitional.
Pins the leaks removed here; the TS `extends` / generics leak is pinned with #8011's TS change.

The `pointers` contract (signal_contracts.py; #11125) is pinned at the end: a site that takes, holds or
dereferences a raw memory address. A return-type arrow is not one, and neither is an integer size type
(Rust counted every `->`, 14 of 15 hits false, #10796; C and C++ counted `size_t` and `ptrdiff_t`)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS as LD

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _strict_harness import assert_redos_immune


def _hits(lang: str, rule: str, text: str) -> list[str]:
    return [m.group(0).strip() for m in LD[lang]["rules"][rule].finditer(text)]


def test_c_size_t_is_not_a_safety_site():
    assert _hits("c", "safety", "size_t n = strlen(s);") == []
    assert _hits("c", "safety", 'assert(n > 0); snprintf(b, 4, "x");') == ["assert", "snprintf"]
    assert _hits("c", "pointers", "size_t n;") == []  # #11125: an integer size type, not a pointer either


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
def test_python_bare_pass_is_not_a_bypass(lang):
    assert _hits(lang, "safety_bypasses", "class A:\n    pass\n") == []
    assert _hits(lang, "safety_bypasses", "def f():\n    pass\n") == []


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize(
    "text",
    [
        "try:\n    f()\nexcept:\n    pass\n",
        "try:\n    f()\nexcept ValueError:\n    pass\n",
        "try:\n    f()\nexcept OSError: pass\n",
    ],
)
def test_python_swallowed_exception_is_one_bypass_site(lang, text):
    hits = _hits(lang, "safety_bypasses", text)
    assert len(hits) == 1 and hits[0].startswith("except") and hits[0].endswith("pass")


def test_php_exit_and_die_are_aborts_not_prints():
    assert _hits("php", "debug_prints", "exit(1); die('x');") == []
    assert _hits("php", "panics_and_aborts", "exit(1); die('x');") == ["exit", "die"]
    assert _hits("php", "debug_prints", "echo $x; var_dump($y);") == ["echo", "var_dump("]


def test_csharp_arrow_is_a_closure_not_a_structural_boundary():
    for text in ("x => x + 1", "int Get() => 1;"):
        assert _hits("csharp", "structural_boundaries", text) == []
    # #8863: closures count anonymous callables only; an expression-bodied member is not one.
    assert _hits("csharp", "closures", "x => x + 1") == ["x =>"]
    assert _hits("csharp", "closures", "int Get() => 1;") == []
    assert _hits("csharp", "structural_boundaries", "return x; class A {}") == ["return", "class"]


def test_intended_abort_tokens_stay_high_risk_execution():
    """The abort/spawn overlaps are decided intended (#2878 C1): each token must keep both owners."""
    assert "panic!" in _hits("rust", "high_risk_execution", 'panic!("x");')
    assert "panic!" in _hits("rust", "panics_and_aborts", 'panic!("x");')
    for tok in ("os.Exit", "exec.Command"):
        assert tok in _hits("go", "high_risk_execution", f"{tok}(1)")
    assert "os.Exit" in _hits("go", "panics_and_aborts", "os.Exit(1)")


def _pointer_count(lang: str, code: str) -> int:
    return len(LD[lang]["rules"]["pointers"].findall(code))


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
    # binary `*` / `&` as gofmt writes them
    ("go", "x := a * b"),
    ("go", "x := a*b + 2*math.Pi + f(c)*d + e[i]*f"),
    ("go", "return w&mask == exited && ok"),
    ("go", "f &^= flagAddr; g := a & b"),
    ("csharp", "var @fixed = 1; @stackalloc(x);"),
    # #11125: a reference declares no address, and multiplication has no type
    ("cpp", "void f(const String &p_name, Vector<T> &out, T &&tmp);"),
    ("cpp", "for (auto &x : items) {} const auto& y = x;"),
    ("cpp", "Foo &Foo::operator=(const Foo &other)"),
    ("cpp", "auto run()\n    -> std::string;"),
    ("cpp", "T operator*(T a, T b); x = a & b; y = a && b;"),
    ("cpp", "x = a * b; x *= 2; y = a*b;"),
    ("c", "x = a * b; x *= 2; y = a*b; z = a & b;"),
    ("csharp", "var z = a * b; var w = a & b && c; x *= 2; y = a*(b + c);"),
    ("csharp", 'int? n = null; var s = "a.*b"; using Alias = System.*;'),
]

SITE = [
    ("rust", "let p: *const u8 = std::ptr::null();", 1),  # ruling 2026-12-29 (#12170): a null constant is no site
    ("rust", "fn take(p: *mut u8) -> NonNull<u8> {", 2),
    ("cpp", "node->next = head->next;", 2),
    ("cpp", "get()->run(); items[0]->stop();", 2),
    ("cpp", "T* operator->();", 1),
    ("cpp", "std::uintptr_t raw; intptr_t off;", 2),
    ("c", "node->next = NULL;", 1),
    ("c", "uintptr_t raw; intptr_t off;", 2),
    # #11125: Go pointee names are not a list
    ("go", "func (w *response) f(p *node, t *testing.T) {", 3),
    ("go", "*p = (*q).x", 2),
    ("go", "var pp **node", 2),
    ("go", "var a []*node; var b [8]*node; var m map[string]*node", 3),
    ("go", "p := &x; q := &pkg.T{}; r := &[]int{}; s := &(v)", 4),
    ("go", "var u uintptr = uintptr(unsafe.Pointer(&x))", 4),
    ("csharp", "fixed (byte* p = b) { IntPtr h; q->n = 0; }", 4),
    # #11125: one site per level, however the star or ampersand is spaced
    ("c", "int* p; int *q; int** pp; char **argv;", 6),
    ("c", "x = (char *)buf; y = (T*)z; n = sizeof(PyObject *);", 3),
    ("c", "static PyObject *\nfoo(void)", 1),
    ("c", "static PyTypeObject*\n", 1),
    ("c", "*(p + 1) = 0; *++start = *next; x = &(a[0]); y = (void **)&q;", 7),
    ("cpp", "f(&x, &y); p = &obj; return &items[0];", 4),
    ("cpp", "std::vector<Node*> v; auto p = static_cast<T *>(q);", 2),
    ("cpp", "const Variant **p_args; Foo *&r = head;", 3),
    ("csharp", "byte* p; int** pp; MyStruct* s = (MyStruct*)h;", 5),
    ("csharp", "int *p = &x; *p = 1; Use(*p, &y);", 5),
]


@pytest.mark.parametrize(("lang", "code"), NO_SITE)
def test_arrows_and_size_types_are_not_pointer_sites(lang, code):
    assert _pointer_count(lang, code) == 0


@pytest.mark.parametrize(("lang", "code", "want"), SITE)
def test_raw_address_sites_still_count(lang, code, want):
    assert _pointer_count(lang, code) == want


@pytest.mark.parametrize("lang", ["rust", "c", "cpp", "go", "csharp"])
@pytest.mark.parametrize(
    "payload",
    [
        "->" * 20000,
        ") " * 20000 + "->",
        "const " * 20000,
        "* const " * 10000,
        "[" + "a" * 40000,
        "map[" * 10000,
        "*&" * 20000,
        "*" * 40000,
        " " * 40000 + "&x",
        "a* " * 10000,
        "static " * 10000 + "a *",
        "(" + " " * 40000 + "*",
        "\n" * 20000,
    ],
)
def test_pointers_rules_are_redos_immune(lang, payload):
    assert_redos_immune(LD[lang]["rules"]["pointers"], payload)


# #11125: `state_mutation` writes in expression position (#2765: a write to an existing binding).
WRITES = [
    ("return this.x ||= v;", 1),
    ("return (cache ??= make());", 1),
    ("return a || (a = b);", 1),
    ("while ((m = re.exec(s)) !== null) {}", 1),
    ("new Promise(resolve => promiseResolve = resolve)", 1),
    ("getLinks(node).flags |= Flags.This;", 1),
    ("delete this.cache[key];", 1),
    ("if (x) delete map.entry;", 1),
    ("x ||= v;", 1),
    ("kind => new (Ctor || (Ctor = make()))(kind)", 1),
    # cast, non-null and call-result targets
    ("(node as Node).flowNode = currentFlow;", 1),
    ("(child as any)[tracked] = true;", 1),
    ("(<any>window).count += 1;", 1),
    ("this.data!.done = true;", 1),
    ("properties.get(texture).__webglTexture = color;", 1),
    ("delete (x as any).y;", 1),
    ("delete this.map!.entry;", 1),
    # chained writes, statement starts, the comma after `++`
    ("a = b = c;", 2),
    ("const emit = state.stack[i] = check(node);", 1),
    ("global.after = global.suiteTeardown = function () {};", 2),
    ("if (a) x = 1; else y = 2;", 2),
    ("case Token.Plus_Equals: compound = true;", 1),
    ("default: result = x;", 1),
    ("for (i = 0; i < n; i++) {}", 2),
    ("if (!(expr = parse(tn))) return null;", 1),
    ("i++, j = 0;", 2),
    # TypeScript had not got javascript's swap and DOM mutator arms
    ("[a, b] = [b, a];", 1),
    ("document.head.appendChild(script);", 1),
]

NOT_WRITES = [
    "const depth = 1;",
    "function f(a = 1, b = 2) {}",
    "const f = (a = 1) => a;",
    "const r = /[^=]+=/;",
    "const s = url.replace(/=+$/, '');",
    "return a !== b && c >= d && e <= f;",
    "type F = { cb: () => void = noop };",
    "deleteUser(x.id); const delete_ = 1;",
    "const same = a === b;",
    "for (let i = 0; ;) {}",
    "const ok = x != y && p >= q;",
    "f(x).y === 1;",
    "(a as any).b == c;",
    "const g: () => void = noop;",
    "switch (x) { case 'a': return; default: break; }",
]


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
@pytest.mark.parametrize(("code", "want"), WRITES)
def test_expression_position_writes_count_once(lang, code, want):
    assert len(LD[lang]["rules"]["state_mutation"].findall(code)) == want


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
@pytest.mark.parametrize("code", NOT_WRITES)
def test_declarations_and_comparisons_are_not_writes(lang, code):
    assert _hits(lang, "state_mutation", code) == []


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
@pytest.mark.parametrize(
    "payload",
    [
        "return " * 10000,
        "if (" + " " * 40000,
        "|| (" * 10000,
        "if (" * 10000 + "a.b" * 10000,
        "delete " + "a" * 40000,
        "= a." * 10000,
        "= (" * 10000,
        "a(" * 20000,
        ";a" + ".a" * 20000,
        ";(" + " " * 40000,
        "case " * 8000,
        "!(" * 20000,
        "delete (" * 5000,
        "; [" + " " * 40000,
    ],
)
def test_state_mutation_expression_arms_are_redos_immune(lang, payload):
    assert_redos_immune(LD[lang]["rules"]["state_mutation"], payload)
