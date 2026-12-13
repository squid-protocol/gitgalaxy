"""The census lists each directory once (DirectoryListings) and gives the same verdicts as before.

A synthetic tree with every directory gate the census path probe reads: a vendored copy with a foreign
LICENSE, a `libs/` container, a symlink to a vendored directory, a symlink loop, a generated-docs directory,
.gitignore patterns of both shapes, and paths outside the root.
"""

import os

import pytest

from gitgalaxy.core import aperture
from gitgalaxy.core.aperture import ApertureFilter, DirectoryListings, VendorDirectoryDetector, _FnmatchSet
from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

GPL = "GNU GENERAL PUBLIC LICENSE\nVersion 2, June 1991\n"
MIT = "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
CODE = "int f(void) { return 0; }\n"
DOC = '<html><head><meta name="generator" content="Doxygen 1.9.1"/></head><body>x</body></html>\n'


def _write(path, text=CODE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "repo"
    _write(root / "LICENSE", GPL)
    _write(root / ".gitignore", "build/\n*.tmp\ngen/*.c\n")
    _write(root / "src/main.c")
    _write(root / "src/build/out.c")
    _write(root / "src/scratch.tmp")
    _write(root / "gen/a.c")
    _write(root / "gen/sub/b.c")
    _write(root / "foo/LICENSE", MIT)  # a separate project: foreign license
    _write(root / "foo/foo.c")
    _write(root / "libs/one/LICENSE", MIT)
    _write(root / "libs/one/one.c")
    _write(root / "libs/two/LICENSE", MIT)
    _write(root / "libs/two/two.c")
    _write(root / "libs/.hidden/x.c")
    for i in range(3):
        _write(root / f"docs/api/page{i}.html", DOC)
    _write(root / "docs/api/style.css", "body {}\n")
    _write(root / "docs/api/inner/more.html", DOC)
    try:
        os.symlink(root / "foo", root / "linked", target_is_directory=True)
        os.symlink(root / "src" / "loop", root / "src" / "loop")  # ELOOP on stat
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    return root


def _filter(root):
    return ApertureFilter(root, LANGUAGE_DEFINITIONS, APERTURE_CONFIG)


def _admitted(f, root, rel):
    return f.evaluate_path_integrity(root / rel)[0]


def test_verdicts_on_the_synthetic_tree(tree):
    f = _filter(tree)
    assert _admitted(f, tree, "src/main.c")
    assert not _admitted(f, tree, "src/build/out.c")  # .gitignore `build/`
    assert not _admitted(f, tree, "src/scratch.tmp")  # .gitignore `*.tmp`
    assert not _admitted(f, tree, "gen/a.c")  # .gitignore `gen/*.c`
    assert not _admitted(f, tree, "gen/sub/b.c")  # fnmatch `*` crosses `/`, as it always did
    assert not _admitted(f, tree, "foo/foo.c")  # foreign LICENSE
    assert not _admitted(f, tree, "linked/foo.c")  # a symlink to it is judged by what it lists
    assert not _admitted(f, tree, "libs/one/one.c")  # container of separate projects
    assert not _admitted(f, tree, "docs/api/page0.html")  # generated docs
    assert not _admitted(f, tree, "docs/api/inner/more.html")  # covered by the flagged ancestor


def test_symlink_loop_entry_reads_as_not_a_directory(tree):
    """pathlib's is_dir() is False on ELOOP where DirEntry.is_dir() raises: the listing follows pathlib."""
    entries = {e.name: e for e in DirectoryListings().entries(tree / "src")}
    assert aperture._entry_is_dir(entries["loop"]) is (tree / "src" / "loop").is_dir() is False
    assert aperture._entry_is_dir(entries["build"]) is True
    linked = {e.name: e for e in DirectoryListings().entries(tree)}["linked"]
    assert aperture._entry_is_dir(linked) is True  # follows the symlink, as pathlib does
    f = _filter(tree)
    assert _admitted(f, tree, "src/main.c")  # the loop does not break the probe of src/


def test_each_directory_is_listed_once(tree, monkeypatch):
    calls = []
    real = os.scandir

    def counting(path):
        calls.append(os.fspath(path))
        return real(path)

    monkeypatch.setattr(aperture.os, "scandir", counting)
    f = _filter(tree)
    for rel in ("src/main.c", "foo/foo.c", "libs/one/one.c", "libs/two/two.c", "docs/api/page0.html", "gen/a.c"):
        f.evaluate_path_integrity(tree / rel)
    assert calls and len(calls) == len(set(calls)), sorted(calls)


def test_failed_listing_raises_on_every_read(tmp_path):
    listings = DirectoryListings()
    for _ in range(2):
        with pytest.raises(FileNotFoundError):
            listings.entries(tmp_path / "missing")
        with pytest.raises(FileNotFoundError):
            listings.license_texts(tmp_path / "missing")


def test_detector_without_shared_listings_still_works(tree):
    assert VendorDirectoryDetector(tree).is_vendored("foo")
    assert not VendorDirectoryDetector(tree).is_vendored("src")


@pytest.mark.parametrize(
    ("name", "patterns"),
    [
        ("a.tmp", ["*.tmp"]),
        ("a.tmpx", ["*.tmp"]),
        ("src/x.c", ["src/*.c", "*.h"]),
        ("x.h", ["src/*.c", "*.h"]),
        ("build/", ["build/"]),
        ("[x].c", ["[[]x].c"]),
        ("ab", ["a?", "zz"]),
        ("abc", ["a?"]),
        ("", ["*"]),
        ("anything", []),
    ],
)
def test_fnmatch_set_matches_any_fnmatch(name, patterns):
    import fnmatch

    assert _FnmatchSet(patterns).match(name) == any(fnmatch.fnmatch(name, p) for p in patterns)


def test_relative_paths_match_pathlib(tree):
    f = _filter(tree)
    for p in (f.root, f.root / "src" / "main.c", f.root.parent / "elsewhere.c", f.root.parent / (f.root.name + "x")):
        try:
            want = p.relative_to(f.root).as_posix()
        except ValueError:
            want = p.as_posix()
        assert f._relative_posix(p, p.as_posix()) == want


def test_ignore_verdict_is_the_same_for_odd_spellings(tree):
    """Paths that are not plain relative POSIX paths take the pathlib route and agree with a fresh filter."""
    for rel in ("docs/api/page0.html", "./docs/api/page0.html", "docs//api/page0.html", "docs/api/", "."):
        warm, cold = _filter(tree), _filter(tree)
        warm._ignore_verdict("docs/api/inner/more.html")
        assert warm._ignore_verdict(rel) == cold._ignore_verdict(rel), rel
        assert warm._ignore_verdict(rel, is_dir=True) == cold._ignore_verdict(rel, is_dir=True), rel
