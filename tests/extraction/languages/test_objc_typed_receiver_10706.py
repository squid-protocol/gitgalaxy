"""#10706 (CALL-OC-024): the class an Objective-C local or parameter is declared as types the send to it. The
end-to-end edges are the catalog cases CALL-OC-024 / 030..033 (`tests/graph_shapes/objective-c/catalog.toml`)."""

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.receiver_types import objc_receiver_types
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _types(text: str, *names: str) -> dict[str, str]:
    return objc_receiver_types(text, set(names))


def test_a_typed_local():
    assert _types("Helper *h = nil;\n[h assist];", "h") == {"h": "Helper"}


def test_a_typed_parameter():
    assert _types("- (void)run:(Helper *)h {\n[h assist];\n}", "h") == {"h": "Helper"}


def test_qualifiers_between_star_and_name():
    assert _types("Helper * __weak h = nil;", "h") == {"h": "Helper"}


def test_id_binds_no_class():
    assert _types("id h = nil;", "h") == {"h": ""}


def test_two_types_bind_no_class():
    assert _types("Helper *h = nil;\nOther *h = nil;", "h") == {"h": ""}


def test_only_wanted_names_are_typed():
    assert _types("Helper *h = nil;\nOther *o = nil;", "h") == {"h": "Helper"}


def test_the_detector_records_the_type_on_the_unit():
    code = "@implementation App\n- (void)run {\n    Helper *h = nil;\n    [h assist];\n}\n@end\n"
    funcs = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    assert {f["name"]: f.get("calls_out_receiver_types") for f in funcs}["run"] == {"h": "Helper"}
