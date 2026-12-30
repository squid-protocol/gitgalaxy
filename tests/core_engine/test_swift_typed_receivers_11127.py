"""#11127: the class of a Swift receiver, from the declarations a unit and its type body write."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.receiver_types import (
    swift_member_field_types,
    swift_receiver_types,
    swift_type_names,
    swift_type_parameters,
)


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
        ("func go(m: [Motor]) { m.run() }", "Array"),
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
    assert swift_member_field_types(body) == {"h": "Motor", "built": "Engine", "computed": "Gear", "list": "Array"}


def test_collections_self_copies_and_generics():
    body = "func run<T: Sink>(xs: [Int], d: [String: Int], t: T) {\n    var copy = self\n    let n = [1, 2]\n    let f = [1, 2].first\n}"
    assert swift_receiver_types(body, ["xs", "d", "t", "copy", "n", "f"]) == {
        "xs": "Array",
        "d": "Array",
        "t": "",
        "copy": "Self",
        "n": "Array",
        "f": "",
    }


def test_a_type_parameter_types_no_field():
    body = "Pump<Store: Sink> {\n    var store: Store\n    var log: Journal\n}"
    assert swift_type_parameters(body) == {"Store"}
    assert swift_member_field_types(body) == {"log": "Journal"}


def test_type_names_by_enclosing_type():
    code = """typealias Drive = Outer.Motor?
typealias Table = [String: Motor]
typealias Done = (Int) -> Motor
class Box<Store: Sink> {
    typealias Part = Motor
    class func make() { let s = "}" }
    struct Lid { typealias Hinge = Pin }
}
protocol Sink { associatedtype Item }
extension Dictionary { }
"""
    assert swift_type_names(code) == {
        ("", "Drive"): "Outer.Motor",
        ("Box", "Store"): "",
        ("Box", "Part"): "Motor",
        ("Lid", "Store"): "",
        ("Lid", "Part"): "Motor",
        ("Lid", "Hinge"): "Pin",
        ("Sink", "Item"): "",
        ("Dictionary", "Key"): "",
        ("Dictionary", "Value"): "",
    }


def test_a_generic_qualifier_is_no_type_name():
    assert swift_receiver_types("func run<T: Sink>(t: T) { T.make() }", ["T"]) == {"T": ""}


@pytest.mark.parametrize(
    "piece",
    [
        "typealias A = B.",
        "class A<B, ",
        "extension A.",
        'let s = "\\',
        "typealias A<B> = C<D> ",
    ],
)
def test_type_names_scale_linearly(piece):
    assert_scales_linearly(lambda n: swift_type_names(piece * (n // len(piece))), 200_000, 800_000, what=piece)
