# ruff: noqa: S101
"""#12132 and #12131: keyword-family rules that counted a wrong form, missed a real one, or had no owner for a construct.

Each row is one snippet and the number of hits its family's contract gives it. The cells of the two issues that became a
stated absence are pinned in `test_stated_absence_cells_12095.py`.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

CASES = [
    # -- #12132 1: a Kotlin label is not an annotation
    ("kotlin", "decorators", "items.forEach { return@forEach }", 0),
    ("kotlin", "decorators", "this@Outer.run()", 0),
    ("kotlin", "decorators", "@Inject lateinit var a: A", 1),
    ("kotlin", "decorators", 'class A(@Named("x") val b: B)', 1),
    # -- 2: Java type lists, not comparisons; the diamond is an instantiation
    ("java", "generics", "if (x < MAX && y > 0) {}", 0),
    ("java", "generics", "if (x<MAX && y>0) {}", 0),
    ("java", "generics", "int z = x < MAX ? y > 0 ? 1 : 2 : 3;", 0),
    ("java", "generics", "for (int i=0;i<N;i++) { if (a>b) {} }", 0),
    ("java", "generics", "check(x < MAX, y > 0);", 0),
    ("java", "generics", "var a = new ArrayList<>();", 1),
    ("java", "generics", "Map<String, List<Integer>> m;", 1),
    ("java", "generics", "class Box<T extends A & B> {}", 1),
    ("java", "generics", "public static <T> T of(List<? super T> x) {}", 2),
    ("java", "generics", "class Table<\n    R extends Number,\n    V> {}", 1),
    # -- 3: a name is not a lock, and Object.freeze is JavaScript
    ("java", "immutability_locks", "boolean immutable = true;", 0),
    ("java", "immutability_locks", "Object.freeze(x);", 0),
    ("java", "immutability_locks", "return Collections.unmodifiableList(xs);", 1),
    ("java", "immutability_locks", "final int x = 5;", 1),
    # -- 4: TypeScript: one hit per list, none without one
    ("typescript", "generics", "type K = keyof Foo;", 0),
    ("typescript", "generics", "const r = Record;", 0),
    ("typescript", "generics", "case ParsingContext.Parameters:", 0),
    ("typescript", "generics", "let r: Record<string, number>;", 1),
    ("typescript", "generics", "let r: Required<Pick<Foo, 'a'>>;", 2),
    # -- 5: Perl: transliteration takes no pattern, split does
    ("perl", "regex_execution", "tr/a/b/;", 0),
    ("perl", "regex_execution", "$x =~ tr/a-z/A-Z/;", 0),
    ("perl", "regex_execution", "($n = $m) =~ y/a/b/;", 0),
    ("perl", "regex_execution", "my @a = split /,/, $s;", 1),
    ("perl", "regex_execution", "my @a = split(m{,}, $s);", 1),
    ("perl", "regex_execution", "my @a = split ( ' ', $s );", 1),
    ("perl", "regex_execution", "for my $t (split $re, $line) {}", 1),
    ("perl", "regex_execution", "$split / 2; %split = (); $o->{split};", 0),
    ("perl", "regex_execution", "f($s); $s{key} = 1; g($m); sprintf('(%s)', $n);", 0),
    ("perl", "regex_execution", "if ($x =~ /foo/) {}", 1),
    ("perl", "regex_execution", "s/foo/bar/; my $r = qr{x};", 2),
    # -- 6: Go: sync.Pool caches objects. A typed atomic counts at its calls, not its type (owner ruling 2026-12-02)
    ("go", "sync_locks", "var p = sync.Pool{New: f}", 0),
    ("go", "sync_locks", "var n atomic.Int64", 0),
    ("go", "sync_locks", "mu.Lock()\natomic.AddInt64(&n, 1)", 2),
    # -- 7: Zig: address-of and optional pointers
    ("zig", "pointers", "const p = &x;", 1),
    ("zig", "pointers", "foo(&.{ a, b }, &buf);", 2),
    ("zig", "pointers", "fn f(n: ?*Node) !*Node {}", 2),
    ("zig", "pointers", "const xs: []*Node = ys;", 1),
    ("zig", "pointers", "const m = a & b;", 0),
    ("zig", "pointers", "x &= mask;", 0),
    ("zig", "pointers", "const m = a * b;", 0),
    # -- 8: Solidity: assembly with flags or a dialect
    ("solidity", "inline_asm", 'assembly ("memory-safe") {', 1),
    ("solidity", "inline_asm", 'assembly "evmasm" {', 1),
    ("solidity", "inline_asm", "assembly {", 1),
    ("solidity", "inline_asm", "assembly(x);", 0),
    # -- 10, 17: what the dropped rules matched keeps its owner
    ("solidity", "safety", "function f() public nonReentrant {", 1),
    ("shell", "safety", "command -v git", 1),
    ("shell", "safety", 'target="${1:-production}"', 1),
    # -- 12: Erlang: a type with parameters
    ("erlang", "generics", "-spec f(X) -> X.", 0),
    ("erlang", "generics", "-type id() :: integer().", 0),
    ("erlang", "generics", "-callback init(Args :: term()) -> ok.", 0),
    ("erlang", "generics", "-type tree(K, V) :: {K, V}.", 1),
    ("erlang", "generics", "-opaque set(_E) :: map().", 1),
    # -- 13: R6: only the private list hides a name
    ("r", "encapsulation", "  public = list(", 0),
    ("r", "encapsulation", "  active = list(", 0),
    ("r", "encapsulation", "  private = list(", 1),
    # -- 14: Perl: Inline::C compiles C, a foreign-function bridge; Inline::ASM embeds machine code
    ("perl", "inline_asm", "use Inline 'C';", 0),
    ("perl", "inline_asm", "use Inline ASM => 'DATA';", 1),
    ("perl", "ipc_rpc_bridges", "use Inline 'C';", 1),
    ("perl", "ipc_rpc_bridges", "use Inline CPP => 'DATA';", 1),
    ("perl", "ipc_rpc_bridges", "use Inline ASM => 'DATA';", 0),
    ("perl", "ipc_rpc_bridges", "use Inline Config => x;", 0),
    # -- 15: HTML: a framework's directive, not an ordinary attribute
    ("html", "decorators", '<div class="card" style="x" lang="en" hidden>', 0),
    ("html", "decorators", '<svg data-max-width="3">', 0),
    ("html", "decorators", '<div hx-get="/x" x-show="open" v-model="a">', 3),
    # -- #12131 1: COBOL INSPECT writes the item or the counter
    ("cobol", "state_mutation", "INSPECT WS-A REPLACING ALL 'A' BY 'B'.", 1),
    ("cobol", "state_mutation", "INSPECT WS-A(1:WS-L)\n      TALLYING WS-N FOR CHARACTERS", 1),
    ("cobol", "state_mutation", "INSPECT WS-A CONVERTING 'abc' TO 'ABC'.", 1),
    ("cobol", "state_mutation", "INSPECT WS-A TALLYING N FOR ALL 'A' REPLACING ALL 'A' BY 'B'.", 1),
    ("cobol", "state_mutation", 'DISPLAY "STATEMENT INSPECT"\nDISPLAY "THEN" REPLACING', 0),
    ("cobol", "state_mutation", "IF INSPECT-COUNTER > 0 DISPLAY WS-REPLACING", 0),
    # -- 2: Haskell foreign import
    ("haskell", "ipc_rpc_bridges", 'foreign import ccall "sin" c_sin :: Double -> Double', 1),
    ("haskell", "ipc_rpc_bridges", "import Foreign.C.Types", 0),
    ("haskell", "ipc_rpc_bridges", "foreign export ccall f :: Int -> Int", 0),
    # -- 3: R compiled-source bridges
    ("r", "ipc_rpc_bridges", "cppFunction('int f() { return 1; }')", 1),
    ("r", "ipc_rpc_bridges", 'Rcpp::sourceCpp("a.cpp")', 1),
    ("r", "ipc_rpc_bridges", "my.sourceCpp(x)", 0),
    # -- 4: Ruby method generators
    ("ruby", "reflection_metaprogramming", "  attr_accessor :a, :b", 1),
    ("ruby", "reflection_metaprogramming", "  delegate :session, to: :request", 1),
    ("ruby", "reflection_metaprogramming", "  def_delegators :@list, :size", 1),
    ("ruby", "reflection_metaprogramming", "  delegate = pick(x)", 0),
    ("ruby", "reflection_metaprogramming", "  @delegate.call(:x)", 0),
    # -- 5: PHP run-time methods
    ("php", "reflection_metaprogramming", "Str::macro('x', function () {});", 1),
    ("php", "reflection_metaprogramming", "Str::mixin(new Extra());", 1),
    ("php", "reflection_metaprogramming", "$a->macro('x'); macro('x');", 0),
    # -- 6: HCL delete guards
    ("hcl", "safety", "  object_lock_enabled = true", 1),
    ("hcl", "safety", '  object_lock_enabled = "Enabled"', 1),
    ("hcl", "safety", "  retain_on_delete = true", 1),
    ("hcl", "safety", "  retain_on_delete = false\n  object_lock_enabled = false", 0),
]


@pytest.mark.parametrize(("lang", "family", "src", "expected"), CASES)
def test_hits(lang, family, src, expected):
    found = [m.group(0) for m in LANGUAGE_DEFINITIONS[lang]["rules"][family].finditer(src)]
    assert len(found) == expected, f"{lang}.{family} on {src!r}: {found}"


@pytest.mark.parametrize(
    ("lang", "family", "payload"),
    [
        ("java", "generics", "a<A" + "<A" * 50000),
        ("java", "generics", "a<A" + "&A" * 50000),
        ("typescript", "generics", "Record<" * 20000),
        ("perl", "regex_execution", "split" + " " * 100000),
        ("perl", "regex_execution", "=~" + " " * 100000),
        ("zig", "pointers", "&" * 100000),
        ("solidity", "inline_asm", "assembly (" * 20000),
        ("solidity", "inline_asm", "assembly" + " " * 100000),
        ("erlang", "generics", "-type " + "a" * 100000),
        ("erlang", "generics", "-type" + " " * 100000),
        ("cobol", "state_mutation", "INSPECT A " * 20000),
        ("cobol", "state_mutation", "INSPECT" + " " * 100000),
        ("html", "decorators", 'hx-a="' * 3000),
        ("ruby", "reflection_metaprogramming", "attr_reader" + " " * 100000),
        ("haskell", "ipc_rpc_bridges", " " * 50000 + "foreign"),
    ],
)
def test_no_backtracking_blowup(lang, family, payload):
    assert_redos_immune(LANGUAGE_DEFINITIONS[lang]["rules"][family], payload, timeout_sec=3.0)
