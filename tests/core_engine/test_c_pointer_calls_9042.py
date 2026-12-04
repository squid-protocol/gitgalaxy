"""#9042 (step S1): a bare C call through a variable the caller can see (parameter, local, file-scope
function-pointer variable) is never linked to the function that shares the variable's name. The call stays
recorded, resolved as external. A direct call of the same name keeps its edge."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.c_pointer_calls import (
    _FIRST_DECLARATOR,
    _OPENS_LIST,
    VARIABLE_QUALIFIER,
    mark_variable_calls,
)
from gitgalaxy.core.call_resolver import decode_qualifiers, encode_qualifiers, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# the unrelated, non-static namesake every shape below could be linked to
NAMESAKE = "void cb(int x) {\n  use(x);\n}\n"


def _units(code: str):
    return StructuralExtractor("c", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]


def _call(code: str, caller: str = "run"):
    parsed = [
        {"path": path, "lang_id": "c", "functions": _units(text), "classes": []}
        for path, text in (("caller.c", code), ("other.c", NAMESAKE))
    ]
    sites, _ = resolve_calls(parsed, [])
    (site,) = [s for s in sites if s["src_name"] == caller and s["callee"] == "cb"]
    return site


@pytest.mark.parametrize(
    "code",
    [
        "void run(void (*cb)(int), int x) {\n  cb(x);\n}\n",
        "void run(uv_close_cb cb, int x) {\n  cb(x);\n}\n",
        "void run(const struct op *h, cb_t *cb) {\n  cb(1);\n}\n",
        "void run(void (*cb[4])(int)) {\n  cb[0](1);\n  cb(1);\n}\n",
        "void run(cb_t cb[]) {\n  cb(1);\n}\n",
        "void run(a, cb)\n  int a;\n  void (*cb)();\n{\n  cb(a);\n}\n",
        "void run(a, cb)\n  int a;\n{\n  cb(a);\n}\n",
        "void run(int x) {\n  void (*cb)(int) = pick(x);\n  cb(x);\n}\n",
        "void run(int x) {\n  int (**cb)(int);\n  cb(x);\n}\n",
        "void run(int x) {\n  static void (*const cb[])(int) = { a, b };\n  cb(x);\n}\n",
        "void run(int x) {\n  uv_walk_cb cb;\n  cb = pick(x);\n  cb(x);\n}\n",
        "void run(int x) {\n  uv_walk_cb cb = pick(x);\n  cb(x);\n}\n",
        "void run(int x) {\n  cb_t *a = 0, *cb = 0;\n  cb(x);\n}\n",
        "void run(int x) {\n  struct op *cb;\n  cb(x);\n}\n",
        "void run(int n) {\n  for (cb_t cb = first(); n; n--) {\n    cb(n);\n  }\n}\n",
        "static void (*cb)(int);\nvoid run(int x) {\n  cb(x);\n}\n",
        "void run(int x) {\n  cb(x);\n}\nvoid (*cb)(int) = 0;\n",
        # libuv's `uv_walk` / `walk_cb` shape: a multi-line header and a typedef'd pointer
        (
            "void run(uv_loop_t* loop,\n             uv_walk_cb cb,\n             void* arg) {\n"
            "  while (next(loop)) {\n    cb(loop, arg);\n  }\n}\n"
        ),
    ],
)
def test_a_call_through_a_variable_is_not_linked(code):
    site = _call(code)
    assert (site["step"], site["resolution"], site["dst_path"]) == ("none", "external", None)
    assert site["qualifier"] == VARIABLE_QUALIFIER


@pytest.mark.parametrize(
    "code",
    [
        "void run(int x) {\n  cb(x);\n}\n",
        # the name is a variable of another function only
        "void other(cb_t cb) {\n  cb(1);\n}\nvoid run(int x) {\n  cb(x);\n}\n",
        "void other(void) {\n  cb_t cb = 0;\n  cb(1);\n}\nvoid run(int x) {\n  cb(x);\n}\n",
        "int run(int x) {\n  return cb(x);\n}\n",
        "int run(int x) {\n  if (x)\n    return 0;\n  else cb(x);\n  return 1;\n}\n",
        "void run(int a, int x) {\n  x = a * cb(x);\n}\n",
        "void run(int a) {\n  a = ready(), cb(a);\n}\n",
        # a block-scope prototype declares a function, not a variable
        "void run(int x) {\n  void cb(int);\n  cb(x);\n}\n",
        # passing the function, and a prototype's own parameter name, declare nothing here
        "void run(int x) {\n  set(x, cb);\n  cb(x);\n}\n",
        "void run(int x) {\n  void set(void (*cb)(int));\n  cb(x);\n}\n",
        "void set(void (*cb)(int));\nvoid run(int x) {\n  cb(x);\n}\n",
        # a struct member or a typedef of the name is no variable
        "struct ops {\n  void (*cb)(int);\n  cb_t cb;\n};\nvoid run(int x) {\n  cb(x);\n}\n",
        "typedef void (*cb)(int);\nvoid run(int x) {\n  cb(x);\n}\n",
        # comments, literals and directives are not declarations
        '#define DECL cb_t cb;\nvoid run(int x) {\n  /* cb_t cb; */\n  log("cb_t cb;"); // cb_t cb;\n  cb(x);\n}\n',
    ],
)
def test_a_direct_call_keeps_its_edge(code):
    site = _call(code)
    assert (site["step"], site["dst_path"]) == ("unique", "other.c")


def test_only_the_variable_call_changes():
    (unit,) = _units("void run(cb_t cb, int x) {\n  cb(x);\n  helper(x);\n  s->cb(x);\n}\n")
    assert unit["calls_out_qualifiers"]["helper"] == [""]
    assert unit["calls_out_qualifiers"]["cb"] == [VARIABLE_QUALIFIER, "s"]


def test_the_mark_survives_persistence():
    """A delta scan rehydrates qualifiers from the DB, so the mark must round-trip."""
    (unit,) = _units("void run(cb_t cb) {\n  cb(1);\n}\n")
    calls = unit["calls_out_to"]
    encoded = encode_qualifiers(calls, unit["calls_out_qualifiers"])
    assert decode_qualifiers(calls, encoded)["cb"] == [VARIABLE_QUALIFIER]


def test_the_pass_is_linear():
    def work(n: int):
        code = "void run(cb_t cb) {\n" + "  cb_t *a, *cb;\n  x = (y, cb);\n  cb(x);\n" * n + "}\n"
        sat = {
            "name": "run",
            "start_idx": 0,
            "end_idx": len(code),
            "calls_out_to": ["cb"],
            "calls_out_qualifiers": {"cb": [""]},
        }
        mark_variable_calls(code, [sat])

    assert_scales_linearly(work, 500, 4000, what="c_pointer_calls")


@pytest.mark.parametrize(
    ("pattern", "attack"),
    [
        (_FIRST_DECLARATOR, lambda n: "o" * n + "r*" + "*" * n + "\t" * n),
        (_OPENS_LIST, lambda n: "A" * n + "\t" + "\t" * n),
        (_OPENS_LIST, lambda n: "1" * n + "A" * n),
    ],
    ids=["first-declarator", "opens-list-blanks", "opens-list-run"],
)
def test_the_patterns_are_linear(pattern, attack):
    assert_scales_linearly(lambda n: pattern.search(attack(n)), 5000, 80000, what=pattern.pattern[:40])
