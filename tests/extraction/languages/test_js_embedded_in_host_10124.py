"""#10124 [c:4d8a10e2]: JavaScript in a `<script>` block of a host file (html) is read with JS call rules, as in a
`.js` file. The scan keyed JS-only forms (template holes, tagged templates, JSX tags, keyword-named members, `$`,
the module unit, the recursion rule) on the host's language, so the block lost them."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

BODIES = [
    "return `x ${hole(1)}`;",
    "run?.();",
    "tag`x`;",
    "return <Foo />;",
    "m.return`y`;",
    "$`cmd`;",
    "helper(1); helper(2);",
    "use();",  # the unit's own name: recursion, dropped as in a .js file
]
MODULE = "const Foo = () => 1;\nboot();\n"


def _units(code: str, lang: str) -> dict[str, list[str]]:
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: sorted(f["calls_out_to"]) for f in functions}


def _js(body: str) -> str:
    return f"function use() {{\n  {body}\n}}\n{MODULE}"


def _html(body: str) -> str:
    return f"<html>\n<body>\n<script>\n{_js(body)}</script>\n</body>\n</html>\n"


@pytest.mark.parametrize("body", BODIES)
def test_embedded_script_calls_match_a_js_file(body):
    want = _units(_js(body), "javascript")
    got = _units(_html(body), "html")
    assert got["use"] == want["use"]
    assert got.get("__global_context__") == want.get("__global_context__")


def test_the_forms_are_read_at_all():
    got = _units(_html(BODIES[0]), "html")
    assert got["use"] == ["hole"]
    assert "Foo" in _units(_html("return <Foo />;"), "html")["use"]
    assert "boot" in _units(_html("x();"), "html").get("__global_context__", [])


@pytest.mark.parametrize(
    "text",
    [
        "<p>function use() { tag`x`; }</p>\n",
    ],
)
def test_script_text_outside_a_script_block_is_no_call(text):
    assert all("tag" not in calls for calls in _units(text, "html").values())


def test_a_style_block_next_to_a_script_keeps_css_rules():
    code = "<style>\na { color: red; }\n</style>\n" + _html("run?.();")
    assert _units(code, "html")["use"] == ["run"]
