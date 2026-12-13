"""#9327: a C/C++ unit written `MACRO(arg) {` whose `#define` pastes `arg` into the symbol (`TEST_IMPL(kill)` defines
`run_test_kill`) is named for `arg` but is no by-name call target: libc's `kill(...)` is not a call of it, and a
same-named static helper it calls is not recursion. A define that does not paste leaves the unit callable."""

import pytest

from gitgalaxy.core.call_resolver import C_MACRO_NAMED_SHAPE, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

PASTE = "#define TEST_IMPL(name) \\\n  int run_test_##name(void); \\\n  int run_test_##name(void)\n"
PASTE_TWICE = (
    "#define TEST_FS_IMPL(name) \\\n  int run_test_##name(void); \\\n"
    "  int run_test_##name##_iouring(void) { return 0; } \\\n  int run_test_##name(void)\n"
)
PLAIN = "#define DEFINE_FN(name) \\\n  int name(void)\n"
BODY = "TEST_IMPL(kill) {\n  return kill(1, 2);\n}\n"


def _units(lang: str, code: str) -> dict[str, dict]:
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {f["name"]: f for f in parsed["functions"]}


def _sites(lang: str, files: dict[str, str]):
    parsed_files = []
    for path, code in files.items():
        parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
        parsed_files.append({"path": path, "lang_id": lang, "functions": parsed["functions"], "classes": []})
    sites, _ = resolve_calls(parsed_files, [])
    return {(s["src_name"], s["callee"]): (s["step"], s["dst_path"]) for s in sites}


@pytest.mark.parametrize("lang", ["c", "cpp"])
def test_a_pasting_macro_marks_the_unit(lang):
    assert _units(lang, PASTE + BODY)["kill"].get("def_shape") == C_MACRO_NAMED_SHAPE


def test_a_macro_with_a_nested_generated_function_marks_the_unit():
    assert _units("c", PASTE_TWICE + "TEST_FS_IMPL(sync) {\n  return 0;\n}\n")["sync"].get("def_shape") == (
        C_MACRO_NAMED_SHAPE
    )


def test_a_macro_that_does_not_paste_leaves_the_unit_callable():
    unit = _units("c", PLAIN + "DEFINE_FN(helper) {\n  return 0;\n}\n")["helper"]
    assert unit.get("def_shape") != C_MACRO_NAMED_SHAPE


def test_a_plain_function_is_not_marked():
    assert _units("c", PASTE + "int kill(int a) {\n  return a;\n}\n")["kill"].get("def_shape") != C_MACRO_NAMED_SHAPE


def test_a_libc_call_does_not_land_on_the_macro_named_unit():
    files = {
        "test-spawn.c": PASTE + BODY,
        "runner.c": "int process_wait(int pid) {\n  return kill(pid, 15);\n}\n",
    }
    sites = _sites("c", files)
    assert sites[("process_wait", "kill")][0] == "none"


def test_the_macro_named_unit_still_calls_out():
    files = {"a.c": PASTE + "TEST_IMPL(x) {\n  return util(1);\n}\n", "b.c": "int util(int a) {\n  return a;\n}\n"}
    assert _sites("c", files)[("x", "util")] == ("unique", "b.c")


def _fn(name, shape=None, calls=(), start=1):
    fn = {"name": name, "calls_out_to": list(calls), "start_line": start, "end_line": start + 2}
    if shape:
        fn["def_shape"] = shape
    return fn


def _hand_sites(functions):
    parsed = [{"path": "t.c", "lang_id": "c", "functions": functions, "classes": []}]
    sites, _ = resolve_calls(parsed, [])
    return {(s["src_name"], s["callee"]): (s["step"], s["dst_path"]) for s in sites}


def test_a_static_helper_of_the_units_own_name_is_the_target_not_the_macro_unit():
    # `TEST_IMPL(fs_sync) { fs_sync(1); }` beside `static int fs_sync(...)`: the call is the helper's, not recursion.
    helper = _fn("fs_sync", "static", start=1)
    unit = _fn("fs_sync", C_MACRO_NAMED_SHAPE, calls=["fs_sync"], start=10)
    step, dst = _hand_sites([helper, unit])[("fs_sync", "fs_sync")]
    assert step != "none" and dst == "t.c"


def test_a_macro_unit_alone_is_no_target_of_its_own_name():
    unit = _fn("kill", C_MACRO_NAMED_SHAPE, calls=["kill"])
    assert _hand_sites([unit])[("kill", "kill")][0] == "none"
