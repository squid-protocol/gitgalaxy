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
