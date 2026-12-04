"""
c_fptr_measure.py (#9042): the prototype reference rule, its verdicts and the pointer-call buckets. What the engine
does today is not pinned here: the measurement reports it, and a later resolver slice is meant to change it.
"""

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import c_fptr_measure as m

NAMES = {"on_a", "on_b", "on_c", "on_d", "len"}

SOURCE = """\
#define TABLE { on_d }
static struct ops table = {
    .open = on_a, /* on_d */
    .len = 0,
    "on_d", { &on_b, (cb_t)on_c },
    sizeof(len.x), on_d(1),
};
void body(struct ops *o) {
    struct ops local = { on_d };
    o->open = on_a;
    o->n = on_b + 1;
    run(o, on_c, &on_b);
    on_a(o);
}
"""


def test_references_reads_each_shape_and_skips_comments_strings_and_calls():
    assert m.references(SOURCE, NAMES) == [
        ("argument", "on_b", 12),
        ("argument", "on_c", 12),
        ("assignment", "on_a", 10),
        ("initializer", "on_a", 3),
        ("initializer", "on_b", 5),
        ("initializer", "on_c", 5),
    ]


def test_resolve_follows_the_file_import_unique_ladder():
    two = [("a.c", ""), ("b.c", "")]
    assert m.resolve(two, "a.c", set(), set()) == ("file", "a.c")
    assert m.resolve(two, "c.c", set(), {"b.c"}) == ("import", "b.c")
    assert m.resolve(two, "c.c", set(), set()) == ("ambiguous", "")
    assert m.resolve([("b.c", "")], "c.c", set(), set()) == ("unique", "b.c")
    assert m.resolve([("b.c", "static")], "c.c", set(), set()) == ("hidden", "")
    assert m.resolve([("b.h", "static")], "c.c", {"b.h"}, {"b.h"}) == ("import", "b.h")


def test_verdict_names_what_the_compiler_read_there():
    where = ("a.c", 3, "f")
    truth = {"functions": {where: {"extern"}}, "others": {}, "external_defs": {"f": {"b.c"}}}
    assert m.verdict(where, "b.c", truth) == "correct"
    assert m.verdict(where, "z.c", truth) == "wrong-target"
    truth = {"functions": {}, "others": {where: {"member", "parameter"}}, "external_defs": {}}
    assert m.verdict(where, "b.c", truth) == "wrong:parameter"
    assert m.verdict(("a.c", 4, "f"), "b.c", truth) == "unjudged"


def test_pointer_calls_are_bucketed_by_what_the_scan_holds():
    scan = {
        "defs": {"hit": [("b.c", "")], "maybe": [("b.c", "")]},
        "links": [("a.c", "run", "hit", "unique"), ("a.c", "both", "hit", "unique")],
        "candidates": {("a.c", "run", "maybe")},
        "external": {("a.c", "fp")},
    }
    truth = {
        "pointer_calls": {
            ("a.c", "run", 1, "hit", "parameter", "fp(x)"),
            ("a.c", "both", 2, "hit", "local", "fp(x)"),
            ("a.c", "run", 3, "maybe", "global", "fp(x)"),
            ("a.c", "run", 4, "fp", "local", "(*fp)(x)"),
            ("a.c", "run", 5, "gone", "local", "fp(x)"),
        },
        "direct_calls": {("a.c", "both", "hit")},
    }
    result = m.score_pointer_calls(scan, truth)
    assert result["sites"] == 5
    assert result["name_is_a_repo_function"] == 3
    assert result["held"] == {
        "false-link": 1,
        "also-called-directly": 1,
        "candidate": 1,
        "external": 1,
        "not-recorded": 1,
    }


def test_load_scan_names_the_caller_by_id(tmp_path):
    db = tmp_path / "scan.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE file_data (id INTEGER, file_path TEXT);
        CREATE TABLE function_data (id INTEGER, file_id INTEGER, func_name TEXT, def_shape TEXT);
        CREATE TABLE edge_data (src_file_id INTEGER, dst_file_id INTEGER, edge_kind TEXT);
        CREATE TABLE fcall_data (src_file_id INTEGER, src_func_id INTEGER, src_func_name TEXT, callee TEXT,
                                 step TEXT, kind TEXT);
        CREATE TABLE fcall_candidates (src_func_id INTEGER, callee TEXT);
        CREATE TABLE fcall_external (src_file_id INTEGER, callee TEXT);
        INSERT INTO file_data VALUES (1, 'a.c');
        INSERT INTO function_data VALUES (7, 1, 'run', ''), (8, 1, 'declared', 'signature');
        INSERT INTO fcall_data VALUES (1, 7, NULL, 'cb', 'unique', 'call');
        """
    )
    conn.commit()
    conn.close()
    scan = m.load_scan(db)
    assert scan["links"] == [("a.c", "run", "cb", "unique")]
    assert list(scan["defs"]) == ["run"]


FIXTURE = """\
typedef void (*cb_t)(int);
struct ops { cb_t open; };
static void on_a(int x) { (void)x; }
static struct ops table = { on_a };
cb_t slot;
void run(cb_t given, struct ops *o) {
    cb_t held = o->open;
    given(1);
    held(2);
    (*given)(3);
    slot(4);
    o->open(5);
    on_a(6);
}
"""


def test_clang_truth_finds_initializer_references_and_calls_through_variables(tmp_path):
    pytest.importorskip("clang.cindex")
    (tmp_path / "a.c").write_text(FIXTURE, encoding="utf-8")
    truth = m.clang_truth(tmp_path)
    assert truth["init_refs"] == {("a.c", 4, "on_a")}
    assert sorted((line, name, kind, form) for _, _, line, name, kind, form in truth["pointer_calls"]) == [
        (8, "given", "parameter", "fp(x)"),
        (9, "held", "local", "fp(x)"),
        (10, "given", "parameter", "(*fp)(x)"),
        (11, "slot", "global", "fp(x)"),
    ]
    assert truth["direct_calls"] == {("a.c", "run", "on_a")}
    assert truth["fatal"] == set()
