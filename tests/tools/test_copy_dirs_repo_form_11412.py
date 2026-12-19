"""#11412: a case's copy_dirs may name a directory of this repository (`@repo/<path>`), which no path relative to a corpus
clone reaches. One resolver, `equivalence_common.copy_dir`, serves every harness site."""

from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import equivalence_common as common  # noqa: E402
import harness_report  # noqa: E402

OVERLAYS = "tests/equivalence/mq/mqsa_overlays"


def test_the_resolver_reads_each_form(tmp_path):
    assert common.copy_dir(tmp_path, "app/cpy") == tmp_path / "app/cpy"
    assert common.copy_dir(tmp_path, "../other/src") == tmp_path / "../other/src"
    assert common.copy_dir(tmp_path, f"@repo/{OVERLAYS}") == common.REPO_ROOT / OVERLAYS
    assert common.copy_dir(tmp_path, f"@repo/{OVERLAYS}").is_dir()


def test_staging_takes_the_repo_directory_under_both_names(tmp_path):
    corpus, src = tmp_path / "corpus", tmp_path / "src"
    corpus.mkdir()
    src.mkdir()
    common.stage_copybooks({"copy_dirs": [f"@repo/{OVERLAYS}"]}, corpus, src)
    assert (src / "MQSMD.cpy").is_file() and (src / "MQSMD.cpy").read_bytes()


def test_the_harness_report_search_path_holds_the_repo_directory(tmp_path):
    dirs = harness_report.copy_dirs(tmp_path, {"copy_dirs": [f"@repo/{OVERLAYS}", "app/cpy"]}, "app/x.cpy")
    assert common.REPO_ROOT / OVERLAYS in dirs and tmp_path / "app/cpy" in dirs


_JOIN = re.compile(r"\b(?:corpus|base|root) / (?:d|x)\b for (?:d|x) in [^\n]*(?:copy_dirs|include_dirs)")


def test_no_tool_still_joins_copy_dirs_to_the_corpus():
    """The whole class: a site reading copy_dirs as `corpus / d` would resolve `@repo/` against the clone."""
    offenders = []
    for path in sorted(HERE.glob("*.py")):
        if path.name.startswith("test_"):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if _JOIN.search(line):
                offenders.append(f"{path.name}:{n}")
    assert not offenders, offenders
