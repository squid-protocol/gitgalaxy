"""MATLAB `import` extraction and `+pkg` / `@Class` resolution tests."""

from __future__ import annotations

import time

from gitgalaxy.core.matlab_packages import blank_matlab_for_imports
from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_MATLAB = LANGUAGE_DEFINITIONS["matlab"]


REPO = {
    "+pkg/+sub/Widget.m": "classdef Widget\nend\n",
    "+pkg/helper.m": "function helper()\nend\n",
    "+pkg/@Scoped/Scoped.m": "classdef Scoped\nend\n",
    "+pkg/@Scoped/step.m": "function step(obj)\nend\n",
    "@Old/Old.m": "classdef Old\nend\n",
    "@Old/method.m": "function method(o)\nend\n",
    "ETS.m": "classdef ETS\nend\n",
    "+pkg/private/hidden.m": "function hidden()\nend\n",
    "private/local_only.m": "function local_only()\nend\n",
    # Stray top-level files sharing names with external roots must not capture stdlib/Java imports
    "java.m": "function java()\nend\n",
    "matlab.m": "function matlab()\nend\n",
    "t/test_suite.m": (
        "import pkg.sub.Widget\n"
        "  import pkg.helper;\n"
        "import pkg.sub.*\n"  # package wildcard (C7): no file, no edge
        "import ETS.*\n"  # class wildcard: static members of ETS.m
        "import ETS.make\n"  # static member: owner ETS.m
        "import Old.*\n"  # @Old/Old.m
        "import pkg.Scoped.step\n"  # +pkg/@Scoped/Scoped.m
        "import pkg.Widget pkg.helper\n"  # space-separated multi-arg
        "import matlab.unittest.TestCase\n"  # external despite matlab.m
        "import java.io.*\n"  # external despite java.m
        "import pkg.hidden\n"  # private/ helper: not importable
        "import local_only\n"  # private/ helper: not importable
        "% import ETS.*\n"
        "%{\nimport pkg.sub.Widget\n%}\n"
        "important = 1;\n"
        "import = 2;\n"
    ),
    "t/continued.m": (
        "A = B';\n"  # transpose quote must not swallow the following import
        "%{ inline comment, not a block opener\n"
        "import ...\n"
        "    pkg.sub.Widget ...\n"
        "    ETS.*\n"
    ),
}

EXPECTED = {
    ("t/test_suite.m", "+pkg/+sub/Widget.m"),
    ("t/test_suite.m", "+pkg/helper.m"),
    ("t/test_suite.m", "ETS.m"),
    ("t/test_suite.m", "@Old/Old.m"),
    ("t/test_suite.m", "+pkg/@Scoped/Scoped.m"),
    ("t/continued.m", "+pkg/+sub/Widget.m"),
    ("t/continued.m", "ETS.m"),
}


def _parsed(files: dict[str, str]) -> list[dict[str, object]]:
    rule = _MATLAB["rules"]["_dependency_capture"]
    return [
        {
            "path": rel,
            "lang_id": "matlab",
            "raw_imports": sorted(extract_raw_imports(rule, text, _MATLAB)),
            "functions": [],
            "classes": [],
        }
        for rel, text in files.items()
        if rel.endswith((".m", ".mlx"))
    ]


def _edges(tmp_path, files: dict[str, str]) -> set[tuple[str, str]]:
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    sensor = NetworkRiskSensor()
    sensor.root = str(tmp_path)
    return set(sensor.resolve_import_edges(_parsed(files)))


def test_matlab_package_and_class_imports_resolve_accurately(tmp_path):
    assert _edges(tmp_path, REPO) == EXPECTED


def test_matlab_flat_rosetta_imports_still_resolve(tmp_path):
    files = {
        "main.m": "import a\n",
        "a.m": "import b\n",
        "b.m": "function out = b()\nout = 1;\nend\n",
    }
    assert _edges(tmp_path, files) == {("main.m", "a.m"), ("a.m", "b.m")}


def test_matlab_nested_block_comments_and_strings_are_blanked():
    src = (
        "%{\n"
        "  %{\n"
        "    nested\n"
        "  %}\n"
        "  import fake.FromNestedBlock\n"
        "%}\n"
        "disp('import fake.FromSingleQuote')\n"
        'msg = "import fake.FromDoubleQuote";\n'
        "X = Y.'; % non-conjugate transpose\n"
        "import real.Pkg\n"
    )
    tokens = extract_raw_imports(_MATLAB["rules"]["_dependency_capture"], src, _MATLAB)
    assert tokens == {"real.Pkg"}


def test_matlab_blanker_preserves_newlines_and_scales_linearly():
    sample = "x = 'abc'; % comment\n%{\nblock\n%}\ny = A';\n"
    masked = blank_matlab_for_imports(sample)
    assert len(masked) == len(sample)
    assert masked.count("\n") == sample.count("\n")

    # Unclosed `%{` openers must run in single-pass O(N) time (#7792).
    payload = "%{\nunterminated\n" * 5000
    t0 = time.perf_counter()
    blank_matlab_for_imports(payload)
    assert time.perf_counter() - t0 < 1.0
