"""#11127: PHP receivers typed from parameters, `new`, `catch` and class properties."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.receiver_types import (
    index_php_file,
    php_doc_return,
    php_docblock,
    php_new_receiver,
    php_receiver_types,
)
from gitgalaxy.core.return_types import extract_call_assigns, extract_return_type
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CLASS = "<?php\nnamespace Lib;\nclass {} {{ public function start() {{}} }}\n"


def _types(code: str, receivers: set[str]) -> dict[str, str]:
    return php_receiver_types(code, receivers, index_php_file(code), code.index("function go"))


def test_locals_come_from_parameters_new_and_catch():
    code = "function go(?A $a, B|C $b, int $i, &...$v) { $d = new D(); try {} catch (E $e) {} }"
    got = _types(code, {"a", "b", "i", "v", "d", "e", "unbound"})
    assert got == {"a": "A", "b": "", "i": "", "v": "", "d": "D", "e": "E"}


def test_a_second_different_answer_leaves_the_name_untyped():
    code = "function go(A $a, A $b, A $c, A $d) { $a = make(); $b = new B; $c = null; foreach ($x as $d) {} }"
    assert _types(code, {"a", "b", "c", "d"}) == {"a": "", "b": "", "c": "A", "d": ""}


def test_properties_come_from_declarations_promotion_and_construction():
    code = """class Main {
  private A $a;
  private $b;
  private $c;
  private $d;
  public function __construct(private E $e, F $f) { $this->b = new B; $this->c = $f; }
  public function reset() { $this->d = make(); }
  public function go() {}
}"""
    got = _types(code, {"this.a", "this.b", "this.c", "this.d", "this.e", "self.a", "this.nope"})
    assert got == {"this.a": "A", "this.b": "B", "this.c": "F", "this.d": "", "this.e": "E", "self.a": "A"}


def test_a_use_line_or_full_name_keeps_the_path_it_writes():
    code = "use Vendor\\{Pump, Motor as M};\nfunction go(Pump $p, M $m, \\Other\\Box $b, Sub\\Tank $t) {}"
    assert _types(code, {"p", "m", "b", "t"}) == {
        "p": "Pump",
        "@from:p": "Vendor\\Pump",
        "m": "Motor",
        "@from:m": "Vendor\\Motor",
        "b": "Box",
        "@from:b": "Other\\Box",
        "t": "",
    }


@pytest.mark.parametrize(
    "written,linked",
    [
        ("\\Lib\\Pump", True),  # the PSR-4 tail names lib/Pump.php though nothing imports it
        ("\\Vendor\\Pump", False),  # another namespace's class: not the repo's namesake
        ("Vendor\\Pump", True),  # relative to the namespace: not read, the name ladder still applies
        ("\\Logger", False),  # a class the repo does not define
    ],
)
def test_a_written_namespace_decides_whether_the_repo_class_is_meant(written, linked):
    files = {
        "lib/Pump.php": _CLASS.format("Pump"),
        "app/Main.php": f"<?php\nnamespace App;\nclass Main {{ function go({written} $p) {{ $p->start(); }} }}\n",
    }
    parsed = []
    for path, code in files.items():
        out = StructuralExtractor("php", LANGUAGE_DEFINITIONS).splice(code, "")
        parsed.append(
            {"path": path, "lang_id": "php", "functions": out["functions"], "classes": out.get("classes", [])}
        )
    sites, _ = resolve_calls(parsed, None)
    assert [s["dst_path"] == "lib/Pump.php" for s in sites if s["callee"] == "start"].count(True) == int(linked)


@pytest.mark.parametrize(
    "make",
    [
        lambda n: "use " * (n // 4),
        lambda n: "class A {" * (n // 10),
        lambda n: "function f(" * (n // 11),
        lambda n: "private " + " " * n,
        lambda n: "$a = new " + " " * n,
        lambda n: "[" * n,
        lambda n: "catch (" * (n // 7),
        lambda n: "$this->" + " " * n,
        lambda n: "$this->a instanceof A; " * (n // 23),
        lambda n: "match (true) { $a instanceof A => 1, " * (n // 37),
        lambda n: "switch (true) { case $a instanceof A: " * (n // 37),
        lambda n: "match (true) {" + "$a instanceof A => 1, " * (n // 22),
        lambda n: "switch (true) {" + "case $a instanceof A: break; " * (n // 29),
        lambda n: "if (!($a instanceof A)) { return; } " * (n // 36),
        lambda n: "$this->a = B::" + "c" * n,
    ],
)
def test_php_scans_are_linear(make):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extraction" / "languages"))
    from linear_assert import assert_linear

    def scan(n):
        text = make(n)
        php_receiver_types(text, {"a", "this.a"}, index_php_file(text), 0)

    assert_linear(scan, 6000, 12000)


# Round 2: `@var`, return and factory types, inherited and trait properties, field chains, `new X()->`, `?->`
_LIB = """<?php
namespace Lib;
class Pump { public function start() {} public static function make(): self { return new self(); } }
class Valve { public function start() {} }
class Tank { public Pump $pump; public $valve; function __construct() { $this->valve = new Valve(); } }
trait Vents { /** @var Valve */ protected $vent; }
function build() { return new Valve(); }
function fitted(): ?Pump { return null; }
"""
_APP = """<?php
namespace App;
use Vendor\\Box;
class Base {{ /** @var Pump */ protected $pump; protected ?Valve $valve; protected static $spare = null;
  public Box $box; }}
class Main extends Base {{
  use Vents;
  function made(): Valve {{ return new Valve(); }}
  function go($x, Tank $t, Pump $p) {{ {body} }}
}}
"""


def _starts(body: str, lib: str = _LIB, app: str = _APP) -> list[int]:
    """The lines of `lib/Pump.php` that `Main::go`'s calls to `start` reach by type: 3 is Pump's, 4 Valve's.
    An untyped receiver keeps the older match by name (`ambiguous`), which is left out."""
    parsed = []
    for path, code in {"lib/Pump.php": lib, "app/Main.php": app.format(body=body)}.items():
        out = StructuralExtractor("php", LANGUAGE_DEFINITIONS).splice(code, "", raw_content=code)
        parsed.append({"path": path, "lang_id": "php", "functions": out["functions"], "classes": out["classes"]})
    sites, _ = resolve_calls(parsed, None)
    calls = [s for s in sites if s["src_name"] == "go" and s["callee"] == "start" and s["dst_path"]]
    return [s["dst_line"] for s in calls if s["resolution"] != "ambiguous"]


@pytest.mark.parametrize(
    "body,line",
    [
        ("$this->pump->start();", 3),  # inherited, typed by `@var`
        ("$this->valve->start();", 4),  # inherited, declared
        ("$this->vent->start();", 4),  # a trait's property
        ("$t->pump->start();", 3),  # a field chain
        ("$t?->valve?->start();", 4),
        ("$p?->start();", 3),
        ("/** @var Valve $y */ $y = $x->get(); $y->start();", 4),
        ("/** @var ?Valve */\n $y = $x->get(); $y->start();", 4),
        ("/* @var $x Ignored */ /** @var Valve|null $x */ $x->start();", 4),
        ("/** @var Pump $y */ $y = new Valve(); $y->start();", 4),  # the code's own class wins
        ("(new Pump())->start();", 3),
        ("(new Valve)->start();", 4),
        ("(new Valve(f(1), [2]))->start();", 4),
        ("new Pump()->start();", 3),
        ("$v = $this->made(); $v->start();", 4),
        ("$v = self::made(); $v->start();", 4),
        ("$v = Pump::make(); $v->start();", 3),  # `: self`
        ("$v = build(); $v->start();", 4),  # no declared type: every return constructs one class
        ("$v = fitted(); $v->start();", 3),
        ("$v = null; $v = build(); $v->start();", 4),
    ],
)
def test_round_two_forms_reach_the_one_class(body, line):
    assert _starts(body) == [line]


@pytest.mark.parametrize(
    "body",
    [
        "$v = new Pump(); $v = $x->other(); $v->start();",
        "$v = build(); $v = fitted(); $v->start();",
        "$v = build()->first; $v->start();",
        "/** @var Pump[] $v */ $v = $x->all(); $v->start();",
        "/** @var Collection<Pump> $v */ $v = $x->all(); $v->start();",
        "/** @var Pump $v */ /** @var Valve $v */ $v = $x->get(); $v->start();",
        "$this->box->start();",  # inherited, a class a `use` line puts outside the repo
        "$this->spare->start();",
        "(new Pump() ?: $x)->start();",
    ],
)
def test_round_two_refusals_link_nothing(body):
    assert _starts(body) == []


def test_a_chain_through_a_class_outside_the_repo_links_nothing():
    app = """<?php
namespace App;
use Vendor\\Pump;
class Holder {{ public Pump $pump; }}
class Main {{ function go(Holder $h) {{ {body} }} }}
"""
    assert _starts("$h->pump->start();", app=app) == []
    assert _starts("(new Pump())->start();", app=app) == []


@pytest.mark.parametrize(
    "make",
    [
        lambda n: "/**" + " " * n + "@var",
        lambda n: "/** @var A */ " * (n // 14),
        lambda n: " * @var " * (n // 8),
        lambda n: "return " * (n // 7),
        lambda n: "$a = a\\" + "b\\" * (n // 2),
    ],
)
def test_php_comment_and_value_scans_are_linear(make):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extraction" / "languages"))
    from linear_assert import assert_linear

    def scan(n):
        text = make(n)
        php_receiver_types(text, {"a"}, index_php_file(text, text), 0, text)
        extract_call_assigns("php", text, {"a"})
        extract_return_type("php", "function f() {" + text + "}")
        php_new_receiver(text + "->f(", len(text) + 2)

    assert_linear(scan, 6000, 12000)


@pytest.mark.parametrize(
    "body",
    [
        "if ($x instanceof A) { $x->m(); }",
        "if (!$x instanceof A) { return; } $x->m();",
        "if (!($x instanceof A)) throw new E(); $x->m();",
        "assert($x instanceof A); $x->m();",
        "$x instanceof A && $x->m();",
        "return $x instanceof A ? $x->m() : null;",
        "if ($x instanceof A && $x->ok()) $x->m();",
    ],
)
def test_instanceof_narrows_a_receiver_used_only_under_the_proof(body):
    assert _types("<?php function go($x) { %s }" % body, {"x"}) == {"x": "A"}


@pytest.mark.parametrize(
    "body",
    [
        "if ($x instanceof A) { $x->m(); } else { $x->n(); }",
        "if (!$x instanceof A) { log_it(); } $x->m();",
        "if ($x instanceof A || $y) { $x->m(); }",
        "if ($x instanceof A) {} $x->m();",
        "if ($y) { if (!$x instanceof A) return; } $x->m();",
        "if ($x instanceof A) { $x->m(); } if ($x instanceof B) { $x->m(); }",
        "if ($x instanceof A) { $x = other(); $x->m(); }",
    ],
)
def test_instanceof_proves_nothing_for_a_use_outside_it(body):
    assert _types("<?php function go($x, $y) { %s }" % body, {"x"}).get("x", "") == ""


def test_param_docblock_types_parameters_and_foreach_elements():
    code = """<?php
    function go($p, $ms, $ts, Pump ...$vs) {
        foreach ($ms as $m) {}
        foreach ($ts as $key => &$t) {}
        foreach ($vs as $v) {}
    }
    """
    doc = "/** @param Pump|null $p\n * @param Motor[] $ms\n * @param array<int, \\A\\Tank> $ts */"
    index = index_php_file(code, code)
    got = php_receiver_types(code, {"p", "ms", "m", "t", "v"}, index, code.index("function go"), code, doc)
    assert got == {"p": "Pump", "ms": "", "m": "Motor", "t": "Tank", "@from:t": "A\\Tank", "v": "Pump"}


def test_a_reassigned_collection_types_no_element():
    code = "<?php function go($ms) { $ms = load(); foreach ($ms as $m) {} }"
    doc = "/** @param Motor[] $ms */"
    got = php_receiver_types(code, {"m"}, index_php_file(code), code.index("function go"), "", doc)
    assert got == {"m": ""}


def test_property_collection_and_own_factory():
    code = """<?php
    class M {
        /** @var list<Pump> */
        private array $ps;
        private $f;
        private $g;
        public function __construct() { $this->f = $this->make(); $this->g = self::make()->child; }
        private static function make(): Box {}
        public function go() { foreach ($this->ps as $p) {} }
    }
    """
    got = php_receiver_types(code, {"p", "this.f", "this.g"}, index_php_file(code, code), code.index("function go"))
    assert got == {"p": "Pump", "this.f": "Box", "this.g": ""}


def test_a_template_name_is_no_class():
    code = "<?php function go($p) {}"
    raw = "/**\n * @template T\n * @param T $p\n */\n" + code
    index = index_php_file(code, raw)
    assert php_receiver_types(code, {"p"}, index, code.index("function go"), "", raw) == {"p": ""}
    assert php_doc_return("/** @return T */", index.templates) == ""


def test_docblock_and_return_of_the_unit_own_function():
    raw = "/** @return Old */\nfunction make() {}\n/**\n * @return $this\n */\n#[Foo]\npublic static function make() {}"
    doc = php_docblock(raw, "make", raw.index("#[Foo]"))
    assert php_doc_return(doc) == "self"
    assert php_doc_return("/** @return Pump[] */") == ""


# Round 3: `$this->x instanceof`, `match (true)` / `switch (true)`, inherited elements, another class's factory
@pytest.mark.parametrize(
    "body",
    [
        "if ($this->p instanceof Pump) { $this->p->start(); }",
        "if ($this -> p instanceof Pump) { $this->p?->start(); }",
        "if (!($this->p instanceof Pump)) { return; } $this->p->start();",
        "assert($this->p instanceof Pump); $this->p->start();",
        "return $this->p instanceof Pump && $this->p->start();",
        "if (self::$p instanceof Pump) { self::$p->start(); }",
    ],
)
def test_a_property_is_narrowed_by_instanceof(body):
    code = f"<?php class M {{ private Device $p; static $s; public function go() {{ {body} }} }}"
    receiver = "self.p" if "self::$p" in body else "this.p"
    got = _types(code, {receiver})
    assert got == {receiver: "Pump"}


@pytest.mark.parametrize(
    "body",
    [
        "if ($this->p instanceof Pump) {} $this->p->start();",
        "if ($this->p instanceof Pump) { $this->p = make(); $this->p->start(); }",
        "if ($this->p instanceof Pump || $x) { $this->p->start(); }",
        "if ($x->p instanceof Pump) { $this->p->start(); }",
        "if (self::$p instanceof Pump) { $this->p->start(); }",
        "if ($this->pp instanceof Pump) { $this->p->start(); }",
    ],
)
def test_an_unproven_property_keeps_its_declared_type(body):
    code = f"<?php class M {{ private Device $p; public function go() {{ {body} }} }}"
    assert _types(code, {"this.p"}) == {"this.p": "Device"}


@pytest.mark.parametrize(
    "body,proven",
    [
        ("return match (true) { $x instanceof Pump => $x->start(), default => null };", True),
        ("return match (true) { $a => 1, $x instanceof Pump => $x->start(1, 2) };", True),
        ("switch (true) { case $x instanceof Pump: $x->start(); break; default: stop(); }", True),
        ("switch (true) { case $a: f(); break; case $x instanceof Pump: $x->start(); }", True),
        ("return match (true) { $x instanceof Pump => 1, default => $x->start() };", False),
        ("return match (true) { $a, $x instanceof Pump => 1, $b => $x->start() };", False),
        ("return match (true) { $x instanceof Pump || $b => $x->start() };", False),
        ("switch (true) { case $a: case $x instanceof Pump: $x->start(); }", False),
        ("switch (true) { case $x instanceof Pump: break; default: $x->start(); }", False),
        ("return match ($k) { $x instanceof Pump => $x->start() };", False),
    ],
)
def test_match_true_and_switch_true_arms_narrow(body, proven):
    code = f"<?php function go($x) {{ {body} }}"
    assert _types(code, {"x"}) == {"x": "Pump" if proven else ""}


@pytest.mark.parametrize(
    "parent,body,line",
    [
        ("/** @var Valve[] */ protected array $vs;", "foreach ($this->vs as $v) { $v->start(); }", 4),
        ("/** @var list<Valve> */ protected $vs;", "foreach ($this->vs as $k => &$v) { $v->start(); }", 4),
        ("/** @param Valve[] $vs */ function __construct(protected array $vs) {}",
         "foreach ($this->vs as $v) { $v->start(); }", 4),
        ("protected array $vs;", "foreach ($this->vs as $v) { $v->start(); }", None),
        ("/** @var Ghost[] */ protected $vs;", "foreach ($this->vs as $v) { $v->start(); }", None),
    ],
)  # fmt: skip
def test_an_inherited_collection_types_its_elements(parent, body, line):
    app = "<?php\nclass Root {{ PARENT }}\nclass Base extends Root {{}}\nclass Main extends Base {{ function go() {{ {body} }} }}\n"
    got = _starts(body, app=app.replace("PARENT", parent.replace("{", "{{").replace("}", "}}")))
    # an outside class answers no repo method; an unwritten element leaves the older match by name
    assert got == ([] if line is None else [line])


@pytest.mark.parametrize(
    "factory,made,line",
    [
        ("public static function make(): Valve {}", "Maker::make()", 4),
        ("public static function make() { return new Valve(); }", "Maker::make()", 4),
        ("/** @return Valve */ public static function make() {}", "Maker::make()", 4),
        ("public static function make(): self {}", "Maker::make()", None),
        ("public static function make(): Valve {}", "\\Vendor\\Maker::make()", None),
        ("public static function make(): Valve {}", "Maker::make()->child", None),
        ("public static function make() {}", "Maker::make()", None),
    ],
)
def test_a_property_set_from_another_classes_factory(factory, made, line):
    lib = _LIB + f"class Maker {{ {factory} public function start() {{}} }}\n"
    app = (
        "<?php\nnamespace App;\nclass Main {{ private $d; function __construct() {{ $this->d = MADE; }}\n"
        "function go() {{ {body} }} }}\n"
    ).replace("MADE", made)
    got = _starts("$this->d->start();", lib=lib, app=app)
    expected = (
        line if line is not None else (len(lib.splitlines()) if "self" in factory and "Vendor" not in made else None)
    )
    assert got == ([] if expected is None else [expected])


@pytest.mark.parametrize(
    "doc,line",
    [
        ("@var Collection<int, Valve>", 4),
        ("@var ArrayCollection<Valve>", 4),
        ("@var \\Illuminate\\Support\\Collection<int, Valve>", 4),
        ("@var ValveCollection<int, Valve>", 4),
        ("@var Traversable<Valve>", 4),
        ("@var Generator<int, Valve, mixed, void>", 4),
        ("@var Collection|Valve[]", 4),
        ("@var Valve[]|ArrayCollection", 4),
        ("@var Collection<int, Valve>|Valve[]|null", 4),
        ("@var array<int|string, Valve>", 4),
        ("@var Collection<int, Valve>|Pump[]", None),  # two elements
        ("@var Valve[]|Holder", None),  # `Holder` need not hold the same
        ("@var Repository<Valve>", None),  # a generic a `foreach` does not walk by value
        ("@var Generator<Valve>", None),
        ("@var Collection<int, array<Valve>>", None),
        ("@var Collection<int, Valve|Pump>", None),
        ("@var Collection<int, Valve, Pump>", None),
    ],
)
def test_a_generic_collection_types_its_elements(doc, line):
    body = "foreach ($this->vs as $v) { $v->start(); }"
    app = f"<?php\nclass Main {{ /** {doc} */ private $vs; function go() {{ BODY }} }}\n"
    got = _starts(body, app=app.replace("{", "{{").replace("}", "}}").replace("BODY", "{body}"))
    assert got == ([] if line is None else [line])


@pytest.mark.parametrize(
    "members,body,line",
    [
        ("/** @return Collection<int, Valve> */ function vs() {}", "foreach ($this->vs() as $v)", 4),
        ("/** @return Valve[] */ static function vs() {}", "foreach (self::vs() as $k => $v)", 4),
        ("/** @return list<Valve> */ static function vs($a) {}", "foreach (static::vs(1) as $v)", 4),
        ("function vs() {}", "foreach ($this->vs() as $v)", None),
        ("/** @return Valve[] */ function vs() {}", "foreach ($other->vs() as $v)", None),
        ("/** @return Valve[] */ function vs() {}", "foreach ($this->vs()->all() as $v)", None),
    ],
)
@pytest.mark.parametrize("inherited", [False, True])
def test_a_methods_docblock_types_the_elements_it_returns(members, body, line, inherited):
    holder = f"class Base {{ {members} }}\nclass Main extends Base {{" if inherited else f"class Main {{ {members}\n"
    app = f"<?php\n{holder} function go() {{ {body} {{ $v->start(); }} }} }}\n"
    got = _starts("", app=app.replace("{", "{{").replace("}", "}}"))
    if line is None:
        assert 4 not in got or len(got) != 1
    else:
        assert got == [line]


def test_a_comment_on_the_loop_variable_fills_an_unread_inherited_element():
    app = (
        "<?php\nclass Base {{}}\nclass Main extends Base {{ function go() {{\n"
        "foreach ($this->vs() as $v) {{ /** @var Valve $v */ $v->start(); }} }} }}\n"
    )
    assert _starts("", app=app) == [4]
