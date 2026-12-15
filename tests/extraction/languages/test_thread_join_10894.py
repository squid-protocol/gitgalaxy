# ruff: noqa: S101
"""Java `Thread.join()` and C `pthread_join()` are concurrency (#10894, owner ruling 2026-12-11 in signal_contracts.py).

An untimed wait on other work is a site. Java reads the receiver's declared type (a `Future` / `CompletableFuture` join
is an awaited result, Owner Q16, not a site); a timed `join(ms)` is not untimed.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTORS = {lang: StructuralExtractor(lang, LANGUAGE_DEFINITIONS) for lang in ("java", "c")}


def _n(lang: str, src: str) -> int:
    streams = _PRISM.split_streams(src, lang)
    res = _EXTRACTORS[lang].splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return int(res["equations"].get("concurrency", 0))


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("class A {\n    void f(Thread t) throws Exception {\n        t.join();\n    }\n}\n", 1),
        (
            "class A {\n    void f(java.lang.Thread worker) throws Exception {\n        worker . join ( );\n    }\n}\n",
            1,
        ),
        ("class A {\n    private Thread t;\n    void f() throws Exception {\n        this.t.join();\n    }\n}\n", 1),
        (
            "class A {\n    private Thread t;\n    void f() throws Exception {\n        this . t . join();\n    }\n}\n",
            1,
        ),
        (
            "class A {\n    void f() throws Exception {\n        Thread t = new Thread(r);\n        t.join();\n    }\n}\n",
            2,
        ),
        (
            "class A {\n    void f() throws Exception {\n        var t = Thread.ofVirtual().unstarted(r);\n        t.join();\n    }\n}\n",
            2,
        ),
        ("class W extends Thread {}\nclass A {\n    void f(W w) throws Exception {\n        w.join();\n    }\n}\n", 1),
        (
            "class A {\n    void f(Thread[] ts) throws Exception {\n        Thread t = ts[0];\n        t.join();\n    }\n}\n",
            1,
        ),
        # not a site: a timed wait, an awaited result, a receiver that is not a Thread, a literal
        (
            "class A {\n    void f(Thread t) throws Exception {\n        t.join(100);\n        t.join(100, 5);\n    }\n}\n",
            0,
        ),
        ("class A {\n    Object f(CompletableFuture<String> cf) {\n        return cf.join();\n    }\n}\n", 0),
        ("class A {\n    void f(Joiner j) {\n        j.join();\n    }\n}\n", 0),
        ('class A {\n    String s = "t.join()";\n}\n', 0),
    ],
)
def test_java_thread_join(src: str, expected: int) -> None:
    assert _n("java", src) == expected


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("void f(pthread_t t) {\n    pthread_join(t, NULL);\n}\n", 1),
        ("void f(pthread_t t) {\n    pthread_join (t,\n        &ret);\n}\n", 1),
        ("void f(pthread_t *ts, int n) {\n    for (int i = 0; i < n; i++) pthread_join(ts[i], NULL);\n}\n", 1),
        ("void f(void) {\n    int e = pthread_join(t, NULL);\n}\n", 1),
        ("void f(pthread_t t) {\n    pthread_create(&t, NULL, g, NULL);\n    pthread_join(t, NULL);\n}\n", 2),
        # not a site: a longer name, a comment, a string
        ("void f(void) {\n    my_pthread_join(t);\n}\n", 0),
        ("void f(void) {\n    // pthread_join(t, NULL);\n}\n", 0),
        ('void f(void) {\n    puts("pthread_join(t)");\n}\n', 0),
    ],
)
def test_c_pthread_join(src: str, expected: int) -> None:
    assert _n("c", src) == expected
