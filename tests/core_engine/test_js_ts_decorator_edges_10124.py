"""#10124 (CALL-TS-013 / 014): a JS/TS member decorator draws a `decorator` edge from the member it decorates."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGS = ("javascript", "typescript")


def _decorators(code: str, lang: str) -> dict:
    path = "app.ts" if lang == "typescript" else "app.js"
    result = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, path)
    return {f["name"]: f["decorated_by_qualifiers"] for f in result["functions"] if f.get("decorated_by")}


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("class A {\n  @tag\n  main() {}\n}\n", {"main": {"tag": [""]}}),
        ("class A {\n  @tag('a')\n  main() {}\n}\n", {"main": {"tag": [""]}}),
        ("class A {\n  @ns.deep.tag\n  main() {}\n}\n", {"main": {"tag": ["ns.deep"]}}),
        ("class A {\n  @ns.tag(1)\n  main() {}\n}\n", {"main": {"tag": ["ns"]}}),
        ("class A {\n  @a\n  @b(1)\n  main() {}\n}\n", {"main": {"a": [""], "b": [""]}}),
        (
            "class A {\n  @tag({\n    s: ')',\n    t: f(1),\n  })\n  // note\n  /* more */\n\n  main() {}\n}\n",
            {"main": {"tag": [""]}},
        ),
        ("class A {\n  @memo\n  get value() { return 1 }\n}\n", {"value": {"memo": [""]}}),
        (
            "class A {\n  @a\n  one() {}\n  two() {}\n  @b\n  three() {}\n}\n",
            {"one": {"a": [""]}, "three": {"b": [""]}},
        ),
    ],
)
def test_a_member_decorator_is_recorded(lang, code, expected):
    assert _decorators(code, lang) == expected


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    "code",
    [
        "class A {\n  s = '@tag';\n  main() {}\n}\n",
        "class A {\n  // @tag\n  main() {}\n}\n",
        "class A {\n  /*\n   * @tag\n   */\n  main() {}\n}\n",
        # the decorator belongs to the property above, not to the method
        "class A {\n  @Input() name;\n  main() {}\n}\n",
        "class A {\n  @Input()\n  name;\n  main() {}\n}\n",
        "class A {\n  @dec() name\n  main() {}\n}\n",
        # a class decorator is not its first method's
        "@sealed\nclass A {\n  main() {}\n}\n",
        "const to = user@host\nfunction main() {}\n",
    ],
)
def test_what_does_not_decorate_the_member(lang, code):
    assert _decorators(code, lang) == {}
