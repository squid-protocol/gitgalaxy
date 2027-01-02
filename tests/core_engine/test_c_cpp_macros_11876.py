# ruff: noqa: S101
"""Tests for #11876: C/C++ macro directives, macro-use tracking, local macro call labeling,
object-like macros, and per-function conditional guards."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.c_macros import (
    c_repo_defines,
    c_repo_macro_scopes,
    extract_c_define_events,
    extract_c_defines,
    extract_c_preproc_guards,
    find_c_macro_uses,
)
from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor, set_c_repo_defines
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _scan_dir(target: Path, out_dir: Path) -> sqlite3.Connection:
    env = dict(os.environ, PYTHONPATH=str(_REPO_ROOT))
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "gitgalaxy.galaxyscope", "--db-only", str(target)],
        cwd=str(out_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"galaxyscope failed:\n{proc.stderr}"
    dbs = list(out_dir.rglob("*.db"))
    assert dbs, "expected a SQLite database in output directory"
    return sqlite3.connect(dbs[0])


def _analyze(lang_id: str, code: str) -> dict:
    set_c_repo_defines(frozenset(), frozenset())
    det = StructuralExtractor(lang_id, LANGUAGE_DEFINITIONS)
    return det.splice(code, "")


# ---------------------------------------------------------------------------
# 1. Issue #11876 exact reproduction
# ---------------------------------------------------------------------------


def test_reproduction_probe_c(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    out = tmp_path / "out"
    repo.mkdir()
    out.mkdir()
    (repo / "probe.c").write_text(
        "#define SQ(x) ((x)*(x))\n"
        "#define RUN(f) f()\n"
        "int a(int v) { return SQ(v); }\n"
        "void b(void) {\n"
        "#ifdef FOO\n"
        "  RUN(a);\n"
        "#endif\n"
        "}\n",
        encoding="utf-8",
    )

    con = _scan_dir(repo, out)
    try:
        funcs = {
            row[0]: {
                "struct_macros": row[1],
                "macros_used": json.loads(row[2]) if row[2] else [],
                "macro_guards": json.loads(row[3]) if row[3] else [],
            }
            for row in con.execute("SELECT func_name, struct_macros, macros_used, macro_guards FROM function_data")
        }
        assert funcs["a"]["struct_macros"] == 1
        assert funcs["a"]["macros_used"] == ["SQ"]
        assert funcs["a"]["macro_guards"] == []

        assert funcs["b"]["struct_macros"] == 3  # #ifdef + RUN(a) + #endif
        assert funcs["b"]["macros_used"] == ["RUN"]
        assert funcs["b"]["macro_guards"] == ["FOO"]

        fcalls = con.execute(
            "SELECT fn.func_name, c.callee, c.kind, c.step, df.file_path "
            "FROM fcall_data c "
            "LEFT JOIN function_data fn ON fn.id = c.src_func_id "
            "LEFT JOIN file_data df ON df.id = c.dst_file_id"
        ).fetchall()
        assert ("a", "SQ", "macro", "file", "probe.c") in fcalls

        externals = con.execute("SELECT callee FROM fcall_external").fetchall()
        assert ("SQ",) not in externals
    finally:
        con.close()


# ---------------------------------------------------------------------------
# 2. Directive spellings in C and C++
# ---------------------------------------------------------------------------

_DIRECTIVES = [
    "#define A 1",
    "#undef A",
    "#ifdef A",
    "#ifndef A",
    "#if 1",
    "#elifdef B",
    "#elifndef C",
    "#elif 0",
    "#else",
    "#endif",
    "#pragma once",
    "#warning msg",
    "#error msg",
    "# define SPACED 1",
    "  #  ifdef SPACED",
    "\t#\tifndef SPACED",
    "# elifdef SPACED",
    "# elifndef SPACED",
    "# endif",
]


@pytest.mark.parametrize("lang_id", ["c", "cpp"])
@pytest.mark.parametrize("line", _DIRECTIVES)
def test_macros_pattern_matches_every_directive_spelling(lang_id: str, line: str) -> None:
    pat = LANGUAGE_DEFINITIONS[lang_id]["rules"]["macros"]
    assert pat.search(line) is not None, f"{lang_id} macros pattern missed: {line!r}"


# ---------------------------------------------------------------------------
# 3. Object-like macros, function-like macros, and false-positive resistance
# ---------------------------------------------------------------------------


def test_object_like_and_function_like_macros_distinction() -> None:
    code = (
        "#define MAX_SIZE 1024\n"
        "#define WRAPPED (256)\n"
        "#define SQ(x) ((x)*(x))\n"
        "#define n 5\n"
        "#define inline __inline\n"
        "struct S { int MAX_SIZE; };\n"
        "static inline int f(struct S *s, int n) {\n"
        "  int SQ = 0;\n"
        '  const char *msg = "MAX_SIZE";\n'
        "  return MAX_SIZE + WRAPPED + s->MAX_SIZE + SQ(n);\n"
        "}\n"
    )
    res = _analyze("c", code)
    fn = next(f for f in res["functions"] if f["name"] == "f")
    # MAX_SIZE (bare), WRAPPED (space before '(' -> object-like), SQ(n) (call-form)
    # NOT: 'n' (lowercase short), 'inline' (C keyword), 's->MAX_SIZE' (field), '"MAX_SIZE"' (string), 'int SQ = 0' (non-call)
    assert fn["macros_used"] == ["MAX_SIZE", "WRAPPED", "SQ"]
    assert fn["hit_vector"]["macros"] == 3


def test_same_name_function_and_macro_does_not_self_hit_signature() -> None:
    code = "#define my_free(p) real_free(p)\nvoid my_free(void *p) {\n  (void)p;\n}\n"
    res = _analyze("c", code)
    fn = next(f for f in res["functions"] if f["name"] == "my_free")
    assert not fn.get("macros_used")
    assert fn["hit_vector"].get("macros", 0) == 0


def test_macro_uses_inside_if_0_are_not_counted() -> None:
    code = "#define MAX_SIZE 100\nint f(void) {\n#if 0\n  return MAX_SIZE;\n#endif\n  return 0;\n}\n"
    res = _analyze("c", code)
    fn = next(f for f in res["functions"] if f["name"] == "f")
    assert not fn.get("macros_used")
    assert not fn.get("macro_guards")


# ---------------------------------------------------------------------------
# 4. Conditional guards (enclosing, in-body, elif/else, compound, include guard)
# ---------------------------------------------------------------------------


def test_conditional_guards_enclosing_elif_else_and_compound() -> None:
    code = (
        "#ifndef MY_HDR_H\n"
        "#define MY_HDR_H\n"
        "static inline int unguarded(void) { return 1; }\n"
        "#ifdef HAVE_SSL\n"
        "int ssl_init(void) { return 0; }\n"
        "#elifdef HAVE_TLS\n"
        "int tls_init(void) { return 0; }\n"
        "#else\n"
        "int plain_init(void) { return 0; }\n"
        "#endif\n"
        "#if defined(ALPHA) && \\\n"
        "    (BETA > 2 || !defined(GAMMA))\n"
        "int multi_guard(void) { return 0; }\n"
        "#endif\n"
        "#endif\n"
    )
    idx = extract_c_preproc_guards(code)
    assert idx.guards_for_span(3, 3) == []  # include guard MY_HDR_H is skipped
    assert idx.guards_for_span(5, 5) == ["HAVE_SSL"]
    assert idx.guards_for_span(7, 7) == ["HAVE_SSL", "HAVE_TLS"]
    assert idx.guards_for_span(9, 9) == ["HAVE_SSL", "HAVE_TLS"]
    assert idx.guards_for_span(13, 13) == ["ALPHA", "BETA", "GAMMA"]


# ---------------------------------------------------------------------------
# 5. Cross-file C++ repo scan (header defines + call_resolver + fcall_external)
# ---------------------------------------------------------------------------


def test_cpp_cross_file_macros_and_external_reconciliation(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    out = tmp_path / "out"
    repo.mkdir()
    out.mkdir()
    (repo / "defs.hpp").write_text(
        "#ifndef DEFS_HPP\n# define DEFS_HPP\n# define BUF_CAP 512\n# define LOG_CALL(x) (void)(x)\n#endif\n",
        encoding="utf-8",
    )
    (repo / "main.cpp").write_text(
        '#include "defs.hpp"\n'
        "int compute(int v) {\n"
        "# ifdef ENABLE_LOG\n"
        "  LOG_CALL(v);\n"
        "# endif\n"
        "  external_api(v);\n"
        "  return v + BUF_CAP;\n"
        "}\n"
        "int main() {\n"
        "  LOG_CALL(1);\n"
        "  return compute(1);\n"
        "}\n",
        encoding="utf-8",
    )

    con = _scan_dir(repo, out)
    try:
        funcs = {
            row[0]: {
                "struct_macros": row[1],
                "macros_used": json.loads(row[2]) if row[2] else [],
                "macro_guards": json.loads(row[3]) if row[3] else [],
            }
            for row in con.execute("SELECT func_name, struct_macros, macros_used, macro_guards FROM function_data")
        }
        assert funcs["compute"]["macros_used"] == ["LOG_CALL", "BUF_CAP"]
        assert funcs["compute"]["macro_guards"] == ["ENABLE_LOG"]
        assert funcs["main"]["macros_used"] == ["LOG_CALL"]

        macro_calls = con.execute(
            "SELECT fn.func_name, c.callee, c.kind, c.step, df.file_path "
            "FROM fcall_data c "
            "JOIN function_data fn ON fn.id = c.src_func_id "
            "LEFT JOIN file_data df ON df.id = c.dst_file_id "
            "WHERE c.kind = 'macro'"
        ).fetchall()
        assert ("main", "LOG_CALL", "macro", "import", "defs.hpp") in macro_calls

        externals = con.execute("SELECT callee, callers FROM fcall_external").fetchall()
        assert externals == [("external_api", 1)]
        (rate_ext,) = con.execute("SELECT external FROM fcall_rate_data WHERE language = '*'").fetchone()
        assert rate_ext == 1
    finally:
        con.close()


# ---------------------------------------------------------------------------
# 6. Unit tests for call_resolver macro labeling & RecordKeeper persistence
# ---------------------------------------------------------------------------


def test_call_resolver_labels_local_macro_and_keeps_function_priority(tmp_path: Path) -> None:
    files = [
        {
            "path": "a.c",
            "lang_id": "c",
            "raw_imports": [],
            "macro_defs": {"LOCAL_M": 1, "REAL_FN": 2},
            "functions": [
                {
                    "name": "caller",
                    "start_line": 5,
                    "calls_out_to": ["LOCAL_M", "REAL_FN", "printf"],
                    "calls_out_qualifiers": {"LOCAL_M": [""], "REAL_FN": [""], "printf": [""]},
                    "macros_used": ["LOCAL_M", "MAX_N"],
                    "macro_guards": ["USE_FAST"],
                },
                {
                    "name": "REAL_FN",
                    "start_line": 10,
                    "calls_out_to": [],
                    "calls_out_qualifiers": {},
                },
            ],
        }
    ]
    sites, stats = resolve_calls(files)
    by_callee = {s["callee"]: s for s in sites}
    assert by_callee["LOCAL_M"]["kind"] == "macro"
    assert by_callee["LOCAL_M"]["step"] == "file"
    assert by_callee["REAL_FN"]["kind"] == "call"
    assert by_callee["REAL_FN"]["step"] == "file"
    assert by_callee["printf"]["kind"] == "call"
    assert by_callee["printf"]["step"] == "none"
    assert stats["macros_by_step"] == {"file": 1}

    db = tmp_path / "m.db"
    session = {"target": "M", "git_audit": {"commit_hash": "abc", "latest_commit_date": "2026-12-26T00:00:00Z"}}
    RecordKeeper().record_mission(files, [], {}, session, str(db), fcall_sites=sites, call_resolution=stats)
    con = sqlite3.connect(db)
    try:
        row = con.execute("SELECT macros_used, macro_guards FROM function_data WHERE func_name = 'caller'").fetchone()
        assert json.loads(row[0]) == ["LOCAL_M", "MAX_N"]
        assert json.loads(row[1]) == ["USE_FAST"]
        assert con.execute("SELECT callee FROM fcall_external").fetchall() == [("printf",)]
        assert con.execute("SELECT callee, kind, step FROM fcall_data WHERE kind = 'macro'").fetchall() == [
            ("LOCAL_M", "macro", "file")
        ]
    finally:
        con.close()


def test_extract_c_defines_and_repo_defines() -> None:
    c1 = "#define SQ(x) ((x)*(x))\n#define MAX_LEN 64\n#define x 1\n"
    c2 = "# define FOO 2\n#define BAR(a, b) ((a)+(b))\n"
    call1, obj1, lines1 = extract_c_defines(c1)
    assert call1 == frozenset({"SQ", "MAX_LEN", "x"})
    assert obj1 == frozenset({"MAX_LEN"})
    assert lines1 == {"SQ": 1, "MAX_LEN": 2, "x": 3}

    rcall, robj = c_repo_defines([c1, c2])
    assert rcall == frozenset({"SQ", "MAX_LEN", "x", "FOO", "BAR"})
    assert robj == frozenset({"MAX_LEN", "FOO"})

    uses = find_c_macro_uses("  return SQ(a) + MAX_LEN + x + FOO;", rcall, robj)
    assert [name for _, name in uses] == ["SQ", "MAX_LEN", "FOO"]


def test_xmacro_header_not_excluded_by_packed_payload_guard(tmp_path: Path) -> None:
    """Macro-use density in an X-macro table header must not trip Packed Payload Guard (#11876)."""
    repo = tmp_path / "repo"
    out = tmp_path / "out"
    repo.mkdir()
    out.mkdir()
    (repo / "defs.h").write_text(
        "#define XX(op, a, b, c) op\n#define OP_A 1\n#define OP_B 2\n#define OP_C 3\n#define OP_D 4\n",
        encoding="utf-8",
    )
    lines = ["// X-macro opcode table"] + [f"XX(OP_{i % 4}, OP_A, OP_B, OP_C)" for i in range(60)]
    (repo / "vmops.h").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (repo / "main.cpp").write_text('#include "defs.h"\nint run(void) { return OP_A + OP_B; }\n', encoding="utf-8")

    con = _scan_dir(repo, out)
    try:
        files = {r[0] for r in con.execute("SELECT file_path FROM file_data")}
        excluded = {r[0]: r[1] for r in con.execute("SELECT file_path, exclusion_reason FROM excluded_artifacts")}
        assert "vmops.h" in files, f"vmops.h was wrongly excluded: {excluded}"
        assert "vmops.h" not in excluded
    finally:
        con.close()


def test_include_scoping_and_undef(tmp_path: Path) -> None:
    """Macros are scoped to `#include`-reachable headers and respect `#define`/`#undef` order."""
    repo = tmp_path / "repo"
    out = tmp_path / "out"
    repo.mkdir()
    out.mkdir()
    (repo / "base.h").write_text("#define BASE_VAL 10\n#define WRAP(x) ((x) + 1)\n", encoding="utf-8")
    (repo / "mid.h").write_text('#include "base.h"\n#define MID_VAL 20\n', encoding="utf-8")
    (repo / "unrelated.h").write_text("#define LEAKED_FLAG 99\n#define OTHER_CALL(x) (x)\n", encoding="utf-8")
    (repo / "main.c").write_text(
        '#include "mid.h"\n'
        "int uses_transitive(int x) {\n"
        "    int LEAKED_FLAG = 1;\n"
        "    return WRAP(x) + BASE_VAL + MID_VAL + LEAKED_FLAG;\n"
        "}\n"
        "#define TMP(x) ((x) * 2)\n"
        "int before_undef(int x) { return TMP(x); }\n"
        "#undef TMP\n"
        "int after_undef(int x) { return TMP(x); }\n"
        "#define TMP(x) ((x) * 3)\n"
        "int after_redef(int x) { return TMP(x); }\n",
        encoding="utf-8",
    )

    con = _scan_dir(repo, out)
    try:
        funcs = {
            row[0]: json.loads(row[1]) if row[1] else []
            for row in con.execute("SELECT func_name, macros_used FROM function_data")
        }
        # Transitive includes visible; unrelated header's LEAKED_FLAG must NOT leak.
        assert funcs["uses_transitive"] == ["WRAP", "BASE_VAL", "MID_VAL"]
        assert "LEAKED_FLAG" not in funcs["uses_transitive"]
        # #undef deactivates TMP until re-defined.
        assert funcs["before_undef"] == ["TMP"]
        assert funcs["after_undef"] == []
        assert funcs["after_redef"] == ["TMP"]
    finally:
        con.close()


def test_c_repo_macro_scopes_cycles_and_events() -> None:
    """Include cycles terminate cleanly and file-local #define order is respected."""
    scopes = c_repo_macro_scopes(
        [
            ("a.h", '#include "b.h"\n#define FROM_A 1\n'),
            ("b.h", '#include "a.h"\n#define FROM_B 2\n'),
            ("c.c", "int f(void) { return FROM_A + FROM_B; }\n"),
        ]
    )
    assert "FROM_B" in scopes["a.h"][1]
    assert "FROM_A" in scopes["b.h"][1]
    assert scopes["c.c"] == (frozenset(), frozenset())

    code = "int x = LATE_M;\n#define LATE_M 1\nint y = LATE_M;\n#undef LATE_M\nint z = LATE_M;\n"
    events = extract_c_define_events(code)
    # Directive-blanked stream (same length/offsets as code, matching detector.py).
    safe = "\n".join(" " * len(ln) if ln.startswith("#") else ln for ln in code.splitlines()) + "\n"
    uses = find_c_macro_uses(safe, frozenset(), frozenset(), file_events=events)
    assert [nm for _, nm in uses] == ["LATE_M"]
    assert uses[0][0] > code.index("#define LATE_M")
    assert uses[0][0] < code.index("#undef LATE_M")


def test_c_repo_macro_scopes_used_only_keeps_every_use() -> None:
    """`used_only` drops names a file never mentions, and no macro use changes."""
    files = [
        ("cfg.h", "#define FROM_CFG 1\n#define call_cfg(x) x\n"),
        ("a.h", '#include "b.h"\n#define FROM_A (FROM_B + FROM_CFG)\n'),
        ("b.h", '#include "a.h"\n#define FROM_B 2\n#define UNUSED_B 1\n'),
        ("x.c", '#include "cfg.h"\n#include "a.h"\nint f(void) { return call_cfg(FROM_A) + FRO\\\nM_B; }\n'),
        ("cut.c", '#include "cfg.h"\n'),
    ]
    full = c_repo_macro_scopes(files)
    small = c_repo_macro_scopes(files, used_only=True, partial={"cut.c"})
    assert small["x.c"] == (frozenset({"call_cfg", "FROM_A", "FROM_B"}), frozenset({"FROM_A", "FROM_B"}))
    assert "FROM_CFG" in small["a.h"][1], "a header sees what its includer included before it"
    assert small["cut.c"] == full["cut.c"], "a file read only in part keeps every name"
    for rel, text in files:
        assert find_c_macro_uses(text, *small[rel]) == find_c_macro_uses(text, *full[rel])


def test_c_repo_macro_scopes_used_only_is_not_files_times_macros() -> None:
    """One shared header must not put its whole macro list in every file (over 24 GB on freebsd-src)."""
    header = ("all.h", "".join(f"#define MACRO_{i} {i}\n" for i in range(500)))
    sources = [(f"s{i}.c", f'#include "all.h"\nint v{i} = MACRO_{i};\n') for i in range(200)]
    scopes = c_repo_macro_scopes([header, *sources], used_only=True)
    assert sum(len(obj) for _, obj in scopes.values()) == 200
