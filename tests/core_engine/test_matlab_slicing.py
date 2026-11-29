"""MATLAB Mode-D scope slicing, literal shielding, and `calls_out` contract tests."""

from __future__ import annotations

import time

from gitgalaxy.core.detector import (
    StructuralExtractor,
    _matlab_scope_net_changes,
    _shield_matlab_literals_and_comments,
)
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards.languages.matlab import _separate_matlab_concat_elements


def _splice_matlab(source: str) -> list[dict]:
    code = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, "matlab")["code_stream"]
    res = StructuralExtractor("matlab", LANGUAGE_DEFINITIONS).splice(code, "")
    return [f for f in res["functions"] if not f.get("is_synthetic_slice") and f["name"] != "__global_context__"]


def test_indexing_end_and_reflection_calls_do_not_corrupt_scope():
    src = """\
function out = eeglab_like(vers, obj)
    indp = find(vers == '.');
    tail = vers(indp(1)+1:end);
    c = obj.items{2:end};
    multi = helper( ...
        vers(1:end));
    m = methods(obj);
    p = properties(obj);
    out = finalize_work(tail, c, multi, m, p);
end
"""
    funcs = _splice_matlab(src)
    assert [f["name"] for f in funcs] == ["eeglab_like"]
    assert funcs[0]["start_line"] == 1
    assert funcs[0]["end_line"] == 10
    assert set(funcs[0]["calls_out_to"]) >= {"find", "helper", "methods", "properties", "finalize_work"}


def test_endless_local_functions_close_at_next_function_header():
    src = """\
function y = first_fn(x)
    if x > 0
        y = step_one(x);
    else
        y = step_two(x);
    end

function z = middle_fn(a)
    filename(filename == '\\') = filesep;
    z = compute_mid(a);

function w = last_fn(b)
    w = finish_up(b);
"""
    funcs = _splice_matlab(src)
    by_name = {f["name"]: f for f in funcs}
    assert list(by_name) == ["first_fn", "middle_fn", "last_fn"]
    assert by_name["first_fn"]["calls_out_to"] == ["step_one", "step_two"]
    assert "compute_mid" not in by_name["first_fn"]["calls_out_to"]
    assert "finish_up" not in by_name["middle_fn"]["calls_out_to"]
    assert "compute_mid" in by_name["middle_fn"]["calls_out_to"]
    assert by_name["last_fn"]["calls_out_to"] == ["finish_up"]


def test_classdef_arguments_and_nested_function_call_attribution_c8():
    src = """\
classdef MeshView < handle
    properties (Access = private)
        data
    end
    methods
        function obj = init_click(obj, ax)
            arguments
                obj
                ax (1,1)
            end
            setup_axes(ax);
            function cb_click(~, ~)
                inner_only(ax);
            end
            register_cb(@cb_click);
        end
    end
end
"""
    funcs = _splice_matlab(src)
    by_name = {f["name"]: f for f in funcs}
    assert set(by_name) == {"init_click", "cb_click"}
    assert "setup_axes" in by_name["init_click"]["calls_out_to"]
    assert "register_cb" in by_name["init_click"]["calls_out_to"]
    assert "inner_only" not in by_name["init_click"]["calls_out_to"]
    assert "arguments" not in by_name["init_click"]["calls_out_to"]
    assert by_name["cb_click"]["calls_out_to"] == ["inner_only"]


def test_literal_shield_handles_transpose_quotes_and_comments():
    src = """\
function out = math_ops(A, B, x)
    s = 'it''s not fake_str_call(1)';
    d = sum([x x]'.*[x x]', 1) + real_transpose_call(A', B.');
    k = inline_ok(1);% trailing_comment_call(2)
    t = class(x);
    if a == 1
        out = d;
    elseif (a == 2)
        parfor (i = 1:4)
            step_loop(i);
        end
    end
end
"""
    funcs = _splice_matlab(src)
    assert len(funcs) == 1
    calls = set(funcs[0]["calls_out_to"])
    assert {"sum", "real_transpose_call", "inline_ok", "class", "step_loop"} <= calls
    assert not ({"fake_str_call", "trailing_comment_call", "elseif", "parfor"} & calls)

    raw_with_block_comment = """\
function out = raw_block(x)
    %{
        fake_block_call(1);
    %}
    out = real_after_block(x);
end
"""
    raw_res = StructuralExtractor("matlab", LANGUAGE_DEFINITIONS).splice(raw_with_block_comment, "")
    raw_calls = set(raw_res["functions"][0]["calls_out_to"])
    assert raw_calls == {"real_after_block"}


def test_matrix_concatenation_whitespace_is_not_a_call():
    src = """\
function out = layout_box(BORDEREXT, WINMINX, WINMAXX)
    pos = [BORDEREXT   BORDEREXT  (WINMINX + WINMAXX)  (inner_call(1) + 2)];
    row = [direct_call(1) (other_call(2) + 3)];
    out = pos + row;
end
"""
    funcs = _splice_matlab(src)
    calls = set(funcs[0]["calls_out_to"])
    assert "BORDEREXT" not in calls
    assert {"inner_call", "direct_call", "other_call"} <= calls


def test_matlab_helpers_scale_linearly():
    unit = "y = sum([x y]'.*[x y]', 1) + foo('it''s', x(1:end)); % comment\n"
    small = unit * 1_000
    large = unit * 16_000

    t0 = time.thread_time()
    s_small = _shield_matlab_literals_and_comments(small)
    _matlab_scope_net_changes(s_small.splitlines(keepends=True))
    _separate_matlab_concat_elements("[BORDEREXT  (a + b)] " * 1_000)
    dt_small = max(time.thread_time() - t0, 1e-4)

    t1 = time.thread_time()
    s_large = _shield_matlab_literals_and_comments(large)
    _matlab_scope_net_changes(s_large.splitlines(keepends=True))
    _separate_matlab_concat_elements("[BORDEREXT  (a + b)] " * 16_000)
    dt_large = time.thread_time() - t1

    assert dt_large < max(dt_small * 40, 0.5)
