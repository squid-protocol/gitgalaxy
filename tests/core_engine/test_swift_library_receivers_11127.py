"""#11127: what a Swift receiver's text says about a library type, and which repo method it may reach."""

from gitgalaxy.core.receiver_types import swift_member_field_types, swift_receiver_types, swift_type_parameters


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
