"""#10701: Erlang `calls_out` (`name(` and `mod:name(`), pinned through `StructuralExtractor.splice()`."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(code: str) -> dict[str, list[str]]:
    functions = StructuralExtractor("erlang", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f["calls_out_to"] for f in functions}


def test_local_and_remote_calls():
    code = "-module(app).\nrun(X) -> help(X), lib:go(X).\nhelp(X) -> X.\n"
    assert _calls(code)["run"] == ["help", "go"]


def test_own_module_macro_is_a_bare_call():
    code = "-module(app).\nrun(X) -> ?MODULE:help(X).\nhelp(X) -> X.\n"
    assert _calls(code)["run"] == ["help"]


@pytest.mark.parametrize("call", ["M:help(X)", "Mod:help(X)", "?OTHER:help(X)", "_M:help(X)"])
def test_variable_or_macro_module_names_no_callee(call):
    assert "help" not in _calls(f"-module(app).\nrun(M, Mod, _M, X) -> {call}.\n")["run"]


def test_keywords_and_attributes_are_not_calls():
    code = (
        "-module(app).\n-spec run(lib:t()) -> ok.\n-define(H(X), lib:help(X)).\n"
        "run(X) -> case (X) of 1 -> fun(Y) -> Y end; _ -> ok end.\n"
    )
    assert _calls(code)["run"] == []


def test_record_default_is_a_module_level_call():
    code = "-module(app).\n-record(s, {v = lib:help(1)}).\nrun() -> #s{}.\n"
    assert "help" in [c for calls in _calls(code).values() for c in calls]


def test_string_hides_a_call():
    assert _calls('-module(app).\nrun() -> "lib:help(1)".\n')["run"] == []


def test_clause_heads_are_not_calls():
    code = "-module(app).\nhelp(X) -> ok.\nrun(0) -> ok;\nrun(N) -> help(N).\n"
    assert _calls(code)["run"] == ["help"]
    assert _calls(code)["help"] == []
