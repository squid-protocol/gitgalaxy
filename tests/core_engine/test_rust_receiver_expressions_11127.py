"""#11127: a Rust receiver written as an expression, a collection element or a primitive."""

import pytest

from gitgalaxy.core.detector import rust_trait_impls
from gitgalaxy.core.receiver_types import file_field_types, receiver_types, rust_receiver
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


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("if let Some(m) = pumps.first() { m.run(); }", "Pump"),
        ("while let Some(mut m) = pumps.pop() { m.run(); }", "Pump"),
        ("if let Some(m) = pumps.iter().find(|x| x.ok()) { m.run(); }", "Pump"),
        ("match pumps.first() { Some(m) => m.run(), None => {} }", "Pump"),
        ("match pumps.first() { None => {} Some(m) => m.run() }", "Pump"),
        ("for (_k, m) in &by_id { m.run(); }", "Pump"),
        ("let mut v = Vec::new(); v.push(Pump::new()); for m in v { m.run(); }", "Pump"),
        ("let mut v = vec![]; v.push(Pump {}); for m in &v { m.run(); }", "Pump"),
        ("let v = Vec::<Pump>::new(); for m in v { m.run(); }", "Pump"),
        # the same name bound a second way has no one type
        ("if let Some(m) = pumps.first() {} if let Some(m) = other() { m.run(); }", None),
        ("if let Some(m) = pumps.first() {} match other() { Some(m) => m.run(), None => {} }", None),
        # what the chain returns is not the element
        ("if let Some(m) = pumps.first().map(wrap) { m.run(); }", None),
        # an arm of an inner `match` is not an arm of the outer one
        ("match pumps.first() { x => match x.get() { Some(m) => m.run(), None => {} } }", None),
        # what goes in is not said
        ("let mut v = Vec::new(); v.push(make()); for m in v { m.run(); }", None),
        ("let mut v = Vec::new(); v.push(Pump::new().motor()); for m in v { m.run(); }", None),
        ("let mut v = Vec::new(); v.push(Msg::Pump(1)); for m in v { m.run(); }", None),
        ("let mut v = Vec::new(); v.push(Box::new(Pump)); for m in v { m.run(); }", None),
        ("let mut v = Vec::new(); v.push(Pump); v.push(Motor); for m in v { m.run(); }", None),
    ],
)
def test_names_bound_from_a_collection(body, expected):
    unit = "fn go(pumps: &[Pump], by_id: HashMap<u32, Pump>) {\n    " + body
    assert (receiver_types("rust", unit, ["m"], None).get("m") or None) == expected  # "" = bound, type unknown


_OPTION_FIELDS = file_field_types(
    "rust", "struct S { pump: Option<Pump>, boxed: Option<Box<dyn Runner>>, pumps: Vec<Pump> }"
)


@pytest.mark.parametrize(
    ("unit", "cls"),
    [
        ("fn go(&self) { if let Some(p) = &self.pump { p.run(); } }", "Pump"),
        ("fn go(&mut self) { while let Some(p) = self.boxed.as_mut() { p.run(); } }", "Runner"),
        ("fn go(&self) { match &self.pump { Some(p) => p.run(), None => {} } }", "Pump"),
        ("fn go(o: Option<Pump>) { let Some(p) = o else { return }; p.run(); }", "Pump"),
        ("fn go(p: Option<&Pump>) { if let Some(p) = p { p.run(); } }", "Pump"),
        ("fn go(p: Option<Pump>) { let p = p.unwrap(); p.run(); }", "Pump"),
        ("fn go(&self) { let p = self.pump.as_ref().unwrap(); p.run(); }", "Pump"),
        ("fn go(&self) { self.pump.as_ref().map(|p| p.run()); }", "Pump"),
        # the name is also used as the `Option`: one class per name, so none
        ("fn go(p: Option<Pump>) { p.is_some(); if let Some(p) = p { p.run(); } }", None),
        # rebound to another value before the pattern
        ("fn go(o: Option<Pump>, q: Other) { let o = q; if let Some(p) = o { p.run(); } }", None),
        ("fn go(o: Holder<Pump>) { if let Some(p) = o { p.run(); } }", None),
    ],
)
def test_option_bindings_take_the_value_inside(unit, cls):
    assert receiver_types("rust", unit, ["p"], _OPTION_FIELDS).get("p") == cls or (
        cls is None and not receiver_types("rust", unit, ["p"], _OPTION_FIELDS).get("p")
    )


@pytest.mark.parametrize(
    "unit",
    ["fn go(&self) { self.pump.as_ref().unwrap().run(); }", "fn go(o: Option<Pump>) { o?.run(); }"],
)
def test_unwrapped_option_receiver(unit):
    receiver = rust_receiver(unit, unit.index("run"), unit, _OPTION_FIELDS)
    assert receiver_types("rust", unit, [receiver], _OPTION_FIELDS) == {receiver: "Pump"}


@pytest.mark.parametrize(
    "unit",
    [
        "fn go() { let mut xs = Vec::new(); xs.extend(vec![Pump::new()]); for p in &xs { p.run(); } }",
        "fn go(ys: &[Pump]) { let mut xs = Vec::new(); xs.extend(ys.iter().cloned()); for p in &xs { p.run(); } }",
        "fn go(ys: &mut Vec<Pump>) { let mut xs = vec![]; xs.append(ys); for p in &xs { p.run(); } }",
        "fn go(&self) { let mut xs = Vec::new(); xs.extend_from_slice(&self.pumps); for p in xs { p.run(); } }",
        "fn go(ys: &[Pump]) { let xs: Vec<_> = ys.iter().filter(|y| y.ok()).collect(); for p in xs { p.run(); } }",
        "fn go(&self) { let xs = self.pumps.clone().into_iter().collect::<Vec<_>>(); for p in xs { p.run(); } }",
        "fn go() { let xs: Vec<_> = (0..3).map(|i| Pump::new(i)).collect(); for p in xs { p.run(); } }",
    ],
)
def test_collections_filled_from_another(unit):
    assert receiver_types("rust", unit, ["p"], _OPTION_FIELDS).get("p") == "Pump"


@pytest.mark.parametrize(
    "unit",
    [
        "fn go() { let xs: Vec<_> = (0..3).map(|i| Pump::new(i).motor()).collect(); for p in xs { p.run(); } }",
        "fn go(ys: &[Pump]) { let xs: Vec<_> = ys.iter().map(|y| y.motor()).collect(); for p in xs { p.run(); } }",
        "fn go(ys: &[Pump]) { let mut xs = Vec::new(); xs.extend(ys.iter().map(f)); for p in xs { p.run(); } }",
    ],
)
def test_mapped_collections_have_no_element_type(unit):
    assert not receiver_types("rust", unit, ["p"], _OPTION_FIELDS).get("p")


_PAYLOAD_FIELDS = file_field_types(
    "rust",
    "struct S { last: Result<Pump, Fault>, pumps: Option<Vec<Pump>> }\n"
    "enum Msg { Start(Pump), Wrap(Box<Valve>), Stop, Two(Pump, Valve) }\n"
    "enum Other { Wrap(Motor) }\n",
)


@pytest.mark.parametrize(
    ("unit", "cls"),
    [
        ("fn go(r: Result<Pump, Fault>) { if let Ok(x) = r { x.run(); } }", "Pump"),
        ("fn go(r: io::Result<Pump>) { let Ok(x) = r else { return }; x.run(); }", "Pump"),
        ("fn go(r: Result<Pump, Fault>) { let r = r?; let x = r; if let Ok(y) = x {} }", ""),
        ("fn go(r: Result<Pump, Fault>) { if let Err(x) = r { x.run(); } }", "Fault"),
        ("fn go(&self) { match &self.last { Ok(_) => {} Err(x) => x.run() } }", "Fault"),
        ("fn go(&self) { match self.last.as_ref() { Ok(x) => x.run(), Err(_) => {} } }", "Pump"),
        ("fn go(m: Msg) { match m { Msg::Start(x) => x.run(), _ => {} } }", "Pump"),
        ("fn go(m: Msg) { if let Msg::Wrap(x) = m { x.run(); } }", "Valve"),
        ("fn go(m: Option<Msg>) { if let Some(Msg::Start(x)) = m { x.run(); } }", "Pump"),
        ("fn go(&self) { match self { Self::Start(x) => x.run(), _ => {} } }", "Pump"),
        # two enums of the file disagree about `Self::Wrap`
        ("fn go(&self) { match self { Self::Wrap(x) => x.run(), _ => {} } }", ""),
        # another file's variant binds the same name: not scope-aware, so no class
        ("fn go(m: Msg) { match m { Msg::Start(x) => x.run(), Far::Away(x) => x.run() } }", ""),
        ("fn go(r: Result<(), Fault>) { if let Ok(x) = r { x.run(); } }", ""),
    ],
)
def test_result_and_variant_payload_bindings(unit, cls):
    assert receiver_types("rust", unit, ["x"], _PAYLOAD_FIELDS).get("x", "") == cls


@pytest.mark.parametrize(
    "unit",
    [
        "fn go(&self) { if let Some(v) = &self.pumps { for x in v { x.run(); } } }",
        "fn go(&self) { let v = self.pumps.as_ref().unwrap(); for x in v.iter() { x.run(); } }",
        "fn go(v: Result<Vec<Pump>, Fault>) { if let Ok(v) = v { v.iter().for_each(|x| x.run()); } }",
        "fn go(v: Option<&[Pump]>) { match v { Some(w) => for x in w { x.run(); }, None => {} } }",
    ],
)
def test_elements_of_a_wrapped_collection(unit):
    assert receiver_types("rust", unit, ["x"], _PAYLOAD_FIELDS).get("x") == "Pump"


def test_error_type_after_a_generic_value_type():
    unit = "fn go(r: Result<Vec<Pump>, Fault>) { if let Err(x) = r { x.run(); } }"
    assert receiver_types("rust", unit, ["x"], _PAYLOAD_FIELDS).get("x") == "Fault"


_SHAPE_FIELDS = file_field_types(
    "rust",
    "struct Rig { pumps: Option<Vec<Pump>>, slots: Vec<Option<Pump>> }\n"
    "enum Job {\n"
    "    Pair(Pump, Motor),\n"
    "    Run { pump: Box<Pump>, n: u32 },\n"
    "    Many(HashMap<u8, Motor>, #[from] Pump),\n"
    "}\n",
)


@pytest.mark.parametrize(
    ("unit", "cls"),
    [
        ("fn go(j: Job) { match j { Job::Pair(x, _) => x.run(), _ => {} } }", "Pump"),
        ("fn go(j: Job) { match j { Job::Pair(_, x) => x.run(), _ => {} } }", "Motor"),
        # a position after `..` counts from the end: not read
        ("fn go(j: Job) { match j { Job::Pair(.., x) => x.run(), _ => {} } }", ""),
        ("fn go(j: Job) { if let Job::Run { pump: ref x, .. } = j { x.run(); } }", "Pump"),
        ("fn go(j: Job) { match j { Job::Run { n, pump: x } => x.run(), _ => {} } }", "Pump"),
        ("fn go(j: Job) { match j { Job::Many(_, x) => x.run(), _ => {} } }", "Pump"),
    ],
)
def test_struct_and_multi_value_variant_payloads(unit, cls):
    assert receiver_types("rust", unit, ["x"], _SHAPE_FIELDS).get("x", "") == cls


@pytest.mark.parametrize(
    "unit",
    [
        "fn go(&self) { for x in self.pumps.iter().flatten() { x.run(); } }",
        "fn go(&self) { self.pumps.as_ref().into_iter().flatten().for_each(|x| x.run()); }",
        "fn go(&self) { for x in self.pumps.as_ref().unwrap() { x.run(); } }",
        "fn go(&self) { for x in self.slots.iter().flatten() { x.run(); } }",
        "fn go(v: Vec<Option<Pump>>) { for x in v.iter().flatten() { x.run(); } }",
        "fn go(v: Option<Vec<Pump>>) { for x in v.unwrap().iter() { x.run(); } }",
    ],
)
def test_elements_chained_off_a_wrapper(unit):
    assert receiver_types("rust", unit, ["x"], _SHAPE_FIELDS).get("x") == "Pump"


@pytest.mark.parametrize(
    "unit",
    [
        "fn go(&self) { self.pumps.as_ref().unwrap()[0].run(); }",
        "fn go(v: Option<Vec<Pump>>) { v?[0].run(); }",
        "fn go(v: Option<Vec<Pump>>) { v.as_ref().unwrap().first().unwrap().run(); }",
        "fn go(v: Vec<Option<Pump>>) { v.iter().flatten().next().unwrap().run(); }",
    ],
)
def test_access_chained_off_a_wrapper(unit):
    receiver = rust_receiver(unit, unit.rindex("run"), unit, _SHAPE_FIELDS)
    assert receiver_types("rust", unit, [receiver], _SHAPE_FIELDS).get(receiver) == "Pump"


def test_an_option_of_a_vec_is_not_indexed_without_unwrapping():
    unit = "fn go(v: Option<Vec<Pump>>) { v[0].run(); }"
    assert rust_receiver(unit, unit.rindex("run"), unit, _SHAPE_FIELDS) is None


_ERROR_FIELDS = file_field_types("rust", "struct Rig { last: Result<Pump, Fault>, map: Option<HashMap<u8, Pump>> }\n")


@pytest.mark.parametrize(
    "unit",
    [
        "fn go(&self) { for x in self.map.as_ref().unwrap().values() { x.run(); } }",
        "fn go(&self) { if let Some(m) = &self.map { for x in m.values() { x.run(); } } }",
        "fn go(m: Option<HashMap<u8, Pump>>) { m.unwrap().into_values().for_each(|x| x.run()); }",
    ],
)
def test_values_of_a_wrapped_map(unit):
    assert receiver_types("rust", unit, ["x"], _ERROR_FIELDS).get("x") == "Pump"


@pytest.mark.parametrize(
    ("unit", "cls"),
    [
        ("fn go(r: Result<Pump, Fault>) { r.map_err(|x| x.run()); }", "Fault"),
        ("fn go(&self) { self.last.as_ref().inspect_err(|x| x.run()); }", "Fault"),
        ("fn go(r: Result<Pump, Fault>) { r.map(|x| x.run()); }", "Pump"),
    ],
)
def test_error_closures(unit, cls):
    assert receiver_types("rust", unit, ["x"], _ERROR_FIELDS).get("x") == cls


def test_method_straight_off_unwrap_err():
    unit = "fn go(r: Result<Pump, Fault>) { r.unwrap_err().run(); }"
    receiver = rust_receiver(unit, unit.rindex("run"), unit, _ERROR_FIELDS)
    assert receiver_types("rust", unit, [receiver], _ERROR_FIELDS).get(receiver) == "Fault"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1u32.run();", "u32"),
        ("1_000_i64.run();", "i64"),
        ("1.0f32.run();", "f32"),
        ("0xffu8.run();", "u8"),
        ("(1u32).run();", "u32"),
        ("(true).run();", "bool"),
        ("(-1i64).run();", "i64"),
        ("f(1u32).run();", None),  # a call's arguments, not a parenthesised literal
        ("1.run();", None),  # no suffix: the type is inferred
        ("x1u32.run();", None),  # a name
        ("t.0.run();", None),  # a tuple field
    ],
)
def test_rust_literal_receiver(text, expected):
    unit = "fn go() {\n    " + text
    assert rust_receiver(unit, unit.rindex("run"), unit) == expected


def test_rust_trait_impls_includes_empty_bodies_and_blanket_impls():
    src = (
        "impl Go for Pump {}\nimpl<T> Named for T {}\nimpl<'a> Go for u32 {\n    fn run(&self) {}\n}\n"
        "impl std::fmt::Display for Pump {}\nimpl Pump {}\n"
    )
    assert sorted(rust_trait_impls(src)) == [("*", "Named"), ("Pump", "Go"), ("u32", "Go")]
