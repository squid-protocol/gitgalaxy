"""#9327: a C declaration-wrapper macro (`#define EXPORT(d) [attrs] static d`) takes a whole declaration, so
`EXPORT(void init(struct s* p)) {` defines `init`. The detector reads the inner declarator as the unit head."""

from gitgalaxy.core import detector as det
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

PLAIN = "#define EXPORT(declaration) static declaration\n"
ATTR = "#define EXPORT(declaration) __attribute__((unused)) static declaration\n"
BODY = "EXPORT(void heap_init(struct heap* heap)) {\n  heap->min = 0;\n}\n"
PLAIN_FN = "static void heap_swap(int a, int b) {\n  a = b;\n}\n"


def _names(code: str) -> list[str]:
    detector = det.StructuralExtractor(lang_id="c", language_definitions=LANGUAGE_DEFINITIONS)
    rules = LANGUAGE_DEFINITIONS["c"]["rules"]
    satellites, _ = detector._slice_by_braces(code=code, lang_id="c", rules=rules, offset=0, spatial_map={})
    return [s["name"] if isinstance(s, dict) else s.name for s in satellites]


def test_wrapper_shapes_are_recognised():
    assert det.c_declaration_wrapper_macros(PLAIN) == {"EXPORT"}
    assert det.c_declaration_wrapper_macros(ATTR) == {"EXPORT"}
    ladder = "#if defined(__GNUC__)\n" + ATTR + "#else\n" + PLAIN + "#endif\n"
    assert det.c_declaration_wrapper_macros(ladder) == {"EXPORT"}


def test_non_wrapper_defines_are_not_listed():
    for define in (
        "#define F(a) do { a; } while (0)\n",
        "#define F(a) ((a) > 0)\n",
        "#define F(a, b) static a b\n",
        "#define F(a) static int fixed(a)\n",
    ):
        assert det.c_declaration_wrapper_macros(define) == frozenset()
    mixed = PLAIN + "#define EXPORT(declaration) do { declaration; } while (0)\n"
    assert det.c_declaration_wrapper_macros(mixed) == frozenset()


def test_static_wrapper_names_the_inner_function():
    assert _names(PLAIN + BODY + PLAIN_FN) == ["heap_init", "heap_swap"]


def test_attribute_wrapper_and_ladder_name_the_inner_function():
    ladder = "#if defined(__GNUC__)\n" + ATTR + "#else\n" + PLAIN + "#endif\n"
    assert "heap_init" in _names(ladder + BODY)


def test_nested_parens_in_arguments_are_balanced():
    code = PLAIN + "EXPORT(int (*pick(int (*cb)(int), int n))(int)) {\n  return cb;\n}\n"
    assert "EXPORT" not in _names(code)


def test_a_macro_that_is_not_a_wrapper_is_left_alone():
    code = "#define FOO(x) do { x; } while (0)\nFOO(void heap_init(struct heap* heap)) {\n  a();\n}\n"
    assert "heap_init" not in _names(code)


def test_a_use_in_a_comment_or_string_is_not_a_function():
    code = PLAIN + '/* EXPORT(void ghost(int a)) { */\nconst char *s = "EXPORT(void ghost2(int a)) {";\n' + PLAIN_FN
    assert _names(code) == ["heap_swap"]


def test_unwrap_keeps_length_and_lines():
    code = PLAIN + BODY
    out = det.c_unwrap_declaration_macros(code, frozenset({"EXPORT"}))
    assert len(out) == len(code) and out.count("\n") == code.count("\n")
    assert "void heap_init(struct heap* heap)" in out
