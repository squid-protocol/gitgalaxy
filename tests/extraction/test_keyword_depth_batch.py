"""Blind keyword-depth batches (#12170, SOP-003): the sets of 2026-12-29, about 23,000 cases in every covered language.

One test per cell (a family in a language) over `keyword_depth/batch/<family>.json`. A case holds when the snippet scores more hits than
its empty wrapper does, because in a column-bound language the wrapper alone can hold a site. `xfail` marks a case the rules did not meet
when it was committed: a real gap, or an author's mistake nobody has ruled on yet.

Unlike `test_keyword_depth.py`, a marked case that starts to pass does not fail here. With this many cases, two pull requests that each
improve a rule would break main for each other. `python tests/tools/keyword_depth.py unmark` drops the marks a change has made stale.
"""

from __future__ import annotations

import collections
import functools
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.extraction.test_keyword_depth import WRAP as CORE_WRAP  # noqa: E402
from tests.tools import keyword_depth_ledger as kdl  # noqa: E402
from tests.tools.family_planted_runner import run_snippet  # noqa: E402

BRACES = ("void f(void) {\n", "\n}\n", "  ")
BARE = ("", "\n", "")  # a language with no wrapper here: the snippet is the file
WRAP = {
    **CORE_WRAP,
    "typescript": ("function f() {\n", "\n}\n", "  "),
    "dart": ("void f() {\n", "\n}\n", "  "),
    "objective-c": BRACES,
    "zig": ("fn f() void {\n", "\n}\n", "    "),
    "shell": ("f() {\n", "\n}\n", "  "),
    "powershell": ("function Get-F {\n", "\n}\n", "  "),
    "perl": ("sub f {\n", "\n}\n", "  "),
    "lua": ("function f()\n", "\nend\n", "  "),
    "r": ("f <- function() {\n", "\n}\n", "  "),
    "julia": ("function f()\n", "\nend\n", "  "),
    "elixir": ("defmodule A do\n  def f() do\n", "\n  end\nend\n", "    "),
    "erlang": ("-module(a).\n\nf() ->\n", ".\n", "    "),
    "haskell": ("f :: IO ()\nf = do\n", "\n", "  "),
    "ocaml": ("let f () =\n", "\n", "  "),
    "fsharp": ("let f () =\n", "\n", "    "),
    "nim": ("proc f() =\n", "\n", "  "),
    "ada": ("procedure F is\nbegin\n", "\nend F;\n", "   "),
    "fortran": ("subroutine f()\n", "\nend subroutine f\n", "  "),
    "matlab": ("function f()\n", "\nend\n", "  "),
    "embedded_python": ("def f():\n", "\n", "    "),
    "crystal": ("def f\n", "\nend\n", "  "),
    "tcl": ("proc f {} {\n", "\n}\n", "    "),
    "scheme": ("(define (f)\n", ")\n", "  "),
    "abap": ("FORM f.\n", "\nENDFORM.\n", "  "),
    "apex": ("public class A {\n  void f() {\n", "\n  }\n}\n", "    "),
    "solidity": ("contract A {\n  function f() public {\n", "\n  }\n}\n", "    "),
    "livecode": ("on f\n", "\nend f\n", "  "),
    "cobol": (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. A.\n       PROCEDURE DIVISION.\n       P000-MAIN.\n",
        "\n",
        "",
    ),
    "pli": (" A: PROC;\n", "\n END A;\n", ""),
    "hlasm": ("A        CSECT\n", "\n         END\n", ""),
    "jcl": ("//A        JOB 1\n", "\n", ""),
}
CELLS: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
for _case in kdl.load_batch():
    CELLS[_case["family"], _case["lang"]].append(_case)


@functools.lru_cache(maxsize=None)
def _empty(lang: str, family: str, step: str) -> int:
    head, tail, _ = WRAP.get(lang, BARE)
    return run_snippet(lang, family, head + step + tail)


def holds(case: dict) -> bool:
    """The rules agree with the case: a site is found, a lookalike is left alone. `step` is the JCL step an in-stream payload belongs to."""
    lang, family, step = case["lang"], case["family"], case.get("step", "")
    head, tail, indent = WRAP.get(lang, BARE)
    body = "\n".join(indent + line for line in case["code"].strip("\n").split("\n"))
    return (run_snippet(lang, family, head + step + body + tail) > _empty(lang, family, step)) == bool(case["expected"])


@pytest.mark.parametrize(("family", "lang"), sorted(CELLS))
def test_cell(family: str, lang: str) -> None:
    broken = [case for case in CELLS[family, lang] if not case.get("xfail") and not holds(case)]
    assert not broken, "\n".join(
        f"{case['id']}: expected {'a hit' if case['expected'] else 'no hit'}: {case['code']}" for case in broken
    )


def test_every_case_is_well_formed_and_its_id_is_used_once() -> None:
    cases = [case for rows in CELLS.values() for case in rows]
    ids = {case["id"] for case in cases} | {case["id"] for case in json.loads(kdl.CASES.read_text(encoding="utf-8"))}
    assert len(ids) == len(cases) + len(json.loads(kdl.CASES.read_text(encoding="utf-8")))
    assert all(case["set"] in ("first", "holdout") and case["expected"] in (0, 1) for case in cases)
    assert not [case["id"] for case in cases if case.get("ruling") and case["expected"]]
