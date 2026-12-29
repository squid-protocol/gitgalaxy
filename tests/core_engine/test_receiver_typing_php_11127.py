"""#11127: PHP receivers typed from parameters, `new`, `catch` and class properties."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.receiver_types import index_php_file, php_receiver_types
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
    ],
)
def test_php_scans_are_linear(make):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extraction" / "languages"))
    from linear_assert import assert_linear

    def scan(n):
        text = make(n)
        php_receiver_types(text, {"a"}, index_php_file(text), 0)

    assert_linear(scan, 6000, 12000)
