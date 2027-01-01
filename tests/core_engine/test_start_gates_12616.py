"""#12616: on a large file a rule is tried only where a match can begin. The results must equal a plain scan's."""

import random
import re

import pytest

from gitgalaxy.core import rule_prefilter, scarcity_bounds, temporal_verbs
from gitgalaxy.core.detector import _count_names_in, _name_boundary_pattern
from gitgalaxy.core.rule_prefilter import (
    START_GATE_MIN_CHARS,
    build_start_gate,
    large_text_finditer,
    large_text_gated_finditer,
    start_gated_finditer,
)
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _regs(matches):
    return [m.regs for m in matches]


@pytest.mark.parametrize(
    ("source", "flags", "text"),
    [
        (r"\b(?:new|eval)\b", 0, "renew new eval evaluate new"),
        (r"^[ \t]*(?:await[ \t]+)?using\b", re.M, "using a\n   await using b\n\t using c; using d"),
        (r"\b\w{0,5}[Bb]uf\.grow", 0, "buf.grow aBuf.grow abcdefgBuf.grow x_Buf.grow"),
        (r"[a-z0-9_](?:Socket|Ws)\.send", 0, "mySocket.send Socket.send aWs.send"),
        (r"(?:ab)+c", 0, "ababc abab abc"),
        (r"(?:Number\.)?parse(?:Int|Float)\(", 0, "Number.parseInt( parseFloat( Number.parse"),
        (r"(?<=x)foo|foobar", 0, "foobar xfoobar"),
        (r"aa|aba", 0, "aaaabaaba"),
        (r"\s*=>", 0, "a   =>b=>\n\n =>"),
    ],
)
def test_gated_matches_equal_a_plain_scan(source, flags, text):
    pattern = re.compile(source, flags)
    gate = build_start_gate(pattern)

    assert gate is not None
    assert pattern.search(text), "the case must have something to find"
    assert _regs(start_gated_finditer(pattern, gate, text, 10_000)) == _regs(pattern.finditer(text))


@pytest.mark.parametrize("source", [r"\w+\(", r"(?:foo)?", r".*foo", r"(?i)foo", r"(?=foo)", r"foo|[a-z]+", r"[^a]*b"])
def test_a_pattern_that_opens_with_unknown_text_gets_no_gate(source):
    assert build_start_gate(re.compile(source)) is None


@pytest.mark.parametrize("part", range(4))
def test_every_live_rule_agrees_with_a_plain_scan_on_text_made_of_its_own_literals(part):
    """Each gated rule of every language, over shuffled pieces of its own gate and the separators rules look around for."""
    rng = random.Random(12616)  # noqa: S311
    glue = [" ", "\n", "\t", "(", ")", "{", "}", ";", ".", "=", "_", "a", "X", "1", ",", ":", "'", '"', "", "  \n  "]
    gated = hits = 0
    for lang in sorted(LANGUAGE_DEFINITIONS)[part::4]:
        definition = LANGUAGE_DEFINITIONS[lang]
        for name, pattern in (definition.get("rules") or {}).items():
            gate = build_start_gate(pattern) if not name.startswith("_") and hasattr(pattern, "finditer") else None
            if gate is None:
                continue
            gated += 1
            words = re.findall(r"[A-Za-z_]{2,30}", pattern.pattern)[:200] + ["new", "x"]
            pieces = (rng.choice(words) + "".join(rng.choices(glue, k=rng.randint(1, 3))) for _ in range(40))
            text = "".join(pieces)
            expected = _regs(pattern.finditer(text))
            hits += len(expected)
            assert _regs(start_gated_finditer(pattern, gate, text, 10 * len(text))) == expected, f"{lang}::{name}"
    assert gated > 200
    assert hits > 100


@pytest.mark.parametrize("name", ["ipc_rpc_bridges", "high_risk_execution", "explicit_casts", "cleanup", "io", "test"])
def test_the_javascript_rules_that_slowed_down_keep_a_start_gate(name):
    """An edit that lets one of these begin with open text (`\\w+`, `.*`) costs seconds on a 5 MB file again."""
    assert build_start_gate(LANGUAGE_DEFINITIONS["javascript"]["rules"][name]) is not None


def test_a_large_text_is_tried_only_at_candidate_positions(monkeypatch):
    pattern = re.compile(r"\bneedle\b")
    text = "hay needle needles\n" + "hay stack\n" * (START_GATE_MIN_CHARS // 10)
    seen = []
    real = rule_prefilter.start_gated_finditer
    monkeypatch.setattr(rule_prefilter, "start_gated_finditer", lambda p, g, t: seen.append(p) or real(p, g, t))

    assert _regs(large_text_finditer(pattern, text)) == [((4, 10),)]
    assert _regs(large_text_finditer(pattern, text[:30])) == [((4, 10),)]
    assert seen == [pattern], "the small text takes the plain scan"


@pytest.mark.parametrize("text", ["needle " * 10_000, " " * 70_000 + "needle"])
def test_a_text_the_gate_cannot_thin_falls_back_to_the_plain_scan(text):
    pattern = re.compile(r"[ \t]*needle")
    assert len(text) >= START_GATE_MIN_CHARS
    assert _regs(large_text_finditer(pattern, text)) == _regs(pattern.finditer(text))


def test_a_large_text_without_a_required_literal_is_not_scanned():
    text = "hay stack\n" * (START_GATE_MIN_CHARS // 10 + 1)
    pattern = re.compile(r"\b(\w+)\.lock\(")
    assert large_text_gated_finditer(pattern, text) == []
    assert _regs(large_text_gated_finditer(pattern, text + "a.lock(")) == _regs(pattern.finditer(text + "a.lock("))


# ------------------------------------------------------------------------------ #12615
def test_names_with_punctuation_are_counted_as_the_boundary_search_counts_them():
    """#2827's characters: `-`, `:`, `.`, `!` and `?`, plus an operator with no word in it."""
    text = "ENTRY 'PROBE-GLOBALS'\nproc ::ns::probe\nsave! empty?x\nA.b.c\na == b\nXPROBE-TEST PROBE-TESTS\n"
    present = ["PROBE-GLOBALS", "::ns::probe", "ns::probe", "save!", "A.b.c", "b.c", "==", "ENTRY"]
    absent = ["PROBE-TEST", "PROBE-GLOBAL", "empty?", "save?", "A.b.d", "!=", "GLOBALS-PROBE", "ENTR"]

    for name in present + absent:
        assert bool(re.search(_name_boundary_pattern(name), text)) == (name in present), name
        assert _count_names_in(text, [name]) == (name in present), name
    assert _count_names_in(text, present + absent) == len(present)


def test_names_with_punctuation_are_not_searched_for_one_by_one(monkeypatch):
    from gitgalaxy.core import detector

    names = [f"PROBE-{i}" for i in range(50)]
    monkeypatch.setattr(detector.re, "search", lambda *a, **k: pytest.fail("one search per name"))
    assert _count_names_in("\n".join(names), names) == len(names)


# ------------------------------------------------------------------------------ the shields
@pytest.mark.parametrize(
    ("code", "shielded"),
    [
        ("a / b // c\nd", "a / b     \nd"),
        ("x = 'it' + \"s\" / 2", "x =      +     / 2"),
        ("f(`a\n${b}`) /* c\n */ g", "f(  \n     )     \n    g"),
        ("tail 'open", "tail      "),
        ("", ""),
        ("plain", "plain"),
    ],
)
def test_the_shields_copy_code_and_blank_literals(code, shielded):
    assert temporal_verbs._shield_c_like(code, backtick=True) == shielded
    assert scarcity_bounds._shield_strings_and_comments(code, "javascript") == shielded
