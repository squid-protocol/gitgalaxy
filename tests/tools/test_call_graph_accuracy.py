"""#3332 Level 1: the tree-sitter side of call_graph_accuracy.py names callees the
way the #3327 contract does (rightmost identifier, constructors and macros count)."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("tree_sitter_language_pack")

import call_graph_accuracy as cga
import tree_sitter_accuracy_audit as audit


def _zig_has_function_declaration():
    """The zig grammar of an older language pack (1.21) names no `function_declaration`; CI's 1.28 does."""
    import tree_sitter_language_pack as pack

    tree = pack.get_parser("zig").parse(b"fn a() void {}\n")
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type == "function_declaration":
            return True
        stack.extend(node.children)
    return False


needs_zig_function_declaration = pytest.mark.skipif(
    not _zig_has_function_declaration(), reason="installed zig grammar has no function_declaration node"
)


def _calls(lang, src):
    return {name: calls for name, _, calls, _node in cga.ts_functions(src.encode(), lang, audit)}


def test_python_callees_rightmost_and_nested_attribution():
    got = _calls("python", "def run(x):\n    a.b.save(x)\n    Foo()\n    def inner():\n        helper()\n")
    assert got == {"run": {"save", "Foo"}, "inner": {"helper"}}


def test_rust_scoped_constructor_and_macro():
    got = _calls("rust", 'fn run() {\n    let x = ControlFlow::Continue(1);\n    println!("{}", x);\n}\n')
    assert got == {"run": {"Continue", "println"}}


def test_java_constructor_and_method():
    got = _calls("java", "class A {\n  void run() {\n    new Foo().save();\n  }\n}\n")
    assert got == {"run": {"Foo", "save"}}


def test_powershell_cmdlets_methods_and_static_calls():
    """cmdlets, `$o.Save(1)`, `[Foo]::Make(2)` and pipeline stages are calls; `& $g`, dot-sourcing and a
    property read name no call."""
    src = (
        "function Run {\n  Get-Item $x\n  $o.Save(1)\n  [Foo]::Make(2)\n  & $g\n  . ./a.ps1\n"
        "  $o.Name\n  Write-Host 'hi' | Out-Null\n}\n"
    )
    assert _calls("powershell", src) == {"Run": {"Get-Item", "Save", "Make", "Write-Host", "Out-Null"}}


def test_powershell_construction_names_the_class():
    """#10710: `[Box]::new()` and `New-Object Box` call the class; a dotted library type names nothing."""
    src = (
        "function Run {\n  $a = [Box]::new(1)\n  $b = New-Object Lid 2\n  $c = New-Object -TypeName Pan\n"
        "  $d = [System.Text.StringBuilder]::new()\n  $e = New-Object System.Net.WebClient\n}\n"
    )
    assert _calls("powershell", src) == {"Run": {"new", "Box", "New-Object", "Lid", "Pan"}}


def test_powershell_module_qualified_names_the_function():
    """#11127: `Module\\Verb-Noun` calls the module's function; a script path is not stripped."""
    src = "function Run {\n  CommonLibrary\\Get-File 1\n  Lib.Core\\Get-Thing\n  .\\build.ps1\n}\n"
    assert _calls("powershell", src) == {"Run": {"Get-File", "Get-Thing", ".\\build.ps1"}}


def test_a_scheme_import_form_names_no_call():
    src = "(define (f x)\n  (import (only (scheme base) car))\n  (g x))\n"
    assert _calls("scheme", src) == {"f": {"g"}}


def test_constructor_chaining_is_a_call():
    """owner ruling 2026-12-28 (#12170): `super(x)` and `this(x)` call a constructor."""
    ts = "class A extends B {\n  constructor() {\n    super(1);\n  }\n}\n"
    assert _calls("typescript", ts) == {"constructor": {"super"}}
    groovy = "class A {\n  A() {\n    super(1)\n    this(2)\n  }\n}\n"
    assert _calls("groovy", groovy) == {"A": {"super", "this"}}


def test_tcl_commands_substitutions_and_namespaced_commands():
    """a command, `set` (built-in command per #3361), a `[subst]` inside `set`, and `ns::k` (rightmost segment)
    are calls; a command after an ERROR node (`puts "x $a"`) is still seen."""
    src = 'proc foo {a} {\n  set x [bar $a]\n  ns::k 1\n  puts "x $a"\n  baz\n}\n'
    assert _calls("tcl", src) == {"foo": {"set", "bar", "k", "puts", "baz"}}


def test_powershell_and_tcl_are_measured():
    assert {"powershell", "tcl"} <= set(cga.LANGS)


def test_pairing_drops_recursion_and_needs_nearby_lines():
    gg = [("run", 1, ["run", "save"]), ("far", 50, ["x"])]
    ts = [("run", 2, {"run", "save", "load"}, "run-node"), ("far", 10, {"x"}, "far-node")]
    assert cga._pair(gg, ts) == [("run", {"save"}, {"save", "load"}, "run-node")]


def test_cause_labels_inner_function_calls_and_non_calls():
    """--buckets: a call tree-sitter gives to an inner function, and a name that is no call."""
    src = b"def outer(x):\n    def inner():\n        save(x)\n    return inner\n"
    fns = {n: node for n, _, _, node in cga.ts_functions(src, "python", audit)}
    assert cga._cause("fp", "save", fns["outer"], "python", audit, False)[0] == ("fp:inner-named-function_definition")
    assert cga._cause("fp", "x", fns["outer"], "python", audit, False)[0].startswith("fp:not-a-call-in-ts:")
    assert cga._cause("fp", "nowhere", fns["outer"], "python", audit, False)[0] == "fp:outside-ts-function"


@needs_zig_function_declaration
def test_cause_labels_a_call_lost_to_a_tree_sitter_parse_error():
    """--buckets: a line tree-sitter-zig cannot parse can swallow a call, so the callee is
    missing from the tree; that is a grammar gap (`fp:ts-parse-error`), not a call GitGalaxy invented."""
    src = b"fn run(zir: u32) void {\n    x = pair(zir) 2 use(zir);\n}\nfn clean() void {\n    use(1);\n}\n"
    fns = {n: node for n, _, _, node in cga.ts_functions(src, "zig", audit)}
    assert cga._cause("fp", "use", fns["run"], "zig", audit, False)[0] == "fp:ts-parse-error"
    assert cga._cause("fp", "nowhere", fns["clean"], "zig", audit, False)[0] == "fp:outside-ts-function"


def test_regressions_respect_the_tolerance():
    base = {"c": {"matched_functions": 5, "precision_pct": 90.0, "recall_pct": 80.0}}
    assert cga.regressions({"c": {"precision_pct": 89.6, "recall_pct": 80.0}}, base) == []
    assert cga.regressions({"c": {"precision_pct": 89.0, "recall_pct": 80.0}}, base) == [
        "c: precision_pct 90.0 -> 89.0"
    ]


def test_c8_anonymous_function_calls_belong_to_the_enclosing_unit():
    """C8 (#3641): a callback is no unit of its own; its calls are the enclosing function's."""
    got = _calls(
        "javascript", "function run(xs) {\n  xs.forEach(function (x) { save(x); });\n  xs.map((y) => load(y));\n}\n"
    )
    assert got == {"run": {"forEach", "save", "map", "load"}}


def test_c8_nested_named_function_keeps_its_own_calls():
    got = _calls("python", "def outer(x):\n    def inner():\n        save(x)\n    return inner()\n")
    assert got["outer"] == {"inner"} and got["inner"] == {"save"}


def test_c3_go_conversion_is_a_call():
    got = _calls("go", "package m\nfunc Run(s string) {\n  w([]byte(s))\n}\n")
    assert got == {"Run": {"w", "byte"}}


@pytest.mark.parametrize(
    "lang, src, fn, callee",
    [
        ("rust", "fn run(xs: I) {\n  let v = xs.collect::<Vec<u8>>();\n}\n", "run", "collect"),
        ("csharp", "class A {\n  void Run(object[] xs) {\n    xs.OfType<Location>();\n  }\n}\n", "Run", "OfType"),
        ("java", "class A {\n  void run() {\n    Map m = new HashMap<String, Object>();\n  }\n}\n", "run", "HashMap"),
    ],
)
def test_generic_callee_is_the_function_not_its_type_argument(lang, src, fn, callee):
    assert _calls(lang, src)[fn] == {callee}


def test_cpp_qualified_unit_drops_its_own_leaf_recursion_only():
    # #3644: `Node::walk` calling bare `walk(`, `this->walk(` or `Node::walk(` is recursion;
    # `child->walk(` is another object's method and stays a call.
    src = (
        "int Node::walk(int a) {\n  walk(a - 1);\n  this->walk(a - 2);\n  Node::walk(0);\n"
        "  return other(a);\n}\n"
        "int Node::step(int a) {\n  return child->step(a);\n}\n"
    )
    got = _calls("cpp", src)
    assert got["Node::walk"] == {"other"}
    assert got["Node::step"] == {"step"}


@pytest.mark.parametrize(
    "lang, src, expected",
    [
        (
            "kotlin",
            "class A {\n  fun run(x: Int) {\n    a.b.save(x)\n    Foo(1)\n    xs.map { load(it) }\n  }\n}\n",
            {"save", "Foo", "map", "load"},
        ),
        (
            "scala",
            "object A {\n  def run(x: Int) = {\n    a.b.save(x)\n    new Foo(1)\n    Bar(2)\n    xs.map(y => load(y))\n  }\n}\n",
            {"save", "Foo", "Bar", "map", "load"},
        ),
        (
            "swift",
            "func run(x: Int) {\n  a.b.save(x)\n  Foo(1)\n  xs.map { load($0) }\n}\n",
            {"save", "Foo", "map", "load"},
        ),
        (
            "lua",
            "function run(x)\n  a.b.save(x)\n  obj:meth(1)\n  foo(2)\n  local f = function() load() end\nend\n",
            {"save", "meth", "foo", "load"},
        ),
    ],
)
def test_qualified_bare_constructor_and_callback_callees(lang, src, expected):
    """Step 2 of #3641: kotlin / scala / swift / lua name the rightmost identifier, count a
    constructor, and keep a callback's calls with the enclosing unit (C8)."""
    assert _calls(lang, src)["run"] == expected


@pytest.mark.parametrize("lang", cga.LANGS)
def test_every_measured_language_has_a_function_map_and_a_firing_call_node(lang):
    spec = audit.NODE_MAPS.get(lang) or cga._CALL_ONLY_NODE_MAPS[lang]
    assert spec["func_node_types"] and cga.CALL_NODE_TYPES


def test_kotlin_decoys_in_string_and_comment_are_not_calls():
    got = _calls("kotlin", 'fun run() {\n  val s = "save(1)"\n  // load(2)\n  keep()\n}\n')
    assert got == {"run": {"keep"}}


def test_swift_subscript_is_not_a_call_but_a_call_on_one_is():
    got = _calls("swift", 'func run(r: R) {\n  let h = r.headers["k"]\n  r.items[0].save()\n}\n')
    assert got == {"run": {"save"}}


def test_scala_qualified_generic_constructor_names_the_type():
    got = _calls("scala", "object A {\n  def run() = new util.HashSet[T]()\n}\n")
    assert got == {"run": {"HashSet"}}


@pytest.mark.parametrize(
    "lang, src, expected",
    [
        (
            "zig",
            'fn run(x: u8) void {\n  a.b.save(x);\n  foo(1);\n  _ = @intCast(x);\n  _ = @import("x");\n}\n',
            {"save", "foo", "intCast", "import"},
        ),
        (
            "dart",
            "class A {\n  void run(int x) {\n    a.b.save(x);\n    w?.call(1);\n    xs..sort()..clear();\n"
            "    foo(1);\n    var f = Foo(2);\n    new Bar();\n    Baz<int>(1);\n    xs.map((y) => load(y));\n  }\n}\n",
            {"save", "call", "sort", "clear", "foo", "Foo", "Bar", "Baz", "map", "load"},
        ),
        (
            "haskell",
            "run x = do\n  save x\n  Map.insert 1 x\n  print $ load x\n  return (Just x)\n",
            {"save", "insert", "print", "load", "return", "Just"},
        ),
        (
            "perl",
            'sub run {\n  my $x = shift;\n  save($x);\n  $o->meth(1);\n  Foo::bar(2);\n  print "x";\n}\n',
            {"shift", "save", "meth", "bar", "print"},
        ),
    ],
)
def test_zig_dart_haskell_perl_callee_names(lang, src, expected):
    if lang == "zig" and not _zig_has_function_declaration():
        pytest.skip("installed zig grammar has no function_declaration node")
    """Step 2 of #3641: zig / dart / haskell / perl name the rightmost identifier (a zig builtin
    without its `@`), count a constructor, and keep a callback's calls with the enclosing unit."""
    assert _calls(lang, src)["run"] == expected


@needs_zig_function_declaration
def test_zig_and_dart_bodies_are_siblings_of_the_signature_yet_belong_to_it():
    assert _calls("zig", "fn a() void { x(); }\nfn b() void { y(); }\n") == {"a": {"x"}, "b": {"y"}}
    got = _calls("dart", "class A {\n  void a() { x(); }\n  int get b => y();\n}\nvoid c() { z(); }\n")
    assert got["a"] == {"x"} and got["c"] == {"z"}


def test_dart_constructor_initializer_list_and_const_callees_belong_to_the_constructor():
    """#6454: the `initializers` sit beside `constructor_signature`, and `const Foo.named()` names `named`."""
    src = (
        "class A {\n  A({Foo? f, Bar? b}) : _f = f ?? const Foo(), _b = b ?? const Bar.make() {\n    go();\n  }\n"
        "  A.n(int q) : w = Baz(q);\n}\n"
    )
    got = _calls("dart", src)
    assert got["A"] == {"Foo", "make", "go"}
    assert got["A.n"] == {"Baz"}


@pytest.mark.parametrize(
    "lang, src",
    [
        ("zig", 'fn run() void {\n  const s = "save(1)"; // load(2)\n  keep();\n}\n'),
        ("dart", "void run() {\n  var s = 'save(1)'; // load(2)\n  keep();\n}\n"),
        ("haskell", 'run x = keep "save 1" -- load 2\n'),
        ("perl", 'sub run {\n  my $s = "save(1)"; # load(2)\n  keep();\n}\n'),
    ],
)
def test_decoys_in_string_and_comment_are_not_calls(lang, src):
    if lang == "zig" and not _zig_has_function_declaration():
        pytest.skip("installed zig grammar has no function_declaration node")
    assert _calls(lang, src)["run"] == {"keep"}


def test_dart_index_and_list_are_not_calls_and_only_the_dollar_operator_applies_in_haskell():
    assert _calls("dart", "void run(m) {\n  var a = m['k'];\n  var b = [1];\n}\n")["run"] == set()
    assert _calls("haskell", "run x = f $ g x\n")["run"] == {"f", "g"}
    assert _calls("haskell", "run x = f x <> g . h\n")["run"] == {"f"}


@pytest.mark.parametrize(
    "stmt, expected",
    [
        ("save!()", {"save"}),
        ("a.save!(1)", {"save"}),
        ("a?.save!(1)", {"save"}),
        ("a!.save!(1)", {"save"}),
        ("this.save!()", {"save"}),
        ("a..save!()", {"save"}),
        ("a?..save!()", {"save"}),
        ("save!!()", {"save"}),
        ("!save!()", {"save"}),
        ("save!<int>(1)", {"save"}),
        ("save<int>!(1)", {"save"}),
        ("a.save<int>!(1)", {"save"}),
        ("load()!()", {"load"}),  # the outer call applies a result: no name
        ("xs[i]!()", set()),
        ("x![0]", set()),
        ("a != (b)", set()),
    ],
)
def test_dart_null_assertion_before_the_arguments_keeps_the_callee_name(stmt, expected):
    """#10126: `f!(x)` calls `f`, as the engine reads it (#10075); an index or a call result names nothing."""
    assert _calls("dart", f"void run() {{ {stmt}; }}")["run"] == expected


@pytest.mark.parametrize(
    "lang, stmt, expected",
    [
        ("kotlin", "xs[i](v)", set()),
        ("kotlin", "xs[i]!!(v)", set()),
        ("kotlin", "m.h[k]!!()", set()),
        ("kotlin", "a[i]!!.save()", {"save"}),
        ("kotlin", "a.save!!(1)", {"save"}),
        ("swift", "a.save!(1)", {"save"}),
        ("swift", "a.save?(1)", {"save"}),
        ("swift", "d[k]?(v)", set()),
        ("typescript", "a.save!(1)", {"save"}),
        ("typescript", "a.save?.(1)", {"save"}),
        ("typescript", "xs[i]!(v)", set()),
    ],
)
def test_postfix_operator_and_index_calls_in_the_sibling_languages(lang, stmt, expected):
    """#10126: an indexed callee has no static name (C3), so the index variable is never the callee."""
    keyword = {"kotlin": "fun", "swift": "func", "typescript": "function"}[lang]
    assert _calls(lang, f"{keyword} run() {{ {stmt} }}")["run"] == expected


def test_solidity_value_call_names_the_call_and_apex_constructors_and_methods():
    sol = _calls("solidity", "contract A{function f() public{ require(a); t.call{value: v}(d); g(1); }}")
    assert sol == {"f": {"require", "call", "g"}}
    apex = _calls("apex", "class A{void f(){ Map<Id,A> m = new Map<Id,A>(x); new Foo(); x.go(); }}")
    assert apex == {"f": {"Map", "Foo", "go"}}


def test_solidity_modifiers_in_a_header_are_calls():
    sol = _calls("solidity", "contract A{function f() public onlyOwner onlyRole(x) {}}")
    assert sol["f"] == {"onlyOwner", "onlyRole"}


def test_solidity_and_apex_are_measured():
    assert {"solidity", "apex"} <= set(cga.LANGS)


def test_haskell_constructor_patterns_are_not_calls_but_constructor_applications_are():
    """C3: `Para _` on a clause's left side, a case alternative, a lambda or a do-bind pattern matches; it does not call."""
    src = (
        "isPara (Para _) = True\n"
        "isPara _ = False\n"
        "run m = case m of\n"
        "  Left e -> fail e\n"
        "  Just (Wrap k) -> keep (Box k)\n"
        "  _ -> Nothing\n"
        "lam z = (\\(Pair a b) -> mk a b) z\n"
        "dobind m = do\n"
        "  Just x <- m\n"
        "  return (Some x)\n"
    )
    got = _calls("haskell", src)
    assert got["isPara"] == set()
    assert got["run"] == {"fail", "keep", "Box"}
    assert got["lam"] == {"mk"}
    assert got["dobind"] == {"return", "Some"}


def test_objective_c_messages_and_c_calls():
    src = (
        "@implementation Foo\n"
        "- (void)run:(id)obj {\n"
        "    [obj save:1 withFlag:YES];\n"
        "    [self helper];\n"
        "    c_func(42);\n"
        "}\n"
        "@end\n"
    )
    assert _calls("objective-c", src) == {"run": {"save", "helper", "c_func"}}


def test_shell_commands_substitutions_and_contract_non_calls():
    src = 'run() {\n    echo "hi"\n    my_helper "$1"\n    local x=$(compute 1 2)\n    return 0\n}\n'
    assert _calls("shell", src) == {"run": {"my_helper", "compute"}}


def test_objective_c_and_shell_are_measured():
    assert {"objective-c", "shell"} <= set(cga.LANGS)


def test_iife_curried_and_subscript_callees_do_not_grab_body_or_arg_names():
    """Go IIFEs (`func() { return err }()`), curried / multi-arg-list calls (`f(a)(b)`),
    and computed subscript calls (`obj[method](v)`) have no static callee name of their own."""
    assert _calls("go", "package p\nfunc run() { defer func() { _ = helper(); return err }() }\n") == {
        "run": {"helper"}
    }
    assert _calls("typescript", "function run() { getA(SE)(E); (this as any)[method](v); }\n") == {"run": {"getA"}}
    assert _calls("scala", "object O { def run() = { auth.filter(a)(b) } }\n") == {"run": {"filter"}}
    assert _calls("python", "def run(x):\n    return make(arg)(x)\n") == {"run": {"make"}}


def test_perl_file_test_operators_are_not_calls():
    """File-test unary operators (`-e`, `-x`, `-f`) are operators, not function calls."""
    assert _calls("perl", "sub run { return -x $p && -e $q && defined $r; }\n") == {"run": {"defined"}}


def test_php_new_self_and_static_resolve_to_enclosing_class_and_match_is_not_a_call():
    src = (
        "<?php\nclass Pool {\n"
        "  public static function batch($a) { return new static($a); }\n"
        "  public function make($b) { $x = match($b) { 1 => new self($b), default => null }; return $x; }\n"
        "}\n"
    )
    assert _calls("php", src) == {"batch": {"Pool"}, "make": {"Pool"}}


def test_groovy_ada_fortran_matlab_and_scheme_callees():
    assert _calls("groovy", "class A { def run(x) { foo(1); a.b.save(x); new Bar(2) } }\n") == {
        "run": {"foo", "save", "Bar"}
    }
    assert _calls("ada", "procedure Run is\nbegin\n  Foo(1);\n  X := Pkg.Bar(2);\nend Run;\n") == {
        "Run": {"Foo", "Bar"}
    }
    assert _calls("fortran", "subroutine run(x)\n  call foo(x)\n  y = bar(x)\nend subroutine\n") == {"run": {"foo"}}
    assert _calls("matlab", "function y = run(x)\n  y = foo(x) + a.bar(1);\nend\n") == {"run": {"foo", "bar"}}
    assert _calls("scheme", "(define (run x) (foo (bar x) (quote (baz 1))))\n") == {"run": {"foo", "bar"}}


def test_groovy_ada_fortran_matlab_and_scheme_are_measured():
    assert {"groovy", "ada", "fortran", "matlab", "scheme"} <= set(cga.LANGS)


def test_matlab_cell_indexing_dynamic_field_and_error_are_not_calls():
    src = (
        "function y = run(layout, g, varargin)\n"
        "  if isempty(g), error('bad'); end\n"
        "  a = varargin{:};\n"
        "  b = g.params{1};\n"
        "  c = layout.outline{1}(:, 1);\n"
        "  d = g.(a)(1);\n"
        "  y = real_callee(a, b, c, d);\n"
        "end\n"
    )
    assert _calls("matlab", src) == {"run": {"isempty", "real_callee"}}


@pytest.mark.parametrize(
    ("lang", "src", "callee"),
    [
        ("javascript", "function run(xs) {\n  const f = () => { save(1); };\n}\n", None),
        ("python", "def outer(x):\n    def inner():\n        save(x)\n    return inner\n", "nested-named-function"),
    ],
)
def test_cause_family_splits_callbacks_from_named_nested_functions(lang, src, callee):
    assert cga.cause_family("fp:inner-named-arrow_function") == "fp:callback-attribution"
    assert cga.cause_family("fp:inner-named-lambda_expression") == "fp:callback-attribution"
    assert cga.cause_family("fp:inner-named-closure_expression") == "fp:callback-attribution"
    assert cga.cause_family("fp:inner-named-function") == "fp:callback-attribution"
    assert cga.cause_family("fp:inner-named-function_definition") == "fp:nested-named-function"
    assert cga.cause_family("fp:inner-named-method_declaration") == "fp:nested-named-function"
    if callee:
        fns = {n: node for n, _, _, node in cga.ts_functions(src.encode(), lang, audit)}
        assert cga.cause_family(cga._cause("fp", "save", fns["outer"], lang, audit, False)[0]) == f"fp:{callee}"


def test_cause_family_other_labels():
    assert cga.cause_family("fp:not-a-call-in-ts:identifier<pair") == "fp:not-a-call-in-ts"
    assert cga.cause_family("fp:ts-parse-error") == "fp:ts-parse-error"
    assert cga.cause_family("fp:contract-non-call") == "fp:contract-non-call"
    assert cga.cause_family("fn:call_expression/member_expression") == "fn:receiver-qualified-call"
    assert cga.cause_family("fn:call/attribute+generic") == "fn:receiver-qualified-call+generic"
    assert cga.cause_family("fn:call_expression/identifier+bang") == "fn:bare-name-call+bang"
    assert cga.cause_family("fn:call_expression/-") == "fn:no-callee-field"
    assert cga.cause_family("fn:call_expression/weird") == "fn:other-call-shape"
    assert cga.cause_family("fn:engine-attributes-to-another-function") == "fn:engine-attributes-to-another-function"


@pytest.mark.parametrize(
    ("shape", "family"),
    [
        ("procedure_call_statement/selected_component", "receiver-qualified-call"),
        ("function_call/selected_component", "receiver-qualified-call"),
        ("function_call/method_index_expression", "receiver-qualified-call"),
        ("method_call_expression/method", "receiver-qualified-call"),
        ("function_call_expression/function", "bare-name-call"),
        ("ambiguous_function_call_expression/function", "bare-name-call"),
        ("func1op_call_expression/ucfirst", "bare-name-call"),
        ("func1op_call_expression/pop", "bare-name-call"),
        ("func1op_call_expression/quotemeta", "bare-name-call"),
        ("func1op_call_expression/keys", "bare-name-call"),
        ("call_expression/template_function+generic", "bare-name-call+generic"),
        ("apply/variable", "bare-name-call"),
        ("object_creation_expression/generic_type+generic", "constructor-call+generic"),
        ("call/subscript", "computed-callee-call"),
        ("call/parenthesized_expression", "computed-callee-call"),
        ("call_expression/parenthesized_expression+generic", "computed-callee-call+generic"),
        ("new_expression/parenthesized_expression", "computed-callee-call"),
        ("call_expression/assignment_expression", "computed-callee-call"),
        ("call_expression/compound_literal_expression+generic", "computed-callee-call+generic"),
        ("member_call_expression/encapsed_string", "computed-callee-call"),
        ("function_call_expression/parenthesized_expression", "computed-callee-call"),
        # not listed: the same field type under another call node, and a wrapper with no node to read through
        ("call_expression/method", "other-call-shape"),
        ("call_expression/expression", "other-call-shape"),
        ("apply/apply", "other-call-shape"),
    ],
)
def test_cause_family_reads_each_grammars_callee_shapes(shape, family):
    assert cga.cause_family(f"fn:{shape}") == f"fn:{family}"


@pytest.mark.parametrize(
    ("lang", "src", "callee", "family"),
    [
        (
            "ada",
            "procedure Run is\nbegin\n   Children.Delete_First;\nend Run;\n",
            "Delete_First",
            "receiver-qualified-call",
        ),
        ("lua", "function run()\n  stderr:write('.')\nend\n", "write", "receiver-qualified-call"),
        ("perl", "sub run {\n  $et->GetInfo('Warning');\n}\n", "GetInfo", "receiver-qualified-call"),
        ("perl", "sub run {\n  my $x = OpenOutputFile($orig);\n}\n", "OpenOutputFile", "bare-name-call"),
        ("perl", "sub run {\n  my $x = ucfirst($y);\n}\n", "ucfirst", "bare-name-call"),
        ("c", "void run(void) {\n  (*getter)(x);\n}\n", "getter", "computed-callee-call"),
        ("python", "def run(k):\n    table[k](1)\n", "k", "computed-callee-call"),
        (
            "apex",
            "class A {\n  void run() {\n    List<Account> a = new List<Account>();\n  }\n}\n",
            "List",
            "constructor-call+generic",
        ),
        (
            "solidity",
            "contract C {\n  function run() public {\n    save(1);\n  }\n}\n",
            "save",
            "bare-name-call",
        ),
        (
            "solidity",
            "contract C {\n  function run() public {\n    token.save(1);\n  }\n}\n",
            "save",
            "receiver-qualified-call",
        ),
        ("haskell", "run x = compileTemplate x 1\n", "compileTemplate", "bare-name-call"),
        ("haskell", "run x = T.replace x x x\n", "replace", "receiver-qualified-call"),
        ("haskell", "run x = RawInline x x\n", "RawInline", "constructor-call"),
    ],
)
def test_a_missed_call_gets_its_family_from_a_real_parse(lang, src, callee, family):
    units = {n: (calls, node) for n, _, calls, node in cga.ts_functions(src.encode(), lang, audit)}
    unit = next(node for calls, node in units.values() if callee in calls)
    label, call = cga._cause("fn", callee, unit, lang, audit, False)
    assert cga.cause_family(label, call) == f"fn:{family}", label


def test_buckets_report_families_that_sum_to_the_causes():
    src = b"def outer(x):\n    def inner():\n        save(x)\n    return inner\n"
    fns = {n: node for n, _, _, node in cga.ts_functions(src, "python", audit)}
    label = cga._cause("fp", "save", fns["outer"], "python", audit, False)[0]
    assert cga.cause_family(label) == "fp:nested-named-function"


def test_crystal_fsharp_embedded_python_are_measured():
    assert {"crystal", "fsharp", "embedded_python"} <= set(cga.LANGS)


@pytest.mark.parametrize(
    "lang, src, expected",
    [
        (
            "crystal",
            'def run(x)\n  puts x\n  a.b.save(x)\n  Foo(Int32).new\n  s = "nah(2)" # nope(1)\n  x[0]\nend\n',
            {"puts", "b", "save", "new"},
        ),
        (
            "embedded_python",
            'def run(x):\n    a.b.save(x)\n    Foo(1)\n    s = "nah(2)"  # nope(1)\n    x[0]\n',
            {"save", "Foo"},
        ),
    ],
)
def test_crystal_and_embedded_python_callee_shapes(lang, src, expected):
    assert _calls(lang, src) == {"run": expected}


@pytest.mark.parametrize(
    "body, expected",
    [
        ("List.map g xs", {"map"}),  # curried and qualified: one call, the head
        ("(compose a b) x", {"compose"}),  # a parenthesised head names nothing itself
        ("List<int>()", {"List"}),  # generic constructor
        ("obj.Make<int>(x)", {"Make"}),
        ("new Foo(2)", {"Foo"}),
        ("a.Next().Value(1)", {"Next", "Value"}),
        ("x |> f |> List.rev", {"f", "rev"}),  # the applied side of a pipe, bare or qualified
        ("x ||> pair", {"pair"}),
        ("k <| 1", {"k"}),
        ("x |> S.make<int>", {"make"}),
        ("x |> (fun y -> lam y)", {"lam"}),
        ("a >> b", set()),  # composition applies nothing
        ("xs.[0]", set()),
        ('let s = "nah(2)"  // nope(1)\n    s', set()),
    ],
)
def test_fsharp_callee_shapes(body, expected):
    assert _calls("fsharp", f"let run x =\n    {body}\n") == {"run": expected}


def test_fsharp_values_and_properties_are_not_units():
    """C8: a value binding's calls stay with the enclosing function; a top-level value or an
    argument-less property starts no unit."""
    src = (
        "let top = setup ()\n"
        "let run x =\n    let v = load x\n    v\n"
        "type A() =\n    member this.Go(x) = save x\n    member this.P = prop ()\n"
    )
    assert _calls("fsharp", src) == {"run": {"load"}, "Go": {"save"}}


def test_infix_expression_is_a_call_in_kotlin_unless_bitwise():
    """#12170: a Kotlin named infix call is a call of that name; `shl`, `and` and the rest are operators."""
    got = _calls("kotlin", "fun run() {\n  a to b\n  c shl 2\n  d and e\n  keep()\n}\n")
    assert got == {"run": {"to", "keep"}}


def test_infix_expression_is_a_call_in_scala_unless_symbolic():
    """#11127: a Scala named infix call is a call of that name; `+` and `++` are left as operators."""
    got = _calls("scala", "object A {\n  def run() = {\n    a zip b\n    c ++ d\n    e + f\n    keep()\n  }\n}\n")
    assert got == {"run": {"zip", "keep"}}


def _labels(lang: str, src: str, kind: str, callee: str) -> str:
    import tree_sitter_accuracy_audit as audit

    ((_name, _line, _calls_, fn),) = cga.ts_functions(src.encode(), lang, audit)
    return cga._cause(kind, callee, fn, lang, audit, False)[0]


def test_a_missed_fsharp_pipe_call_is_labelled_by_its_node():
    """#3799: `x |> f` is a call to the reader, so its miss is not the shapeless `fn:?`."""
    assert _labels("fsharp", "let run x =\n    x |> save\n", "fn", "save").startswith("fn:infix_expression/")


@pytest.mark.parametrize(
    "src, kind, callee, label",
    [
        ("def run(a)\n  a.value = 1\nend\n", "fp", "value", "fp:setter-assignment"),
        ("def run(a) : String?\n  a\nend\n", "fp", "String?", "fp:type-name"),
        ("def run : self?\n  nil\nend\n", "fp", "self?", "fp:type-name"),
        ("def run(a)\n  b = uninitialized UInt8[2]\nend\n", "fn", "uninitialized", "fn:keyword-read-as-call"),
    ],
)
def test_crystal_causes_read_off_the_source(src, kind, callee, label):
    assert _labels("crystal", src, kind, callee) == label
    assert cga.cause_family(label) == label


def test_a_crystal_comparison_or_compound_assignment_is_no_setter():
    src = "def run(c)\n  c.server ||= build\n  c.port == 1\nend\n"
    for callee in ("server", "port"):
        assert _labels("crystal", src, "fp", callee) != "fp:setter-assignment"


def _fake(**kw):
    return SimpleNamespace(**{"parent": None, "start_byte": 0, **kw})


def _split(lang, label, callee="x", text="", calls=()):
    return cga._split_cause(label, None, callee, _fake(text=text.encode()), lang, audit, list(calls))


def test_split_labels_fortran_array_targets_and_functions_of_the_file():
    src = (
        b"subroutine run(n)\n  integer :: n, y\n  tbl(n) = 1\n  y = helper(n)\n  y = other(n)\n"
        b"end subroutine run\ninteger function helper(m)\n  integer :: m\n  helper = m\nend function helper\n"
    )
    fns = {n: node for n, _, _, node in cga.ts_functions(src, "fortran", audit)}
    labels = {c: cga._cause("fp", c, fns["run"], "fortran", audit, False)[0] for c in ("tbl", "helper", "other")}
    assert labels["tbl"] == "fp:indexed-assignment-target"
    assert labels["helper"] == "fp:function-of-this-file"
    assert labels["other"].startswith("fp:not-a-call-in-ts:call_expression<")


def test_indexed_target_needs_a_statement_start_and_an_equals_sign():
    for src, expected in (
        (b"  a(i, f(j)) = 1", True),
        (b"  a(i) == 1", False),
        (b"  y = a(i)", False),
        (b"  y = 1 + &\n  a(i) = 1", False),
    ):
        start = src.rindex(b"a(")
        assert cga._is_indexed_target(start, start + 1, src) is expected, src


def test_split_labels_a_fortran_call_past_the_units_own_end(monkeypatch):
    monkeypatch.setattr(cga, "_func_name_for_lang", lambda *a: "one")
    text = "subroutine one\n  call a\nend subroutine one\nsubroutine two\n  call b\nend subroutine two\n"
    elsewhere = "fn:engine-attributes-to-another-function"
    inside, past = _fake(start_byte=text.index("call a")), _fake(start_byte=text.index("call b"))
    assert _split("fortran", elsewhere, text=text, calls=[past]) == "fn:engine-attributes-past-unit-end"
    assert _split("fortran", elsewhere, text=text, calls=[inside, past]) == elsewhere
    assert _split("shell", elsewhere, text=text, calls=[past]) == elsewhere


def test_split_labels_ada_statement_calls_apart_from_expressions():
    elsewhere = "fn:engine-attributes-to-another-function"
    node = {"text": b"", "parent": None, "start_byte": 0, "end_byte": 0}
    statement, expression = _fake(type="procedure_call_statement", **node), _fake(type="function_call", **node)
    assert _split("ada", elsewhere, calls=[statement]) == "fn:engine-attributes-statement-call"
    assert _split("ada", elsewhere, calls=[expression]) == elsewhere
    assert _split("shell", elsewhere, calls=[statement]) == elsewhere


@pytest.mark.parametrize(
    "callee, body, expected",
    [
        ("API_AVAILABLE", "- (void)a API_AVAILABLE(ios(9)) {}", "fp:availability-annotation"),
        ("forKey", '- (id)a { [d decodeObjectOfClass:[B class] forKey:@"k"]; }', "fp:selector-keyword"),
        ("forKey", '- (id)a { [d forKey:@"k"]; }', None),
        ("forKey", "- (id)a { [d x:1 forKey:2]; forKey(3); }", None),
    ],
)
def test_split_labels_objective_c_annotations_and_selector_keywords(callee, body, expected):
    label = "fp:not-a-call-in-ts:method_declaration<ERROR"
    assert _split("objective-c", label, callee, body) == (expected or label)
    assert _split("swift", label, callee, body) == label


@pytest.mark.parametrize(
    "lang, label, callee, expected",
    [
        ("shell", "fn:command/command_name", "then", "fn:keyword-read-as-call"),
        ("shell", "fn:command/command_name", "*foo*", "fn:pattern-read-as-command"),
        ("shell", "fn:command/command_name", "sudo", "fn:wrapper-prefix-word"),
        ("shell", "fn:command/command_name", "basename", None),
        ("powershell", "fn:command/-", "Else", "fn:keyword-read-as-call"),
        ("powershell", "fn:command/-", "v..", "fn:fragment-read-as-command"),
        ("powershell", "fn:command/-", "New-Guid", None),
        ("python", "fn:command/-", "else", None),
    ],
)
def test_split_labels_shell_and_powershell_non_commands(lang, label, callee, expected):
    assert _split(lang, label, callee) == (expected or label)


def test_split_labels_ada_class_wide_conversions_and_objective_c_platform_arguments():
    attribute = "fp:not-a-call-in-ts:attribute_designator<function_call"
    assert _split("ada", attribute, "Class") == "fp:class-wide-conversion"
    assert _split("ada", attribute, "Value") == attribute
    error = "fp:not-a-call-in-ts:ERROR<method_declaration"
    annotated = "- (void)a API_AVAILABLE(ios(10), macosx(10.12)) {}"
    assert _split("objective-c", error, "ios", annotated) == "fp:availability-annotation"
    assert _split("objective-c", error, "macosx", annotated) == "fp:availability-annotation"
    assert _split("objective-c", error, "ios", "- (void)a { ios(1); }") == error
    assert _split("swift", error, "ios", annotated) == error


def test_split_labels_a_shell_command_name_cut_by_a_parse_error():
    label = "fn:command/command_name"
    cut = _fake(children=[_fake(type="ERROR")])
    whole = _fake(children=[_fake(type="command_name")])
    assert _split("shell", label, "::log::status", calls=[cut]) == "fn:in-ts-parse-error"
    assert _split("shell", label, "::log::status", calls=[cut, whole]) == label
    assert _split("powershell", label, "::log::status", calls=[cut]) == label


def test_split_labels_powershell_parameter_words_and_attributes():
    root = _fake(text=b"git log --diff-filter=d x")
    inside = _fake(parent=root, start_byte=root.text.index(b"filter"))
    apart = _fake(parent=root, start_byte=root.text.index(b" x") + 1)
    assert _split("powershell", "fn:command/-", "filter", calls=[inside]) == "fn:fragment-read-as-command"
    assert _split("powershell", "fn:command/-", "x", calls=[apart]) == "fn:command/-"
    elsewhere = "fn:engine-attributes-to-another-function"
    quoted = _fake(parent=_fake(type="attribute"), type="command")
    plain = _fake(parent=_fake(type="script_block"), type="command")
    _fake_root = quoted.parent
    _fake_root.parent = None
    plain.parent.parent = None
    assert _split("powershell", elsewhere, calls=[quoted]) == "fn:engine-attributes-inside-attribute"
    assert _split("powershell", elsewhere, calls=[quoted, plain]) == elsewhere


@pytest.mark.parametrize(
    "lang, label, callee, body, expected",
    [
        ("javascript", "fn:call_expression/identifier", "if", "", "fn:keyword-read-as-call"),
        ("javascript", "fn:call_expression/identifier", "require", "", "fn:load-form-read-as-call"),
        ("javascript", "fn:call_expression/identifier", "mark", "", None),
        ("groovy", "fp:not-a-call-in-ts:unit<command", "null", "x : null", "fp:literal-read-as-call"),
        ("groovy", "fp:not-a-call-in-ts:unit<command", "File", "def a = null", None),
        ("haskell", "fp:not-a-call-in-ts:record<infix", "Plain", "f (Plain{}:_ -> x)", "fp:record-pattern"),
        ("haskell", "fp:not-a-call-in-ts:record<infix", "Para", "Para{} -> x", "fp:record-pattern"),
        ("haskell", "fp:not-a-call-in-ts:record<infix", "Stream", "return Stream{ name = n }", None),
        (
            "objective-c",
            "fn:call_expression/identifier",
            "protocol",
            "@protocol(A)",
            "fn:compiler-directive-read-as-call",
        ),
        ("objective-c", "fn:call_expression/identifier", "protocol", "@protocol(A); protocol(x);", None),
        ("objective-c", "fn:call_expression/identifier", "setenv", "setenv(a);", None),
        (
            "shell",
            "fp:not-a-call-in-ts:command<compound_statement",
            "nsenter",
            "  exec nsenter -m",
            "fp:command-after-wrapper-prefix",
        ),
        ("shell", "fp:not-a-call-in-ts:command<compound_statement", "mkdir", '  atf_check -s "a\n" mkdir -m', None),
        ("shell", "fp:ts-parse-error", "_", "[*] as (i _) { id=$i }", "fp:match-binding-name"),
        ("shell", "fp:ts-parse-error", "ps", "for $(ps -e) { as (i _) }", None),
        (
            "c",
            "fp:not-a-call-in-ts:function_declarator<declaration",
            "fprintf",
            "  Py_BEGIN_ALLOW_THREADS\n  fprintf(fp);",
            "fp:statement-joined-to-macro-line",
        ),
        ("c", "fp:not-a-call-in-ts:function_declarator<declaration", "lock", "  MutexLock lock(_m);", None),
        ("powershell", "fp:ts-parse-error", "Tag", "$a = ${Tag}", "fp:braced-variable-name"),
        ("powershell", "fp:ts-parse-error", "ConvertFrom-Json", "$a | ConvertFrom-Json", None),
    ],
)
def test_split_labels_of_the_smaller_mixed_shapes(lang, label, callee, body, expected):
    fn = _fake(text=body.encode(), children=[], type="function", start_byte=0)
    assert cga._split_cause(label, None, callee, fn, lang, audit, []) == (expected or label)


def test_split_labels_crystal_calls_past_the_unit_and_parameters():
    label = "fn:in-ts-parse-error"
    text = b"def a(reader)\n    return reader, nil\n  end\n  other.upcase\n"
    root = _fake(text=b"  " + text, parent=None)
    fn = _fake(text=text, parent=root, start_byte=2)
    after = _fake(start_byte=2 + text.index(b"upcase"))
    inside = _fake(start_byte=2 + text.index(b"reader, nil"))
    assert cga._split_cause(label, None, "upcase", fn, "crystal", audit, [after]) == "fn:ts-unit-runs-past-end"
    assert cga._split_cause(label, None, "reader", fn, "crystal", audit, [inside]) == "fn:parameter-read-as-call"
    assert cga._split_cause(label, None, "nil", fn, "crystal", audit, [inside]) == label
    assert cga._split_cause(label, None, "reader", fn, "crystal", audit, [inside, after]) == "fn:parameter-read-as-call"


@pytest.mark.parametrize(
    "callee, body, expected",
    [
        ("ALOG", "x = 2.0 * ALOG(y)", "fp:intrinsic-function"),
        ("OS_TYPE", "x = OS_TYPE() == 1", "fp:empty-argument-call"),
        ("MAXALB", "x = 2.0 * MAXALB(i)", None),
    ],
)
def test_split_labels_fortran_calls_inside_expressions(callee, body, expected):
    src = f"subroutine run(i)\n  {body}\nend subroutine\n"
    kind = "relational" if "==" in body else "math"
    label = f"fp:not-a-call-in-ts:call_expression<{kind}_expression"
    fns = {n: node for n, _, _, node in cga.ts_functions(src.encode(), "fortran", audit)}
    fn = fns["run"]
    assert cga._split_cause(label, fn, callee, fn, "fortran", audit, []) == (expected or label)


def test_split_labels_that_name_non_calls_keep_their_own_family():
    for rest in (
        "keyword-read-as-call",
        "pattern-read-as-command",
        "fragment-read-as-command",
        "wrapper-prefix-word",
    ):
        assert cga.cause_family(f"fn:{rest}") == cga.cause_family(f"fn:{rest}")
        assert rest in cga.cause_family(f"fn:{rest}")


def _scheme(body: str, kind: str, label: str) -> str:
    """The label `x` gets inside `(define (run a) body)`, from a real parse."""
    src = f"(define (run a)\n  {body})\n"
    fns = {n: node for n, _, _, node in cga.ts_functions(src.encode(), "scheme", audit)}
    return cga._scheme_split(kind, "x", fns["run"], label)


@pytest.mark.parametrize(
    "body, label",
    [
        ("(lambda (x) x)", "fn:binding-formals-read-as-call"),
        ("(case-lambda [(x) x] [(x y) y])", "fn:binding-formals-read-as-call"),
        ("(let ([x 1]) x)", "fn:binding-formals-read-as-call"),
        ("(let* ((x 1)) x)", "fn:binding-formals-read-as-call"),
        ("(let go ([x 1]) x)", "fn:binding-formals-read-as-call"),
        ("(do ([x 0 (+ x 1)]) (#t))", "fn:binding-formals-read-as-call"),
        ("(let-values ([(x y) (two)]) y)", "fn:binding-formals-read-as-call"),
        ("(for/list ([x (in-list a)]) x)", "fn:binding-formals-read-as-call"),
        ("(cond [x 1] [else 2])", "fn:clause-head-read-as-call"),
        ("(case a [(x y) 1])", "fn:clause-head-read-as-call"),
        ("(match a [(x b) 1])", "fn:clause-head-read-as-call"),
        ("(record-case a [(x) (b) 1])", "fn:clause-head-read-as-call"),
        ("(syntax-case a () [(x b) 1])", "fn:clause-head-read-as-call"),
        ("(nanopass-case (L1 Expr) a [(x ,b) 1])", "fn:clause-head-read-as-call"),
        ("(with-syntax ([(x ...) a]) 1)", "fn:clause-head-read-as-call"),
        ("'(x 1)", "fn:quoted-template-read-as-call"),
        ("`(a (x 1))", "fn:quoted-template-read-as-call"),
        ("(make-port-handler [x (lambda () 1)])", "fn:method-clause-read-as-call"),
        ("(%seq (x ,a))", "fn:output-template-form"),
        ("#`(b (x a))", "fn:output-template-form"),
        ("#'(x a)", "fn:output-template-form"),
    ],
)
def test_a_scheme_name_that_is_never_applied_is_labelled_by_its_position(body, label):
    """#3799: `(x ...)` that binds, matches or quotes is no call, so it can't share a verdict with a missed call."""
    assert _scheme(body, "fn", "fn:?") == label
    assert cga.cause_family(label) == label


@pytest.mark.parametrize(
    "body",
    [
        "(x a)",
        "(cond [(x a) 1])",
        "(let ([b (x a)]) b)",
        "`(b ,(x a))",
        "(%seq (b ,(x a)))",
        "#`(b #,(x a))",
        "#`(b '#,(x a))",
        "(case a [(1) (x a)])",
        "(begin '(x 1) (x a))",
    ],
)
def test_a_scheme_call_keeps_its_label_even_beside_a_non_call(body):
    assert _scheme(body, "fn", "fn:?") == "fn:?"


@pytest.mark.parametrize(
    "body, label",
    [
        ("(define (inner) (x a))\n  (inner)", "fp:inner-named-define"),
        ("(define inner (lambda () (x a)))\n  (inner)", "fp:inner-named-define"),
        ("(map x a)", "fp:reference-not-applied"),
        ("(cond [x 1])", "fp:reference-not-applied"),
        ("(define (inner) (x a))\n  `(b ,(x a))", "fp:applied-form-the-walker-skips"),
        ("(define (run b) (x b))\n  (run a)", "fp:applied-form-the-walker-skips"),
        ("'(x 1)", "fp:not-a-call-in-ts:list<list"),
    ],
)
def test_a_scheme_engine_only_edge_is_split_by_how_the_name_is_used(body, label):
    assert _scheme(body, "fp", "fp:not-a-call-in-ts:list<list") == label


def test_scheme_labels_leave_the_family_of_a_nested_define_and_other_causes():
    assert cga.cause_family("fp:inner-named-define") == "fp:nested-named-function"
    assert _scheme("(map x a)", "fp", "fp:outside-ts-function") == "fp:outside-ts-function"


def test_the_cause_reader_applies_the_scheme_split_and_only_to_scheme():
    src = b"(define (run a)\n  (lambda (x) x))\n"
    fns = {n: node for n, _, _, node in cga.ts_functions(src, "scheme", audit)}
    assert cga._cause("fn", "x", fns["run"], "scheme", audit, False)[0] == "fn:binding-formals-read-as-call"
    assert _labels("python", "def run(a):\n    return a\n", "fn", "x") == "fn:?"


def _label(lang: str, kind: str, callee: str, src: str, elsewhere: bool = False) -> str:
    """The label `callee` gets in the unit `Run` of `src`, from a real parse."""
    fns = {n: node for n, _, _, node in cga.ts_functions(src.encode(), lang, audit)}
    return cga._cause(kind, callee, fns["Run"], lang, audit, elsewhere)[0]


@pytest.mark.parametrize(
    "callee, body, label",
    [
        ("StreamWriter", "$w = New-Object System.IO.StreamWriter($p)", "fp:new-object-constructor"),
        ("Foo", "New-Object -TypeName Foo ($p)", "fp:new-object-constructor"),
        ("Common", "$p = Common\\Get-Thing -Uri $u", "fp:module-qualifier"),
        ("config-file", "[string]${config-file}", "fp:braced-variable-name"),
        ("env", "$a = \"${env:HOME}/b\"\n  $env:CI = 'true'", "fp:braced-variable-name"),
        ("out", "${out} = 1", "fp:braced-variable-name"),
        ("Scans", "<#\n  .SYNOPSIS\n  Scans the items\n  #>\n  Real-One", "fp:comment-word"),
        ("Fetches", "# Fetches the thing\n  Real-One", "fp:comment-word"),
        # Negatives: the name is also a command, or the source says nothing about it.
        ("out", "${out} = 1\n  out -x", "fp:outside-ts-function"),
        ("Fetches", "# Fetches the thing\n  Write-Host 'Fetches'", "fp:outside-ts-function"),
        ("Common", "$p = .\\Common\\Get-Thing.ps1", "fp:outside-ts-function"),
        ("tDone", 'Write-Host "`tDone"', "fp:outside-ts-function"),
    ],
)
def test_split_labels_powershell_names_that_have_no_call_node(callee, body, label):
    src = f"function Run {{\n  {body}\n}}\n"
    fns = {n: node for n, _, _, node in cga.ts_functions(src.encode(), "powershell", audit)}
    assert cga._split_cause("fp:outside-ts-function", None, callee, fns["Run"], "powershell", audit, []) == label
    # Another language keeps its label.
    assert cga._split_cause("fp:outside-ts-function", None, callee, fns["Run"], "ada", audit, []) == (
        "fp:outside-ts-function"
    )


def _ada(body: str, extra: str = "") -> str:
    return f"package body P is\n{extra}   procedure Run (V : Item) is\n   begin\n      {body}\n   end Run;\nend P;\n"


def test_split_labels_ada_attribute_prefixes_and_class_wide_conversions():
    plain = "fn:function_call/identifier"
    attribute = "fn:attribute-prefix-read-as-call"
    assert _label("ada", "fn", "Natural", _ada("Put (Natural'Image (V.N));")) == attribute
    assert _label("ada", "fn", "Kind", _ada("Put (Pkg.Kind'Value (V.S));")) == attribute
    assert _label("ada", "fn", "Node", _ada("Visit (Node'Class (V));")) == plain
    assert _label("ada", "fn", "Node", _ada("Visit (Node'Class (V));"), True) == (
        "fn:engine-attributes-class-wide-conversion"
    )
    # A qualified expression is no attribute, and one plain call among attribute uses keeps the label.
    assert _label("ada", "fn", "Tree", _ada("Visit (Tree'(Make (V)));")) != attribute
    assert _label("ada", "fn", "Natural", _ada("Put (Natural'Image (Natural (V.N)));")) != attribute


def test_split_labels_ada_calls_to_a_function_declared_in_the_same_file():
    mixed = "fn:engine-attributes-to-another-function"
    own = "fn:engine-attributes-function-of-this-file"
    body = "Put (This.Image (V));"
    for keyword in ("function", "overriding function", "not overriding function"):
        extra = f"   {keyword} Image (V : Item) return String;\n"
        assert _label("ada", "fn", "Image", _ada(body, extra), True) == own
    # Indexing is spelled the same: no declaration, a commented-out one, or an object of that name.
    for extra in (
        "",
        "   -- function Image (V : Item) return String;\n",
        "   function Image (V : Item) return String;\n   Image : Table;\n",
        "   function Image (V : Item) return String;\n   procedure Q (A, Image : Table) is null;\n",
    ):
        assert _label("ada", "fn", "Image", _ada(body, extra), True) == mixed
    assert cga.cause_family(own) == own
    assert "attribute-prefix-read-as-call" in cga.cause_family("fn:attribute-prefix-read-as-call")


_ADA_SPEC = b"""package Pkg is
   function State (This : T) return S;
   function Evaluate (This : T) return S;
   type T is record
      Dependencies : State_Map;
   end record;
end Pkg;
"""
_ADA_OTHER = b"""package Other is
   function Dependencies (R : Release) return D;
   function Path (This : Root) return S;
   --  function Remarked return S;
end Other;
"""


@pytest.mark.parametrize(
    "callee, written, extra, expected",
    [
        ("Warn", 'TTY.Warn ("unknown")', "", "argument-cannot-index"),
        ("Spawn", 'OS.Spawn\n        (Command => "git")', "", "argument-cannot-index"),
        ("Append", 'Empty\n      .Append ("x")', "", "argument-cannot-index"),
        ("Line", "Line (Line'First)", "for Line of Output loop", "loop-element-indexed"),
        ("Dependencies", "This.Dependencies (Crate)", "", "component-indexed"),
        ("State", "This.State (Crate)", "State : Boolean;", "declared-function"),
        ("Evaluate", "R.Item.Evaluate (P)", "", "declared-function"),
        ("Path", "Path (This)", "Path : String := X;", "declared-function"),
        ("Path", "Path (I)", "Path : String := X;", None),
        ("Path", "Path (I)", "", "declared-function"),
        ("Element", "Element (I)", "", None),
        ("Map", "This.Map (Key)", "This.Map.Include (Key, X);", "component-indexed"),
        ("Map", "This.Map (Key)", "if This.Map.Contains (Key) then null; end if;", None),
        ("Remarked", "Remarked (I)", "", None),
    ],
)
def test_split_labels_ada_indexed_names_the_spec_and_corpus_settle(callee, written, extra, expected):
    source = f"package body Pkg is\n{extra}\n   X := {written};\nend Pkg;\n".encode()
    root = _fake(text=source)
    at = source.rindex(written.encode())
    node = _fake(type="function_call", parent=root, start_byte=at, end_byte=at + len(written))
    corpus = cga.ada_declarations([_ADA_SPEC, _ADA_OTHER, source])
    label = "fn:engine-attributes-to-another-function"
    fn = _fake(text=source)
    got = cga._split_cause(label, None, callee, fn, "ada", audit, [node], corpus)
    assert got == (f"fn:engine-attributes-{expected}" if expected else label)


@pytest.mark.parametrize(
    "callee, body, expected",
    [
        ("SNGL", "x = SNGL(y)", "fp:intrinsic-function"),
        ("make", "call_ = make(name='a', rc=rc)", "fp:keyword-argument-call"),
        ("make", "x = make(a, &\n& rc=rc)", "fp:keyword-argument-call"),
        ("make", "x = make(a(i), 'k=v')", None),
        ("make", "x = make(i == 1)", None),
        ("err", "character(len=9) :: msg\n x = err(msg)", "fp:non-integer-argument-call"),
        ("err", "integer :: msg\n x = err(msg)", None),
        ("err", "type(t), intent(in) :: msg\n x = err(msg)", "fp:non-integer-argument-call"),
        ("tbl", "n = size(tbl)\n x = tbl(i)", "fp:array-the-file-sizes"),
        ("tbl", "! size(tbl)\n x = tbl(i)", None),
    ],
)
def test_split_labels_fortran_names_in_assignments(callee, body, expected):
    label = "fp:not-a-call-in-ts:call_expression<assignment_statement"
    source = f"subroutine run()\n {body}\nend subroutine run\n".encode()
    fn = next(node for name, _, _, node in cga.ts_functions(source, "fortran", audit) if name == "run")
    assert cga._split_cause(label, fn, callee, fn, "fortran", audit, []) == (expected or label)


@pytest.mark.parametrize(
    "source, written, expected",
    [
        (
            "new X() {\n  boolean can(Repo r) throws A,\n    B {\n  }\n}",
            "can(Repo r)",
            "method-declaration-read-as-call",
        ),
        ("new X() {\n  public void can(Writer out) {\n  }\n}", "can(Writer out)", "method-declaration-read-as-call"),
        ("def a() {\n  return can(r) { it }\n}", "can(r)", None),
        ("def a() {\n  String s = can(r)\n}", "can(r)", None),
        ('x << """\n  files("${lib.can()}")\n"""', "can()", "call-in-gstring-interpolation"),
        ('x = """\n  <a onclick="can()">\n"""', "can()", "string-content-read-as-call"),
        ('x = """a"""\ncan()', "can()", None),
        ("def s = can ?\n  new A(can) : null", "can ?\n", "ternary-condition-read-as-call"),
        ("def s = can(x) ? 1 : 2", "can(x)", None),
    ],
)
def test_split_labels_groovy_func_nodes_that_the_source_settles(source, written, expected):
    root = _fake(text=source.encode())
    node = _fake(type="func", parent=root, start_byte=source.index(written), text=written.encode())
    got = _split("groovy", "fn:func/-", "can", source, calls=[node])
    assert got == (f"fn:{expected}" if expected else "fn:func/-")


@pytest.mark.parametrize(
    "callee, body, expected",
    [
        ("~Callable", "calls[i].~Callable();", "fp:explicit-destructor-call"),
        ("~Callable", "p->~Callable();", "fp:explicit-destructor-call"),
        ("~Callable", "~Callable();", None),
        ("Callable", "p->~Callable();", None),
    ],
)
def test_split_labels_an_explicit_cpp_destructor_call(callee, body, expected):
    label = "fp:ts-parse-error"
    assert _split("cpp", label, callee, body) == (expected or label)


@pytest.mark.parametrize(
    "define, body, expected",
    [
        ("#define same(a) \\\n  (a || is_nan(a))", "return same(x);", "fp:callee-from-macro-body"),
        ("#define same(a) (a || is_nan(a))", "return x;", None),
        ("#define same(a) (a)", "return same(x);", None),
        ("#define same(a) (a || is_nan(a))", "return same(x) && is_nan(x);", None),
    ],
)
def test_split_labels_a_cpp_callee_that_only_a_macro_body_writes(define, body, expected):
    root = _fake(text=f"{define}\nbool run() {{ {body} }}\n".encode())
    fn = _fake(text=f"bool run() {{ {body} }}".encode(), parent=root)
    got = cga._split_cause("fp:ts-parse-error", None, "is_nan", fn, "cpp", audit, [])
    assert got == (expected or "fp:ts-parse-error")


@pytest.mark.parametrize(
    "uses, expected",
    [
        ("use fs, only: exists, join_path", "fp:use-only-imported-name"),
        ("use fs, only: exists, &\n                    join_path", "fp:use-only-imported-name"),
        ("use fs, only: join_path => path_join", "fp:use-only-imported-name"),
        ("use fs, only: other => join_path", None),
        ("use fs", None),
        ("! use fs, only: join_path", None),
    ],
)
def test_split_labels_a_fortran_name_imported_by_a_use_only_list(uses, expected):
    label = "fp:not-a-call-in-ts:call_expression<assignment_statement"
    source = f"subroutine run()\n {uses}\n x = join_path(a, b)\nend subroutine run\n".encode()
    fn = next(node for name, _, _, node in cga.ts_functions(source, "fortran", audit) if name == "run")
    assert cga._split_cause(label, fn, "join_path", fn, "fortran", audit, []) == (expected or label)


def test_crystal_block_shorthand_is_a_call_and_when_dot_is_not():
    # #10123: `&.name` is an `implicit_object_call` block argument; `when .name?` is the same node, uncounted.
    src = "def run(xs, c)\n  xs.map(&.name)\n  xs.sum(0, &.size)\n  case c\n  when .digit?\n    1\n  end\nend\n"
    assert _calls("crystal", src) == {"run": {"map", "name", "sum", "size"}}
