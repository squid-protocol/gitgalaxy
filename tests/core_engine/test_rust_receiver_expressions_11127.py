"""#11127: a Rust receiver written as an expression, a collection element or a primitive."""

import pytest

from gitgalaxy.core.receiver_types import receiver_types, rust_receiver
from gitgalaxy.core.return_types import extract_return_type


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("(*pump).run();", "pump"),
        ("(&pump).run();", "pump"),
        ("(&mut *pump).run();", "pump"),
        ("let x = (*pump).run();", "pump"),
        ("return (*pump).run();", "pump"),
        ("f(*pump).run();", None),
        ("(*self).run();", "self"),
        ("(**self).run();", None),
        ('"a".run();', "str"),
        ('r"a"\n    .run();', "str"),
        ('b"a".run();', None),
        ("pumps[0].run();", "pumps[]"),
        ("pumps[1..].run();", None),
        ("others[0].run();", None),
        ("make().run();", None),
    ],
)
def test_rust_receiver(text, expected):
    unit = "fn go(pumps: &[Pump]) {\n    " + text
    assert rust_receiver(unit, unit.rindex("run"), unit) == expected


@pytest.mark.parametrize(
    "unit",
    [
        "fn go(pumps: &[Pump]) { for m in pumps { m.run(); } }",
        "fn go(pumps: Vec<Pump>) { for m in &pumps { m.run(); } }",
        "fn go(pumps: &[Pump]) { pumps.iter().for_each(|m| m.run()); }",
        "fn go(all: &[Motor]) { all.iter().for_each(|m: &Pump| m.run()); }",
    ],
)
def test_loop_and_closure_variables_take_the_element_type(unit):
    assert receiver_types("rust", unit, ["m"], None).get("m") == "Pump"


def test_rebound_collection_has_no_element_type():
    unit = "fn go(pumps: &[Pump]) { let pumps = other(); pumps[0].run(); }"
    assert rust_receiver(unit, unit.rindex("run"), unit) is None


@pytest.mark.parametrize(("decl", "name", "kind"), [("s: &str", "s", "str"), ("n: u32", "n", "u32")])
def test_primitive_parameters_are_typed(decl, name, kind):
    assert receiver_types("rust", f"fn go({decl}) {{}}", [name], None).get(name) == kind


def test_self_return_type_names_the_impl():
    head = "pub fn new() -> Self {"
    assert extract_return_type("rust", head, "Pump") == "Pump"
    assert extract_return_type("rust", head) == "Self"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("self.pumps[0].run();", "self.pumps[]"),
        ("self.others[0].run();", None),
        ("pumps.first().unwrap().run();", "pumps[]"),
        ('pumps.get(1).expect("one").run();', "pumps[]"),
        ("pumps.iter().next()?.run();", "pumps[]"),
        ("by_id.get(&1).unwrap().run();", "by_id{}"),
        ("self.pumps.last().unwrap().run();", "self.pumps[]"),
        ("pumps.get(1..).unwrap().run();", None),  # a slice, not an element
        ("others.first().unwrap().run();", None),
        ("pumps.first().run();", None),  # the method is the `Option`'s
    ],
)
def test_element_of_a_collection(body, expected):
    unit = "fn go(pumps: &[Pump], by_id: HashMap<u32, Pump>) {\n    " + body
    fields = {"pumps[]": "Pump"}
    assert rust_receiver(unit, unit.rindex("run"), unit, fields) == expected


@pytest.mark.parametrize(
    "unit",
    [
        "fn go() { let all = vec![Pump, Pump]; for m in &all { m.run(); } }",
        "fn go() { let all = [Pump::new(); 3]; for m in all.iter().skip(1) { m.run(); } }",
        "fn go(all: Vec<Pump>) { for (i, m) in all.iter().enumerate() { m.run(); } }",
        "fn go(all: Vec<Pump>) { all.iter().rev().for_each(|m| m.run()); }",
        "fn go(all: BTreeMap<u32, Pump>) { for m in all.values() { m.run(); } }",
        "fn go(all: Vec<Pump>) { let m = all.first().unwrap(); m.run(); }",
    ],
)
def test_more_bindings_take_the_element_type(unit):
    assert receiver_types("rust", unit, ["m"], None).get("m") == "Pump"


@pytest.mark.parametrize(
    "unit",
    [
        # the index of an `enumerate()`, not the element
        "fn go(all: Vec<Pump>) { for (m, p) in all.iter().enumerate() { m.run(); } }",
        # `.iter()` of a map gives pairs
        "fn go(all: HashMap<u32, Pump>) { for m in all.iter() { m.run(); } }",
        "fn go() { let all = vec![Some(1)]; for m in &all { m.run(); } }",
    ],
)
def test_bindings_that_are_not_an_element(unit):
    assert not receiver_types("rust", unit, ["m"], None).get("m")
