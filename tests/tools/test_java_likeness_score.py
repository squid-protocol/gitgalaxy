"""java_likeness_score.py: code markers of COBOL residue, code-only fit z, staging, and one end-to-end score."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import java_likeness_score as jls  # noqa: E402

DET_STYLE = """\
package com.example.service;

public class AcctService {
    private final Field f1_ACCT_ID = Field.zoned(s_W, 0, 11, 0, false, false, false);
    private final Field f2_NAME = Field.alphanumeric(s_W, 11, 20, false);
    private long count;

    private void perform(int para) {
        switch (para) {
            case 1 -> p1();
            case 2 -> p2();
        }
    }

    private void p1() {
        Cobol.move(f1_ACCT_ID, f2_NAME, CS);
        Cobol.store(f1_ACCT_ID, BigDecimal.ONE, false, CS);
    }
}
"""

PLAIN = """\
package com.example.service;

public class AccountService {
    private final String name;
    private long count;

    public String describe(long id) {
        return name + ":" + id;
    }
}
"""


def _tree(tmp: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return tmp


def test_code_markers_tell_det_residue_from_plain_java(tmp_path: Path) -> None:
    det = jls.code_markers(_tree(tmp_path / "det", {"A.java": DET_STYLE}))
    plain = jls.code_markers(_tree(tmp_path / "plain", {"A.java": PLAIN}))
    # Cobol.move, Cobol.store and two Field.* constructors
    assert det["runtime_calls_per_100_loc"] > 0 and plain["runtime_calls_per_100_loc"] == 0
    assert det["dispatch_markers_per_100_loc"] > 0 and plain["dispatch_markers_per_100_loc"] == 0
    assert det["byte_backed_field_share"] == round(2 / 3, 3)  # two Field members, one long
    assert plain["byte_backed_field_share"] == 0
    assert plain["methods"] == 1 and plain["method_lines_median"] == 3


def test_code_z_leaves_out_non_code_archetypes() -> None:
    excluded = next(iter(jls.N._EXCLUDED_ARCHETYPES))
    got = jls.code_z([("Service", 0.5), ("Service", -1.5), (excluded, 0.0), ("Service", None)])
    assert got["code_files"] == 2 and got["code_fit_z_mean"] == -0.5 and got["code_within_1_sigma_share"] == 0.5


def test_stage_applies_excludes_and_skips_build_output(tmp_path: Path) -> None:
    src = _tree(tmp_path / "src", {"a/A.java": PLAIN, "cobolrt/Cobol.java": PLAIN, "target/gen/B.java": PLAIN})
    assert jls.stage(src, tmp_path / "out", ["cobolrt/"]) == 1
    assert (tmp_path / "out" / "a" / "A.java").is_file()


def test_end_to_end_scores_a_tree(tmp_path: Path) -> None:
    files = {f"src/main/java/com/example/S{i}.java": PLAIN.replace("AccountService", f"S{i}") for i in range(4)}
    src = _tree(tmp_path / "plain", files)
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps([{"name": "plain", "group": "test", "dir": str(src)}]), encoding="utf-8")
    assert jls.main(["--manifest", str(manifest), "--out", str(tmp_path / "out"), "--jobs", "1"]) == 0
    (row,) = json.loads((tmp_path / "out" / "scores.json").read_text())
    assert row["java_files"] == 4 and row["files"] == 4
    nat = row["nativeness"]["java-spring-boot"]
    assert 0.0 <= nat["nativeness_score"] <= 1.0 and nat["verdict_tier"]
    assert (tmp_path / "out" / "plain" / "per_file.json").is_file()


TARGET_STYLE = """\
package com.example.account;

public final class AccountExtract {
    static final String NO_DEBIT_PLACEHOLDER = "2525.00";
    private static final int MAX_SLOT_COUNT = 5;

    public enum ReturnCode {
        /** The customer is not on file. */
        NOT_IN_DATABASE("01"),
        // the read failed
        @Deprecated
        FILE_READ_FAILED("02");

        private final String code;

        ReturnCode(String code) {
            this.code = code;
        }
    }

    public record Result(String value) {
        static Result none() {
            return new Result(NO_DEBIT_PLACEHOLDER);
        }
    }

    void write(Account a) {
        CobolRecords.text(a.name(), 20);
        Sysout.display(a.name());
        StringPart.size(a.name());
        Result r = Result.none();
        String s = WS_CUST_REC_ID;
    }
}
"""


def test_runtime_calls_cover_cobolrt_helpers_but_not_own_types(tmp_path: Path) -> None:
    """CobolRecords, Sysout and the unqualified nested StringPart count; the tree's own Result record does not."""
    m = jls.code_markers(_tree(tmp_path / "t", {"A.java": TARGET_STYLE}))
    loc = m["loc"]
    assert m["runtime_calls_per_100_loc"] == round(3 / (loc / 100), 2)


def test_constants_and_enum_values_are_not_cobol_names(tmp_path: Path) -> None:
    """Only WS_CUST_REC_ID (used, never declared as a constant) is COBOL residue."""
    m = jls.code_markers(_tree(tmp_path / "t", {"A.java": TARGET_STYLE}))
    assert m["cobol_style_names_per_100_loc"] == round(1 / (m["loc"] / 100), 2)


def test_runtime_types_come_from_cobolrt() -> None:
    names = jls.runtime_types()
    assert {"Cobol", "Field", "Funcs", "StringPart", "Clause", "Sysout", "DetSql", "CobolRecords"} <= names


PORT = """\
package com.example.service;

/** A Port: the class keyword in this comment, and "enum x" in a string, are not declarations. */
public interface AcctServicePort {
    String NAME = "enum x";

    void handle(byte[] area);

    default int link(String program) {
        return 0;
    }

    interface Files {
        void read(String name);
    }
}
"""


def _archetype_db(tmp: Path, labels: dict[str, str]) -> Path:
    import sqlite3

    db = tmp / "t.db"
    con = sqlite3.connect(str(db))
    con.execute(
        "CREATE TABLE file_data (file_path TEXT, language TEXT, composition_file_archetype TEXT, composition_file_z REAL)"
    )
    con.executemany("INSERT INTO file_data VALUES (?, 'java', ?, 1.0)", list(labels.items()))
    con.commit()
    con.close()
    return db


def test_interface_only_file_reads_as_an_interface() -> None:
    assert jls.is_interface_only(PORT)
    assert not jls.is_interface_only(PLAIN)
    assert not jls.is_interface_only("public interface A { class Impl {} }")
    assert not jls.is_interface_only("public interface A { enum K { X } }")
    assert not jls.is_interface_only("public interface A { record R(int x) {} }")
    assert not jls.is_interface_only("public class A { private int n; }")


def test_archetype_mix_remaps_interface_only_files_and_keeps_the_rest(tmp_path: Path) -> None:
    tree = _tree(tmp_path / "t", {"APort.java": PORT, "B.java": PLAIN})
    db = _archetype_db(tmp_path, {"APort.java": "State Mutators Files", "B.java": "State Mutators Files"})
    r = jls.archetypes(db, tree)
    assert r["archetype_mix"] == {"State Mutators Files": 1, jls.INTERFACE_LABEL: 1}
    assert r["interface_remapped"] == 1
    # without a tree the engine's labels stand
    assert jls.archetypes(db)["archetype_mix"] == {"State Mutators Files": 2}
