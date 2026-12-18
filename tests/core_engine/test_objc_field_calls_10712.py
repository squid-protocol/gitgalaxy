"""#10712: in Objective-C, `o.f(` / `o->f(` outside a message send calls what a struct field holds, never the
C function named `f`. A direct call and a message send of the same name keep their edges."""

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

NAMESAKE = "void assist(void) {\n}\n"


def _sites(body: str):
    code = "@implementation App\n- (void)run {\n" + body + "}\n@end\n"
    parsed = [
        {
            "path": path,
            "lang_id": "objective-c",
            "functions": StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS).splice(text, "")["functions"],
            "classes": [],
        }
        for path, text in (("App.m", code), ("util.m", NAMESAKE))
    ]
    sites, _ = resolve_calls(parsed, [])
    return [s for s in sites if s["src_name"] == "run" and s["callee"] == "assist"]


@pytest.mark.parametrize("body", ["struct ops o;\no.assist();\n", "struct ops *o = 0;\no->assist();\n"])
def test_a_struct_field_call_draws_no_edge(body):
    assert all(s.get("step") in (None, "none") or not s.get("dst_path") for s in _sites(body))


def test_a_direct_call_keeps_its_edge():
    (site,) = _sites("assist();\n")
    assert site.get("dst_path") == "util.m"
