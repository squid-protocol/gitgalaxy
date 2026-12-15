"""#10706: an Objective-C `@interface` / `@protocol` method declaration (`- (void)m;`) runs no code, so it is a
`signature` (#3757) and no send lands on it: the edge reaches the `@implementation` body in the .m, not the header line."""

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

LANG = "objective-c"
HEADER = "@interface Helper : NSObject\n- (void)assist;\n+ (Helper *)make:(int)n;\n@end\n"
IMPL = '#import "Helper.h"\n@implementation Helper\n- (void)assist {\n    return;\n}\n@end\n'
CALLER = '#import "Helper.h"\n@implementation App\n- (void)run {\n    Helper *h = nil;\n    [h assist];\n}\n@end\n'


def _parse(code: str) -> list[dict]:
    return StructuralExtractor(LANG, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]


def test_header_declarations_are_signatures():
    shapes = {f["name"]: f.get("def_shape") for f in _parse(HEADER)}
    assert shapes and set(shapes.values()) == {"signature"}


def test_an_implementation_body_is_not_a_signature():
    funcs = _parse(IMPL)
    assert [f["name"] for f in funcs] and all(f.get("def_shape") != "signature" for f in funcs)


def test_a_send_lands_on_the_implementation_not_the_header():
    files = {"Helper.h": HEADER, "Helper.m": IMPL, "App.m": CALLER}
    parsed = [{"path": p, "lang_id": LANG, "functions": _parse(c), "classes": []} for p, c in files.items()]
    edges = [(p, "Helper.h") for p in ("App.m", "Helper.m")]
    sites, _ = resolve_calls(parsed, [{"src": s, "dst": d, "edge_kind": "import"} for s, d in edges])
    hits = {s["dst_path"] for s in sites if s["callee"] == "assist" and s["src_path"] == "App.m"} if sites else set()
    assert hits == {"Helper.m"}
