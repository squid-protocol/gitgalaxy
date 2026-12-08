"""
#10128: a `=`, `->`, `|` or line break that belongs to another construct (a record field, a comparison, a view
pattern, a guard on the definition line, a comprehension, a `let` / `where` binding) must not decide whether a name is
read as pattern, binder, argument or call.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_scales_linearly


def _units(code: str) -> dict[str, set[str]]:
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice("run :: Int -> Int\n" + code, "")["functions"]
    return {f["name"]: set(f["calls_out_to"]) for f in funcs}


def _run(code: str) -> set[str]:
    return _units(code)["run"]


# --- a record field `=` is no definition `=` ------------------------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        'run x = emit (Node x { label = "a" })\n',
        'run x = emit $ Node x { label = "a", kids = x }\n',
        "run x = emit (Node (x { child = x }) Nothing)\n",
        'run x = emit (Node x { child = Just x, label = "" })\n',
    ],
)
def test_a_constructor_before_a_record_field_is_a_call(code):
    assert {"emit", "Node"} <= _run(code)


@pytest.mark.parametrize(
    "code",
    [
        "run x = case x of\n  Node { label = l } -> emit l\n",
        "run x = do\n  Node { label = l } <- fetch x\n  emit l\n",
        "run (Node { label = l }) = emit l\n",
    ],
)
def test_a_record_pattern_constructor_stays_a_pattern(code):
    calls = _run(code)
    assert "emit" in calls
    assert "Node" not in calls


# --- a constructor after `==` / `/=` is an expression ---------------------------------------------


@pytest.mark.parametrize("operator", ["==", "/="])
def test_a_constructor_applied_after_a_comparison_is_a_call(operator):
    assert "Wrap" in _run(f"run x w = decide (x {operator} Wrap w)\n")


def test_a_case_alternative_head_stays_a_pattern():
    assert "Wrap" not in _run("run x = case x of\n  Wrap w -> emit w\n")


# --- a guard on the definition line ---------------------------------------------------------------


def test_a_guard_on_a_top_level_definition_line_is_called():
    assert {"shouldFix", "mend"} <= _run("run x | shouldFix x = mend x\n")


@pytest.mark.parametrize(
    "code",
    [
        "run x = top x\n  where go y | shouldFix y = mend y\n",
        "run x =\n  let go y | shouldFix y = mend y\n  in top x\n",
    ],
)
def test_a_guard_on_a_local_definition_line_is_called(code):
    units = _units(code)
    assert "top" in units["run"]
    assert {"shouldFix", "mend"} <= set().union(*units.values())


def test_a_guarded_head_leaves_the_line_above_an_expression():
    units = _units("run x = do\n  let a = first x\n      b | ready a = mend a\n  emit b\n")
    assert {"first", "emit"} <= units["run"]
    assert {"ready", "mend"} <= set().union(*units.values())


def test_a_comprehension_bar_and_a_boolean_or_are_no_guards():
    calls = _run("run x = concatMap spread [shape y | y <- x]\n")
    assert {"concatMap", "shape"} <= calls
    assert {"check", "other"} <= _run("run x = check x || other x\n")


# --- view patterns --------------------------------------------------------------------------------


def test_a_view_function_in_a_clause_head_is_called():
    calls = _run('run (stripLead "a" -> Just rest) = emit rest\n')
    assert {"stripLead", "emit"} <= calls
    assert "Just" not in calls


def test_a_view_function_in_an_alternative_is_called_and_its_constructor_is_not():
    calls = _run("run x = case x of\n  Right (trim -> Just out) -> emit out\n  _ -> done x\n")
    assert {"trim", "emit", "done"} <= calls
    assert not {"Right", "Just"} & calls


def test_an_ordinary_case_arrow_is_no_view_pattern():
    calls = _run("run x = case x of\n  (Left a) -> report a\n  (Right (b, c)) -> emit b c\n")
    assert {"report", "emit"} <= calls
    assert not {"Left", "Right", "a", "b"} & calls


def test_a_signature_continued_after_a_trailing_arrow_records_no_type_variable():
    code = (
        "run x = top x\n  where\n    go :: (Value -> m a) ->\n          (m a -> Value) -> m a\n    go f g = apply f g\n"
    )
    called = set().union(*_units(code).values())
    assert "apply" in called
    assert not {"m", "a", "Value"} & called


# --- a line continuing a `let` / `where` application ----------------------------------------------


@pytest.mark.parametrize("keyword", ["let", "where"])
def test_a_continued_argument_under_a_bound_application_is_no_call(keyword):
    if keyword == "let":
        code = "run x = do\n  let go = grab x True\n             modeAsync modeSync\n  emit go\n"
    else:
        code = "run x = emit go\n  where go = grab x True\n               modeAsync modeSync\n"
    called = set().union(*_units(code).values())
    assert "grab" in called
    assert "modeAsync" not in called


def test_a_sibling_binding_at_the_name_column_is_still_a_binding():
    calls = _run("run x = do\n  let a = first x True\n      b = second a\n  emit b\n")
    assert {"first", "second", "emit"} <= calls


# --- primed names ---------------------------------------------------------------------------------


@pytest.mark.parametrize("call", ["step' (x)", "step'(x)"])
def test_a_primed_name_before_a_bracket_is_recorded_once_and_whole(call):
    calls = _run(f"run x = {call}\n")
    assert "step'" in calls
    assert "step" not in calls


# --- a comprehension line is no function head -----------------------------------------------------


def test_a_comprehension_split_before_its_bar_opens_no_unit():
    code = "run x = do\n  codes <- lookupCodes x\n  pure [ (m, c)\n       | m <- codes, c <- spread m ]\n"
    units = _units(code)
    assert set(units) == {"run"}
    assert {"lookupCodes", "pure", "spread"} <= units["run"]


def test_a_head_with_its_guards_below_is_still_a_unit():
    units = _units("run x = top x\n  where\n    pick a [b]\n      | ready a = mend b\n      | otherwise = a\n")
    assert {"ready", "mend"} <= units["pick"]


# --- cost -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "  emit (stripLead x -> Just y)\n",
        "  emit Node { label = x }\n",
        "  go y | y && ready y && ready y\n",
    ],
)
def test_the_calls_out_passes_stay_linear(line):
    assert_scales_linearly(lambda n: _units("run x = do\n" + line * n), 200, 800, repeats=3, what=line.strip())
