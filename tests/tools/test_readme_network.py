"""The READMEs form one network: each links up to its parent README and down to its child READMEs.

The rule is written for readers in `docs/how_to_maintain_the_readme.md` ("The README network"). A README's parent is
the README of its nearest ancestor folder that has one; the root README is the top. The breadcrumb a README must carry
is printed by a failing test, so the fix is a paste.
"""

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
# Not part of the network: scan fixtures, vendored trees, and the published site's pages (they have their own nav).
SKIP_PREFIXES = ("tests/fixtures/", "docs/wiki/", ".claude/", "node_modules/")
CRUMB_WITHIN_LINES = 12


def _readmes() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout
    paths = [p for p in out.splitlines() if p.rsplit("/", 1)[-1].lower() == "readme.md"]
    return sorted(p for p in paths if not p.startswith(SKIP_PREFIXES))


READMES = _readmes()
DIRS = {os.path.dirname(p): p for p in READMES}


def _ancestors(path: str) -> list[str]:
    """The READMEs above `path`, root first."""
    folder, found = os.path.dirname(path), []
    while folder:
        folder = os.path.dirname(folder)
        if folder in DIRS:
            found.append(DIRS[folder])
    return found[::-1]


def _rel(source: str, target: str) -> str:
    return os.path.relpath(target, os.path.dirname(source) or ".").replace(os.sep, "/")


def expected_crumb(path: str) -> str:
    """`[GitGalaxy](../../README.md) / [gitgalaxy](../README.md) / **tools**`: one link per README above, then here."""
    above = _ancestors(path)
    parts, prev = [], ""
    for readme in above:
        folder = os.path.dirname(readme)
        label = os.path.relpath(folder, prev or ".").replace(os.sep, "/") if folder else "GitGalaxy"
        parts.append(f"[{label}]({_rel(path, readme)})")
        prev = folder
    parts.append(f"**{os.path.relpath(os.path.dirname(path), prev or '.').replace(os.sep, '/')}**")
    return " / ".join(parts)


# The root README is also the PyPI page, where a relative link is dead: it links its children by absolute URL.
ROOT_URL = "https://github.com/squid-protocol/gitgalaxy/blob/main/"


def _children(path: str) -> list[str]:
    return [p for p in READMES if p != path and _ancestors(p) and _ancestors(p)[-1] == path]


def test_readme_files_use_the_uppercase_name():
    lower = [p for p in READMES if not p.endswith("README.md")]
    assert not lower, f"rename to README.md: {lower}"


@pytest.mark.parametrize("path", [p for p in READMES if p != "README.md"])
def test_readme_links_up_to_its_parent(path):
    head = (REPO / path).read_text(encoding="utf-8").splitlines()[:CRUMB_WITHIN_LINES]
    crumb = expected_crumb(path)
    assert crumb in head, f"{path}: put this line in the first {CRUMB_WITHIN_LINES} lines, on its own:\n{crumb}"


@pytest.mark.parametrize("path", [p for p in READMES if _children(p)])
def test_readme_links_down_to_its_children(path):
    text = (REPO / path).read_text(encoding="utf-8")
    prefix = ROOT_URL if path == "README.md" else ""
    missing = [child for child in _children(path) if f"({prefix}{_rel(path, child)})" not in text]
    assert not missing, f"{path} must link each child README; missing: {[_rel(path, c) for c in missing]}"
