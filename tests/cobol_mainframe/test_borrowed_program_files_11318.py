"""#11318: a case whose programs are borrowed from another corpus (`../<corpus>/...`, evidence policy section 11) gets
their files from that corpus's scan, checks that corpus out for its DDL too, and LINKs them as z/OS would.

The LINK half: a caller's COMMAREA of another program's DTO class arrives with its bytes, and EIBCALEN is their length
(IBM EXEC CICS LINK passes the area, not a type). It read 0, so the target took its "no COMMAREA received" branch.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import det_port  # noqa: E402
import equivalence_cics as ec  # noqa: E402
from javac_server import javac as javac_run  # noqa: E402 -- a javac that stays up: no JVM start a compile


def test_each_program_takes_its_files_from_the_corpus_it_lives_in(monkeypatch, tmp_path):
    corpus = tmp_path / "home"
    uses = {"cbl/root.cbl": ["A"], "base/src/lent.cbl": ["B", "A"], "base/src/none.cbl": [], "cbl/local.cbl": ["C"]}
    scans, asked = [], []

    def facts(owner, scan):
        scans.append((owner.name, scan))
        return owner.name

    def stub_files(ir, inside, datasets, symbols):
        asked.append((ir, inside))
        return [{"file": name} for name in uses[inside]]

    monkeypatch.setattr(ec, "stub_files", stub_files)
    case = {
        "program_source": "cbl/root.cbl",
        "programs": [
            {"program_source": "../other/base/src/lent.cbl"},
            {"program_source": "../other/base/src/none.cbl"},
            {"program_source": "@case/caller.cbl"},  # a stand-in the case carries is in no scan
            {"program_source": "cbl/local.cbl"},
        ],
    }
    assert [f["file"] for f in ec.program_files(case, corpus, facts, {})] == ["A", "B", "C"]
    assert asked == [("home", "cbl/root.cbl"), ("other", "base/src/lent.cbl"), ("other", "base/src/none.cbl"),
                     ("home", "cbl/local.cbl")]  # fmt: skip
    assert set(scans) == {("home", "scan"), ("other", "scan-other")}


@pytest.mark.parametrize("key", ["ddl", "seed", "include_dirs"])
def test_a_corpus_named_only_by_the_db2_members_is_checked_out(key):
    member = "../other/base/cntl/db2cre.jcl"
    case = {"program": "ROOT", "program_source": "cbl/root.cbl", "db2": {key: member if key == "seed" else [member]}}
    assert det_port.borrowed_corpora(case) == ["other"]
    assert (
        det_port.borrowed_corpora(
            {"program": "ROOT", "program_source": "cbl/root.cbl", "db2": {"ddl": ["sql/own.sql"]}}
        )
        == []
    )


def test_a_layout_only_commarea_is_passed_to_both_sides_as_bytes(tmp_path):
    (tmp_path / "CA.cpy").write_text(
        "       01 DFHCOMMAREA.\n          03 CA-ID      PIC X(4).\n          03 CA-NUM     PIC 9(3).\n",
        encoding="ascii",
    )
    case = {
        "linked": True,
        "commarea": {"segments": [{"copybook": "CA.cpy", "record": "DFHCOMMAREA"}], "layout_only": True},
        "scenarios": [{"name": "stated", "commarea": {"CA-ID": "01UC", "CA-NUM": 5}}, {"name": "none"}],
    }
    stated, none = ec.areas_as_bytes(case, tmp_path)["scenarios"]
    assert "commarea" not in stated and len(bytes.fromhex(stated["commarea_hex"])) == 7
    assert none == {"name": "none"}
    typed = {**case, "commarea": {"segments": case["commarea"]["segments"]}}
    assert ec.areas_as_bytes(typed, tmp_path) is typed
    assert ec.areas_as_bytes({**case, "linked": False}, tmp_path)["scenarios"] == case["scenarios"]


def test_a_program_id_is_stated_only_when_it_is_not_the_load_module_name(tmp_path):
    source = tmp_path / "p.cbl"
    source.write_text("       IDENTIFICATION DIVISION.\n       PROGRAM-ID. LGUCUS01.\n", encoding="ascii")
    assert ec.with_program_id({"program": "HCP1BU01"}, source)["program_id"] == "LGUCUS01"
    assert "program_id" not in ec.with_program_id({"program": "LGUCUS01"}, source)


MAIN = """
import java.nio.charset.StandardCharsets;
import java.util.Map;
import p.cics.CicsTask;
import p.cobolrt.Storage;
import p.cobolrt.cics.CommareaBinding;

public class Main {
    static void run(String name, Object passed, byte[] area) {
        CicsTask task = new CicsTask("T001", "ENTER", null, null, Map.of());
        task.withPrograms(new CicsTask.Programs() {
            public boolean defined(String p) {
                return true;
            }

            public void run(String p, CicsTask t) {
                if (p.equals("A")) {
                    t.link("B", passed, 5, area);
                } else {
                    CommareaBinding b = CommareaBinding.of(t, new Storage(8), StandardCharsets.ISO_8859_1)
                            .typed(Integer.class, 8, (dto, s) -> { }, (dto, s) -> { })
                            .bind();
                    System.out.println(name + "=" + b.calen());
                }
            }
        });
        task.run("A");
    }

    public static void main(String[] args) {
        run("another-class", "a DTO of the caller", "ABCDE".getBytes(StandardCharsets.ISO_8859_1));
        run("own-class", Integer.valueOf(1), "ABCDE".getBytes(StandardCharsets.ISO_8859_1));
    }
}
"""


def _jdk() -> Path | None:
    jdk = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    if jdk and (Path(jdk) / "bin" / "javac").exists():
        return Path(jdk)
    javac = shutil.which("javac")
    return Path(javac).resolve().parent.parent if javac else None


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_a_link_area_of_another_class_still_has_its_length(tmp_path):
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_transaction_forge import CICS_SPEC_JAVA, CICS_TASK_JAVA
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "src"
    sources = {f"p/{rel}": text for rel, text in P.runtime_files("p", batch=False).items()}
    sources["p/cics/CicsTask.java"] = CICS_TASK_JAVA.replace("__PACKAGE__", "p").replace("__ZONE__", "UTC")
    sources["p/cics/CicsSpec.java"] = CICS_SPEC_JAVA.replace("__PACKAGE__", "p")
    sources["Main.java"] = MAIN
    for rel, text in sources.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(text, encoding="utf-8")
    jdk = _jdk()
    classes = tmp_path / "classes"
    javac_run([str(jdk / "bin" / "javac"), "-encoding", "UTF-8", "-d", str(classes), "-sourcepath", str(src),
               str(src / "Main.java")], check=True, capture_output=True, encoding="utf-8")  # fmt: skip
    out = subprocess.run([str(jdk / "bin" / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                          str(classes), "Main"], check=True, capture_output=True, encoding="utf-8").stdout  # fmt: skip
    assert out.split() == ["another-class=5", "own-class=5"]  # EIBCALEN is the LINK LENGTH either way


def test_a_program_id_on_the_line_after_its_keyword_is_renamed_not_its_sequence_number():
    """COTRTLIC writes `PROGRAM-ID.` and its name on the next line: the name is that line's, never its sequence area."""
    source = "002500 PROGRAM-ID.\n002600     COTRTLIC.\n002700 DATE-WRITTEN.\n"
    assert ec.as_load_module(source, "OTHER") == "002500 PROGRAM-ID.\n002600     OTHER.\n002700 DATE-WRITTEN.\n"
    one_line = "000100 PROGRAM-ID. 'LGUCUS01'.\n"
    assert ec.as_load_module(one_line, "HCP1BU01") == "000100 PROGRAM-ID. 'HCP1BU01'.\n"
