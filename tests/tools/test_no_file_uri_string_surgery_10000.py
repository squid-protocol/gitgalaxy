"""#10000: no `.py` file makes a path by cutting the scheme off a `file:` URI.

On Windows `Path.as_uri()` is `file:///C:/...`, and what is left after cutting `file://` is `/C:/...`: not a
directory (`NotADirectoryError`, WinError 267). It passes on Linux, and the Windows matrix has no PR trigger, so main
went red. Keep the path you made the URI from, or convert with `url2pathname(urlparse(uri).path)`.

Not seen by this scan: a numeric slice (`uri[7:]`) and a prefix held in a variable.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from gitgalaxy.core.source_text import read_source  # noqa: E402

_PREFIX = r"""[rR]?["']\^?file:/*["']"""
_EMPTY = r"""["']["']"""
SURGERY = re.compile(
    r"\.(?:removeprefix|lstrip|strip|r?split|r?partition)\(\s*[rR]?[\"']file:"
    rf"|\.replace\(\s*{_PREFIX}\s*,\s*{_EMPTY}"
    rf"|\bre\.sub\(\s*{_PREFIX}\s*,\s*{_EMPTY}"
    rf"|\[\s*len\(\s*{_PREFIX}\s*\)\s*:"
)

# The samples are assembled, so this file does not match its own scan.
S = "file" + "://"


@pytest.mark.parametrize(
    "code",
    [
        f'Path(url.removeprefix("{S}"))',
        f"url.lstrip('{S}')",
        f'url.split("{S}")[1]',
        f'url.rsplit("{S}", 1)[-1]',
        f'url.partition("{S}")[2]',
        f'url.replace("{S}", "")',
        f're.sub(r"^{S}", "", url)',
        f'url[len("{S}") :]',
        f'url.removeprefix(\n    "{S}/"\n)',
    ],
)
def test_the_scan_flags_each_spelling(code):
    assert SURGERY.search(code)


@pytest.mark.parametrize(
    "code",
    [
        "url = repo.as_uri()",
        "url2pathname(urlparse(uri).path)",
        f'url.startswith("{S}")',
        f'uri.replace("{S}/", "file:/")',  # one URI form to another, not a path
        f'url = "{S}/nowhere"',
        'name.removeprefix("file_")',
    ],
)
def test_the_scan_allows_uri_use_that_makes_no_path(code):
    assert not SURGERY.search(code)


def test_no_python_file_makes_a_path_from_a_file_uri_by_cutting_the_scheme():
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.py"],  # noqa: S607
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout.split("\0")
    found = []
    for rel in filter(None, tracked):
        path = REPO_ROOT / rel
        if not path.is_file():
            continue
        text = read_source(path).text
        found += [f"{rel}:{text.count(chr(10), 0, m.start()) + 1}" for m in SURGERY.finditer(text)]
    assert not found, f"a path cut out of a file: URI breaks on Windows (see this module's docstring): {found}"
