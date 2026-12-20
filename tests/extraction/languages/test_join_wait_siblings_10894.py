# ruff: noqa: S101
"""Other languages' untimed join / wait forms beside Go's `wg.Wait()` (#10894 class sweep, ruling 2026-12-11).

An untimed wait on other work is `concurrency`. Covered forms are pinned; open forms are strict xfails, so the day a
rule starts counting one the xfail fails and the line moves to the covered list.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _concurrency(lang: str, src: str) -> int:
    streams = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return int(res["equations"].get("concurrency", 0))


@pytest.mark.parametrize(
    ("lang", "src"),
    [
        ("java", "class A { void f(Thread t) throws Exception { t.join(); } }"),
        ("c", "void f(){ pthread_join(t, NULL); }"),
        ("rust", "fn f(h: std::thread::JoinHandle<()>) { h.join().unwrap(); }"),
        ("csharp", "class A { void f(Thread t) { t.Join(); } }"),
        ("csharp", "class A { void f(Task t) { t.Wait(); } }"),
    ],
)
def test_untimed_join_or_wait_is_a_site(lang: str, src: str) -> None:
    assert _concurrency(lang, src) >= 1


def test_java_timed_join_is_not_a_site() -> None:
    assert _concurrency("java", "class A { void f(Thread t) throws Exception { t.join(50); } }") == 0


@pytest.mark.xfail(strict=True, reason="open (#10894 sibling gap): Kotlin `Thread.join()` on a declared Thread")
def test_kotlin_thread_join_open() -> None:
    assert _concurrency("kotlin", "fun f(t: Thread) { t.join() }") >= 1


@pytest.mark.xfail(strict=True, reason="open (#10894 sibling gap): Python `t.join()` on a parameter (type unknown)")
def test_python_join_on_untyped_parameter_open() -> None:
    assert _concurrency("python", "def f(t):\n    t.join()\n") >= 1
