"""#8151: a dispatch-style det port writes PERFORM as `perform(a, b)` through `run(int)`'s switch; the call graph
reads a literal pair as a call to every paragraph method `case a..b` returns."""

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.det_dispatch_calls import dispatch_table, expand_perform
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

DISPATCH = """class Prog {
    private int[] performThru = new int[64];
    private int performDepth = 0;

    private void perform(int from, int thru) {
        int i = from;
        run(i);
    }

    private int run(int i) {
        switch (i) {
            case 0: return p0();
            case 1: return p1();
            case 2: return p2();
            case 3: return p3();
            default: throw new IllegalStateException("paragraph " + i);
        }
    }

    /** MAIN-PARA. */
    private int p0() {
        perform(1, 1);
        perform(2, 3);
        return 0;
    }

    /** ONE. */
    private int p1() {
        perform(3, 3);
        return 0;
    }

    /** TWO. */
    private int p2() {
        return 0;
    }

    /** THREE. */
    private int p3() {
        int k = 2;
        perform(k, k);
        perform(3, 1);
        perform(1, 9);
        return 0;
    }
}
"""

PLAIN = """class Q {
    void perform(int a, int b) {}
    int f() { perform(1, 2); return 0; }
    int p1() { return 0; }
}
"""


def _calls(code):
    fns = StructuralExtractor("java", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f["calls_out_to"] for f in fns}


def test_table_reads_the_run_switch():
    assert dispatch_table(DISPATCH) == {0: "p0", 1: "p1", 2: "p2", 3: "p3"}


def test_no_table_without_the_dispatcher():
    assert dispatch_table(PLAIN) == {}
    assert dispatch_table("class A { void perform(int a, int b) {} }") == {}


def test_expand_single_range_and_dedupe():
    t = {1: "p1", 2: "p2", 3: "p3"}
    assert expand_perform("perform(1, 1); perform(2,3); perform(1,2)", t) == ["p1", "p2", "p3"]
    assert expand_perform("perform(k, k); perform(3, 1); this.perform(1, 2)", t) == []
    assert expand_perform("perform(1, 9)", t) == ["p1", "p2", "p3"]


def test_paragraph_calls_in_the_function_scan():
    calls = _calls(DISPATCH)
    assert {"p1", "p2", "p3"} <= set(calls["p0"])
    assert "perform" in calls["p0"]  # still a call: the dispatcher entry stays
    assert "p3" in calls["p1"]
    assert not {"p1", "p2", "p3"} & set(calls["p2"])
    # p3: a variable pair and a reversed range name nothing; `perform(1, 9)` reaches the numbers the table holds
    assert calls["p3"].count("p1") == 1 and "p2" in calls["p3"]


def test_a_java_file_with_no_dispatcher_is_unchanged():
    assert "p1" not in _calls(PLAIN)["f"]


def test_resolver_links_paragraph_to_paragraph():
    fns = StructuralExtractor("java", LANGUAGE_DEFINITIONS).splice(DISPATCH, "")["functions"]
    for f in fns:
        f.setdefault("calls_out_qualifiers", {})
    sites, _ = resolve_calls([{"path": "Prog.java", "lang_id": "java", "functions": fns, "classes": []}])
    edges = {(s.get("caller") or s.get("src_name"), s.get("dst_name")) for s in sites if s.get("dst_name")}
    assert ("p0", "p1") in edges and ("p0", "p2") in edges and ("p1", "p3") in edges
