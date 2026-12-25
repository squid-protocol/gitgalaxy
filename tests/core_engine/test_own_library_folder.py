"""A directory named after a well-known library is first-party in that library's own repository.

`KNOWN_LIBRARY_NAMES` (#5464) excludes `zlib/`, `nlohmann/`, ... as vendored even without a license file. In the
library's own repository that dropped the whole project: libexpat's `expat/`, nlohmann/json's `include/nlohmann/`.
Shapes are taken from those repositories.
"""

import pytest

from gitgalaxy.core.aperture import VendorDirectoryDetector

CODE = "int f(void) { return 0; }\n"


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _vendored(root, rel):
    return VendorDirectoryDetector(root).is_vendored(rel)


# --- the root build file names the project ------------------------------------
@pytest.mark.parametrize(
    "manifest, text, library",
    [
        ("CMakeLists.txt", "cmake_minimum_required(VERSION 3.5)\nproject(nlohmann_json VERSION 3.12.0)\n", "nlohmann"),
        ("CMakeLists.txt", "PROJECT(RapidJSON CXX)\n", "rapidjson"),
        ("CMakeLists.txt", "project(\n  zlib\n  LANGUAGES C)\n", "zlib"),
        ("meson.build", "project('freetype2', 'c',\n  version: '2')\n", "freetype"),
        ("configure.ac", "AC_INIT([libexpat], [2.6])\n", "expat"),
        ("configure.in", "AC_INIT(FreeType, 2)\n", "freetype"),
        ("setup.py", "from setuptools import setup\nsetup(\n    version='1',\n    name='lz4',\n)\n", "lz4"),
        ("setup.cfg", "[metadata]\nversion = 1\nname = lz4\n", "lz4"),
        ("pyproject.toml", '[build-system]\nrequires = ["x"]\n\n[project]\nname = "lz4"\n', "lz4"),
        ("Cargo.toml", '[package]\nname = "zstd"\n', "zstd"),
        ("package.json", '{\n  "name": "rapidjson",\n  "version": "1"\n}\n', "rapidjson"),
    ],
)
def test_library_named_by_the_root_build_file_is_first_party(tmp_path, manifest, text, library):
    _write(tmp_path, {manifest: text, "tests/t.c": CODE, f"include/{library}/a.h": CODE})
    assert not _vendored(tmp_path, f"include/{library}")


@pytest.mark.parametrize(
    "manifest, text, library",
    [
        ("CMakeLists.txt", "project(eternity)\n# project(zlib)\nadd_subdirectory(zlib)\n", "zlib"),
        ("CMakeLists.txt", "#project(zlib)\n", "zlib"),
        # python-zstandard really bundles upstream's zstd/
        ("setup.py", "ext = Extension(name='zstd')\nsetup(name='zstandard', ext_modules=[ext])\n", "zstd"),
        ("pyproject.toml", '[project]\nname = "app"\n\n[tool.x]\nname = "lz4"\n', "lz4"),
        ("package.json", '{"dependencies": {"name": "lz4"}, "name": "app"}', "lz4"),
        ("Cargo.toml", '[package]\nname = "app"\n\n[[bin]]\nname = "zstd"\n', "zstd"),
        ("CMakeLists.txt", "project(zlibrary)\n", "zlib"),
        ("package.json", '{"name": "lz-string"}', "lz4"),
        ("setup.py", "setup(name='sqlite-utils')\n", "sqlite3"),
    ],
)
def test_library_bundled_by_another_project_stays_vendored(tmp_path, manifest, text, library):
    _write(tmp_path, {manifest: text, "src/main.c": CODE, f"{library}/a.c": CODE})
    assert _vendored(tmp_path, library)


def test_only_the_projects_own_library_is_kept(tmp_path):
    _write(tmp_path, {"CMakeLists.txt": "project(freetype C)\n", "include/freetype/f.h": CODE, "src/bzip2/b.c": CODE})
    assert not _vendored(tmp_path, "include/freetype")
    assert _vendored(tmp_path, "src/bzip2")


# --- no source outside the directory ------------------------------------------
def test_directory_holding_all_the_source_is_first_party(tmp_path):
    """libexpat before 2023: everything in expat/, no root license, CI scripts and data beside it."""
    _write(
        tmp_path,
        {"expat/lib/xmlparse.c": CODE, "expat/COPYING": "MIT\n", ".travis.sh": "ls\n", ".ci/a.py": "x = 1\n"},
    )
    _write(tmp_path, {"README.md": "# expat\n", "testdata/largefiles/a.txt": "x\n", "htdocs/index.html": "<p>\n"})
    _write(tmp_path, {"appveyor.yml": "version: 1\n", "htdocs/Makefile": "all:\n"})  # config and glue host nothing
    assert not _vendored(tmp_path, "expat")


@pytest.mark.parametrize("host", ["main.c", "src/main.c", "app/deep/er/main.py", "libpng/png.c", "run.sh"])
def test_any_host_source_makes_it_a_bundled_copy(tmp_path, host):
    _write(tmp_path, {"zlib/inflate.c": CODE, host: CODE})
    assert _vendored(tmp_path, "zlib")


@pytest.mark.parametrize("files", [{}, {"zlib/README.md": "x\n", "zlib/Makefile": "all:\n"}])
def test_a_folder_without_source_of_its_own_proves_nothing(tmp_path, files):
    (tmp_path / "zlib").mkdir()
    _write(tmp_path, files)
    assert _vendored(tmp_path, "zlib")


def test_nested_library_is_never_the_only_source(tmp_path):
    _write(tmp_path, {"src/zlib/inflate.c": CODE})
    assert _vendored(tmp_path, "src/zlib")


def test_the_checkout_directory_name_is_no_proof(tmp_path):
    root = tmp_path / "zlib"
    _write(root, {"zlib/inflate.c": CODE, "main.c": CODE})
    assert _vendored(root, "zlib")
