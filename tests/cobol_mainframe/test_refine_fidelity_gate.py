"""Tests for det.refine structural fidelity guard (#7532, #8488)."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import refine as R


def _sample_service(tmp_path: Path) -> Path:
    svc = tmp_path / "DemoService.java"
    svc.write_text(
        "public class DemoService {\n"
        "    /** 1000-CHECK. */\n"
        "    private void check() {\n"
        "        if (a > 0) {\n"
        "            if (b > 0) {\n"
        "                x = 1;\n"
        "            }\n"
        "        }\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    return svc


def test_structural_fidelity_guard_rejects_dropped_javadoc_and_branches(tmp_path: Path) -> None:
    svc = _sample_service(tmp_path)
    prove_calls = 0

    def prove() -> tuple[bool, str]:
        nonlocal prove_calls
        prove_calls += 1
        return True, ""

    answers = iter(
        [
            "```java\nprivate void check() {\n    x = 1;\n}\n```",
            "```java\n/** 1000-CHECK. */\nprivate void check() {\n    if (a > 0 && b > 0) {\n        if (true) {\n            x = 1;\n        }\n    }\n}\n```",
        ]
    )

    prompts: list[str] = []

    def ask(_sys: str, user: str, _pdir: Path) -> str:
        prompts.append(user)
        return next(answers)

    rec = R.refine(
        svc,
        ask,
        prove,
        tmp_path / "work",
        retries=1,
        fidelity_check=R.structural_fidelity_guard(min_fidelity=0.55),
    )
    assert rec["steps"][0]["verdict"] == "kept"
    assert rec["steps"][0]["attempts"] == 2
    assert prove_calls == 1
    assert "Keep the paragraph header `/** 1000-CHECK. */`" in prompts[1]  # the always-on header check fires first


def test_structural_fidelity_guard_reverts_when_below_cobol_threshold(tmp_path: Path) -> None:
    svc = _sample_service(tmp_path)
    cbl = tmp_path / "DEMO.cbl"
    cbl.write_text(
        "       PROCEDURE DIVISION.\n"
        "       1000-CHECK.\n"
        "           IF WS-A > 0\n"
        "               IF WS-B > 0\n"
        "                   IF WS-C > 0\n"
        "                       MOVE 1 TO WS-X\n"
        "                   END-IF\n"
        "               END-IF\n"
        "           END-IF.\n",
        encoding="utf-8",
    )

    def ask(_sys: str, _user: str, _pdir: Path) -> str:
        return "```java\n/** 1000-CHECK. */\nprivate void check() {\n    x = 1;\n}\n```"

    rec = R.refine(
        svc,
        ask,
        lambda: (True, ""),
        tmp_path / "work",
        retries=0,
        fidelity_check=R.structural_fidelity_guard(cbl, min_fidelity=0.90),
    )
    assert rec["steps"][0]["verdict"] == "reverted"
    assert "if (a > 0)" in svc.read_text(encoding="utf-8")


def test_port_runner_fidelity_stamp_reports_score_and_outliers(tmp_path: Path) -> None:
    from gitgalaxy.tools.cobol_to_java import port_runner as PR

    src_root = tmp_path / "cobol"
    src_root.mkdir()
    (src_root / "DEMO.cbl").write_text(
        "       PROCEDURE DIVISION.\n"
        "       1000-CHECK.\n"
        "           IF WS-A > 0\n"
        "               IF WS-B > 0\n"
        "                   MOVE 1 TO WS-X\n"
        "               END-IF\n"
        "           END-IF.\n",
        encoding="utf-8",
    )
    overlay = tmp_path / "overlay"
    (overlay / "service").mkdir(parents=True)
    (overlay / "service" / "DemoService.java").write_text(
        "public class DemoService {\n    /** 1000-CHECK. */\n    private void check() {\n        x = 1;\n    }\n}\n",
        encoding="utf-8",
    )
    ticket = {"source": "DEMO.cbl", "target": {"service": "DemoService"}}
    stamp = PR.fidelity_stamp(ticket, overlay, src_root)
    assert stamp is not None
    assert stamp["cobol_paragraphs"] == 1
    assert stamp["paired"] == 1
    assert len(stamp["outliers"]) == 1
    assert stamp["outliers"][0]["para"] == "1000-CHECK"


def _refine_with(tmp_path: Path, answers: list[str], guard: bool = False) -> tuple[dict, list[str], Path]:
    svc = _sample_service(tmp_path)
    queue = iter(answers)
    prompts: list[str] = []

    def ask(_sys: str, user: str, _pdir: Path) -> str:
        prompts.append(user)
        return next(queue)

    rec = R.refine(svc, ask, lambda: (True, ""), tmp_path / "work", retries=len(answers) - 1,
                   fidelity_check=R.structural_fidelity_guard(min_fidelity=0.0) if guard else None)  # fmt: skip
    return rec, prompts, svc


_BODY = "private void check() {\n    if (a > 0) {\n        if (b > 0) {\n            x = 1;\n        }\n    }\n}\n"
_NOTE = "\n    // Does the check.\n    if"
_GOOD = "```java\n/** 1000-CHECK. */\n" + _BODY.replace("\n    if", _NOTE, 1) + "```"


@pytest.mark.parametrize(
    "bad",
    [
        f"```java\n{_BODY}```",  # dropped
        f"```java\n/**\n * Checks things.\n */\n{_BODY}```",  # replaced by multi-line Javadoc
        f"```java\n/** Checks things. */\n{_BODY}```",  # replaced by a different header
        f"```java\n/** 1000-CHECK. */\n/** 1000-CHECK. */\n{_BODY}```",  # duplicated
        f"```java\n/** 1000-CHECK. */\n// note\n/** more */\n{_BODY}```",  # not directly above after extra Javadoc
        f"```java\n// 1000-CHECK.\n{_BODY.replace('private', '/** 1000-CHECK. */ private', 1)}```",  # inline, not a line
        f"```java\n{_BODY}/** 1000-CHECK. */\n```",  # header moved below the signature
    ],
)
@pytest.mark.parametrize("guard", [False, True])
def test_refine_rejects_an_answer_without_the_header_line(tmp_path: Path, bad: str, guard: bool) -> None:
    rec, prompts, svc = _refine_with(tmp_path, [bad, _GOOD], guard)
    assert rec["steps"][0]["verdict"] == "kept" and rec["steps"][0]["attempts"] == 2
    assert "Keep the paragraph header" in prompts[1]
    assert R.headers(svc.read_text(encoding="utf-8")) == {"check": "/** 1000-CHECK. */"}
    assert rec["headers"] == {"expected": 1, "lost": []}


def test_refine_reverts_when_the_header_is_never_kept(tmp_path: Path) -> None:
    rec, _, svc = _refine_with(tmp_path, [f"```java\n{_BODY}```"] * 2)
    assert rec["steps"][0]["verdict"] == "reverted"
    assert rec["headers"]["lost"] == []
    assert "/** 1000-CHECK. */" in svc.read_text(encoding="utf-8")


def test_guard_compares_the_header_name_not_just_its_presence() -> None:
    check = R.structural_fidelity_guard(min_fidelity=0.0)
    before = "    /** 1000-CHECK. */\n    private void check() {\n        x = 1;\n    }\n"
    ok, msg = check("check", before, before.replace("1000-CHECK", "2000-OTHER"))
    assert not ok and "became" in msg


def test_header_names_and_int_methods() -> None:
    java = (
        "    /** (MAIN). */\n    private void main() {\n        a();\n    }\n\n"
        "    /** 0100-NEXT. */\n    private int p0100Next() {\n        return 2;\n    }\n"
    )
    assert R.headers(java) == {"main": "/** (MAIN). */", "p0100Next": "/** 0100-NEXT. */"}
    after = java.replace("/** 0100-NEXT. */", "/**\n     * Next.\n     */")
    assert R.missing_headers(java, after) == ["p0100Next"]
    assert R.missing_headers(java, java) == []
    assert R.header_problem("p0100Next", java[java.index("    /** 0100") :], "    private int p0100Next() {\n    }\n")


def test_committed_refined_benchmark_predates_the_rule() -> None:
    """The committed CBACT02C refined port lost its headers (historical evidence, not edited)."""
    d = Path(__file__).resolve().parents[2] / "docs" / "benchmarks" / "det-refine-cbact02c"
    before = (d / "Cbact02cService.structured.java").read_text(encoding="utf-8")
    after = (d / "Cbact02cService.refined.java").read_text(encoding="utf-8")
    assert R.headers(before)
    assert R.missing_headers(before, after)  # refined before the header was enforced
