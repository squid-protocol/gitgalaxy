"""#11127: the class of a Swift receiver, from the declarations a unit and its type body write."""

import pytest

from gitgalaxy.core.receiver_types import swift_member_field_types, swift_receiver_types


@pytest.mark.parametrize(
    "unit,expected",
    [
        ("func go(m: Motor) { m.run() }", "Motor"),
        ("func go(with m: inout Motor?) { m.run() }", "Motor"),
        ("func go(_ m: @escaping Motor) { m.run() }", "Motor"),
        ("func go() { let m: Motor! = nil }", "Motor"),
        ("func go() { let m = Motor() }", "Motor"),
        ("func go() { var m = Motor.init(a: f(1)) }", "Motor"),
        ("func go() { let m = Box<Int>() }", "Box"),
        # bound with no readable class: "" hides a property of the same name
        ("func go() { let m = make() }", ""),
        ("func go() { let m = Motor().spare }", ""),
        ("func go() { let m = Motor() ?? other }", ""),
        ("func go(m: [Motor]) { m.run() }", ""),
        ("func go(m: Outer.Inner) { m.run() }", ""),
        ("func go(m: (Int) -> Motor) { m.run() }", ""),
        ("func go() { items.forEach { m in m.run() } }", ""),
        ("func go() { for m in items { m.run() } }", ""),
        ("func go(m: Motor) { if let m = other { m.run() } }", ""),
        # not bound here: left to the resolver, which reads the property
        ("func go() { m.run() }", None),
        ("func go() { guard let m else { return } }", None),
        ("func go() { if let m = m { m.run() } }", None),
        ("func go() { guard let m = self.m else { return } }", None),
        ("func go() { build(m: Motor()) }", None),
    ],
)
def test_unit_declarations(unit, expected):
    assert swift_receiver_types(unit, {"m"}).get("m") == expected


def test_member_properties_only():
    body = """Main: Base {
    weak var h: Motor?
    private let built = Engine()
    var computed: Gear { let inner = Other(); return inner }
    var list: [Motor] = []
    func go(p: Motor) { let local = Motor() }
    class Nested { let deep: Motor }
}"""
    assert swift_member_field_types(body) == {"h": "Motor", "built": "Engine", "computed": "Gear"}
