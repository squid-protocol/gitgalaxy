"""#4891 [c:ca3be8e8]: the forged job applies DISP's abnormal-end DELETE to a flat data set.

z/OS MVS JCL Reference, DD DISP: the third subparameter is the disposition applied when the step ends abnormally, e.g.
`DISP=(NEW,CATLG,DELETE)` leaves no data set behind after an abend and a cataloged one after a normal end. No answer in
`dsutil_scenarios.json` codes one, so the end states there cannot show it; this is the check for the forge's own
`Dd` + `DatasetResolver` Java, compiled and driven here (as `test_jcl_forged_job_gdg.py` does for generations), plus
the Python rule that wraps a program step so that end runs.

What this does not show: an abnormal CATLG / KEEP / UNCATLG of a flat data set (nothing is deleted either way; the
forge keeps no catalog), a normal-end DELETE of a flat data set in a program step, or an abend inside the Spring
tasklet (the wrapping is checked as text, the abend flag by `dropping`'s own code).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_jcl_forged_job_fixture as fixture  # noqa: E402

from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge  # noqa: E402

DRIVER = """import java.nio.file.*;
import java.util.*;

public final class Drive {
    public static void main(String[] a) throws Exception {
        Path root = Path.of(a[0]);
        Files.createDirectories(root);
        for (String c : new String[] {"new-abend", "new-normal", "old-abend", "no-abnormal-abend", "member", "keep-abend"}) {
            String dsn = c.equals("member") ? "A.PDS(M1)" : "A." + c.toUpperCase().replace('-', '_');
            String status = c.startsWith("old") ? "OLD" : "NEW";
            String abnormal = c.equals("no-abnormal-abend") ? null : c.equals("keep-abend") ? "KEEP" : "DELETE";
            Dd dd = new Dd("D", dsn, status, "CATLG", null).onAbend(abnormal);
            DatasetResolver r = new DatasetResolver(root.resolve(c).toString());
            r.enter(1);
            Files.createDirectories(root.resolve(c));
            Path p = r.path(dd);
            Files.createDirectories(p.getParent());
            Files.write(p, new byte[0]);
            String out = "ok";
            try {
                r.endStep(List.of(dd), !c.endsWith("normal"));
            } catch (UnsupportedOperationException e) {
                out = "refused " + e.getMessage();
            }
            System.out.println(c + "|" + Files.exists(p) + "|" + out);
        }
    }
}
"""


def _plain_java(name: str) -> str:
    source = forge._RUNTIME[name].replace("{pkg}", "gg").replace("//{GDG_DEFINES}\n", "")
    source = re.sub(r"(?m)^(package|import org\.springframework)[^\n]*\n", "", source)
    return re.sub(r"@Component\n|@Value\([^)]*\) ", "", source)


@pytest.fixture(scope="module")
def driven(tmp_path_factory) -> dict[str, tuple[bool, str]]:
    work = tmp_path_factory.mktemp("abenddisp")
    for name in ("Dd", "DatasetResolver"):
        (work / f"{name}.java").write_text(_plain_java(name), encoding="utf-8")
    (work / "Drive.java").write_text(DRIVER, encoding="utf-8")
    subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(work), *map(str, sorted(work.glob("*.java")))],
        check=True,
        capture_output=True,
    )
    done = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(work), "Drive", str(work / "roots")],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    rows = [line.split("|", 2) for line in done.stdout.splitlines() if line.count("|") == 2]
    return {case: (present == "true", out) for case, present, out in rows}


@fixture.needs_javac
@pytest.mark.skipif(shutil.which("java") is None, reason="no JDK")
def test_an_abnormal_delete_removes_a_flat_data_set_only_when_the_step_abends(driven):
    assert not driven["new-abend"][0]  # DISP=(NEW,CATLG,DELETE), abend: gone
    assert not driven["old-abend"][0]  # DISP=(OLD,CATLG,DELETE), abend: the existing data set is deleted too
    assert driven["new-normal"][0]  # the normal end: cataloged
    assert driven["no-abnormal-abend"][0]  # no abnormal disposition coded: this does not delete
    assert driven["keep-abend"][0]  # abnormal KEEP: stays


@fixture.needs_javac
@pytest.mark.skipif(shutil.which("java") is None, reason="no JDK")
def test_a_member_name_is_refused_by_name(driven):
    present, out = driven["member"]
    assert present and out.startswith("refused") and "partitioned" in out


@pytest.mark.parametrize(
    ("dd", "wrapped"),
    [
        ({"dsn": "A.B", "generation": None, "disp_normal": "CATLG", "disp_abnormal": "DELETE"}, True),
        ({"dsn": "A.B", "generation": None, "disp_normal": "CATLG", "disp_abnormal": "KEEP"}, False),
        ({"dsn": "A.B", "generation": None, "disp_normal": "CATLG", "disp_abnormal": None}, False),
        (
            {"dsn": "&&T", "generation": None, "disp_normal": "PASS", "disp_abnormal": "DELETE"},
            True,
        ),  # a temporary: wrapped for its own lifetime
        ({"dsn": "A.B", "generation": None, "disp_normal": "CATLG", "disp_abnormal": "&END"}, False),
    ],
)
def test_a_step_with_a_flat_abnormal_delete_is_wrapped(dd, wrapped):
    built = SimpleNamespace(_const=str, _run_tasklet=lambda *_: "steps.program()", gdg_bases=set())
    built._changes_catalog = lambda d: forge.BatchForge._changes_catalog(built, d)
    tasklet = forge.BatchForge._tasklet(
        built, None, SimpleNamespace(name="S", temp_refs=set(), dds=[{"dd": "D", **dd}])
    )
    assert tasklet == ("steps.dropping(steps.program(), DDS_S)" if wrapped else "steps.program()")
