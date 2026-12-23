"""Tests for --include-vendor mode in ApertureFilter, GuideStarLens, and GalaxyScope CLI."""

import os
import shutil
from pathlib import Path

import pytest

from gitgalaxy.core.aperture import ApertureFilter
from gitgalaxy.core.guidestar_lens import GuideStarLens
from gitgalaxy.metrics.chronometer import Chronometer
from gitgalaxy.standards.config_resolver import resolve_config
from gitgalaxy.standards.gitgalaxy_config import (
    APERTURE_CONFIG,
    GUIDESTAR_CONFIG,
    VENDOR_IGNORED_DIRECTORIES,
)
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

GPL = "GNU GENERAL PUBLIC LICENSE\nVersion 2, June 1991\n"
ZLIB = "This software is provided 'as-is', without any express or implied warranty.\n"
CODE = "int helper_fn(int x) {\n    if (x < 0) return -1;\n    return x + 1;\n}\n"


def _write(path: Path, text: str = CODE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _include_vendor_aperture_cfg() -> dict:
    cfg = dict(APERTURE_CONFIG)
    cfg["INCLUDE_VENDOR"] = True
    cfg["IGNORED_DIRECTORIES"] = {
        d for d in cfg.get("IGNORED_DIRECTORIES", set()) if d.lower() not in VENDOR_IGNORED_DIRECTORIES
    }
    cfg["VENDOR_MINIFICATION_PATHS"] = [p for p in cfg.get("VENDOR_MINIFICATION_PATHS", []) if p != "/vendor/"]
    return cfg


@pytest.fixture
def vendor_repo(tmp_path: Path) -> Path:
    _write(tmp_path / "LICENSE", GPL)
    _write(tmp_path / "src/main.c")
    _write(tmp_path / "vendor/miniz/miniz.c")
    _write(tmp_path / "third_party/expat/xmlparse.c")
    _write(tmp_path / "thirdparty/libpng/png.c")
    _write(tmp_path / "3rdparty/cjson/cjson.c")
    _write(tmp_path / "SDL2-2.32.10/LICENSE.txt", ZLIB)
    _write(tmp_path / "SDL2-2.32.10/src/sdl_video.c")
    # Noise directories that MUST stay ignored even with --include-vendor
    _write(tmp_path / "node_modules/pkg/index.js", "export const x = 1;\n")
    _write(tmp_path / ".git/hooks/pre-commit.py", "print('hook')\n")
    _write(tmp_path / "build/generated.c")
    _write(tmp_path / "dist/bundle.js", "console.log(1);\n")
    return tmp_path


@pytest.mark.parametrize(
    "rel",
    [
        "vendor/miniz/miniz.c",
        "third_party/expat/xmlparse.c",
        "thirdparty/libpng/png.c",
        "3rdparty/cjson/cjson.c",
        "SDL2-2.32.10/src/sdl_video.c",
    ],
)
def test_include_vendor_admits_vendored_paths(vendor_repo: Path, rel: str):
    default_af = ApertureFilter(vendor_repo, LANGUAGE_DEFINITIONS, APERTURE_CONFIG)
    assert not default_af.evaluate_path_integrity(vendor_repo / rel)[0], f"default should skip {rel}"

    iv_af = ApertureFilter(vendor_repo, LANGUAGE_DEFINITIONS, _include_vendor_aperture_cfg())
    assert iv_af.evaluate_path_integrity(vendor_repo / rel)[0], f"--include-vendor should admit {rel}"


@pytest.mark.parametrize(
    "rel",
    [
        "node_modules/pkg/index.js",
        ".git/hooks/pre-commit.py",
        "build/generated.c",
        "dist/bundle.js",
    ],
)
def test_include_vendor_still_ignores_build_vcs_and_package_trees(vendor_repo: Path, rel: str):
    iv_af = ApertureFilter(vendor_repo, LANGUAGE_DEFINITIONS, _include_vendor_aperture_cfg())
    assert not iv_af.evaluate_path_integrity(vendor_repo / rel)[0], f"{rel} must remain ignored"


def test_guidestar_lens_walks_vendored_dirs_when_include_vendor_enabled(vendor_repo: Path):
    _write(vendor_repo / "README.md", "# Root documentation\n" * 20)
    _write(vendor_repo / "third_party/expat/README.md", "# Expat documentation\n" * 20)
    _write(vendor_repo / "SDL2-2.32.10/README.md", "# SDL2 documentation\n" * 20)
    _write(vendor_repo / "node_modules/pkg/README.md", "# Pkg documentation\n" * 20)

    default_gs = GuideStarLens(str(vendor_repo), guidestar_config=GUIDESTAR_CONFIG)
    default_gs._calculate_documentation_coverage()
    assert "__root__" in default_gs.documentation_coverage
    assert "third_party/expat" not in default_gs.documentation_coverage
    assert "SDL2-2.32.10" not in default_gs.documentation_coverage

    iv_gs_cfg = dict(GUIDESTAR_CONFIG)
    iv_gs_cfg["INCLUDE_VENDOR"] = True
    iv_gs_cfg["IGNORED_DIRECTORIES"] = _include_vendor_aperture_cfg()["IGNORED_DIRECTORIES"]
    iv_gs = GuideStarLens(str(vendor_repo), guidestar_config=iv_gs_cfg)
    iv_gs._calculate_documentation_coverage()
    assert "__root__" in iv_gs.documentation_coverage
    assert "third_party/expat" in iv_gs.documentation_coverage
    assert "SDL2-2.32.10" in iv_gs.documentation_coverage
    assert "node_modules/pkg" not in iv_gs.documentation_coverage


@pytest.mark.parametrize("include_vendor, oldest", [(False, 2000.0), (True, 1000.0)])
def test_date_bounds_without_git_cover_the_files_the_scan_admits(
    vendor_repo: Path, include_vendor: bool, oldest: float
):
    """No git history: the project's dates come from a file walk, which must see what the scan sees."""
    shutil.rmtree(vendor_repo / ".git")
    for path in vendor_repo.rglob("*"):
        if path.is_file():
            os.utime(path, (2000.0, 2000.0))
    os.utime(vendor_repo / "SDL2-2.32.10/src/sdl_video.c", (1000.0, 1000.0))
    os.utime(vendor_repo / "node_modules/pkg/index.js", (500.0, 500.0))  # never admitted, so never counted
    config = resolve_config()
    if include_vendor:
        config.APERTURE_CONFIG.update(_include_vendor_aperture_cfg())  # in place, as the CLI does
    chrono = Chronometer(vendor_repo, resolved_config=config)
    chrono.is_git_enabled = False
    chrono.repo_min_time = chrono.repo_max_time = 0.0
    chrono._determine_commit_bounds()
    assert (chrono.repo_min_time, chrono.repo_max_time) == (oldest, 2000.0)
