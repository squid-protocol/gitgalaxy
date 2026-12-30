# ==============================================================================
# GitGalaxy Core: Path Roles (#12437)
#
# PURPOSE:
# The one answer, for the time-management channels (#11518), to "is this file a
# test?" and "is this file production code?". `dispatch_role.py`, `clock_card.py`
# and `deadline_propagation.py` each kept a list of their own, and the lists
# disagreed.
#
# Reads the path only, never the file. The name is judged as a whole word, in the
# spelling the ecosystem uses, so `latest/`, `contest.c` and `Attest.java` are
# production code.
#
# Not for the import and call resolvers (`network_risk_sensor.py` and its
# language modules, `call_resolver.py`, `dead_code.py`), whose lists decide graph
# edges, nor for `import_policy_gate.py`, which ignores file names on purpose so
# that a payload cannot hide behind one (#8432).
# ==============================================================================
from __future__ import annotations

import re

_TEST_DIRS: frozenset[str] = frozenset({"__tests__", "spec", "specs", "test", "testdata", "testing", "tests"})

# Example, benchmark, documentation and fixture directories: not tests, and not production either.
_OTHER_NON_PROD_DIRS: frozenset[str] = frozenset(
    {
        "bench",
        "benchmark",
        "benchmarks",
        "demo",
        "demos",
        "doc",
        "docs",
        "example",
        "examples",
        "fixture",
        "fixtures",
        "mock",
        "mocks",
        "sample",
        "samples",
        "sandbox",
    }
)

# A test module or project: `android-test`, `okhttp-testing-support`, `test_utils`, `Acme.Orders.Tests`.
_DIR_WORDS = re.compile(r"[-_.]")
_TEST_WORDS: frozenset[str] = frozenset({"test", "tests", "testing"})
# An A/B test is a product feature.
_AB_TEST = re.compile(r"(?:^|[-_.])(?:ab|a[-_]b|split)[-_.]test(?:s|ing)?(?:$|[-_.])")

# A Gradle source set, which is always a child of `src`: `jvmTest`, `androidUnitTest`, `testFixtures`, `testDebug`.
_SOURCE_SET = re.compile(r"[a-z0-9]Tests?$|^test[A-Z]")
# An Xcode test target, anywhere: `AlamofireTests`, `AppUITests`.
_TESTS_TARGET = re.compile(r"[A-Za-z0-9]Tests$")

_STEM_ALONE: frozenset[str] = frozenset({"test", "tests", "spec", "specs"})
# `foo_test.cc`, `gc-test.cs`, `IList.Generic.Tests.cs`.
_WORD_TEST = re.compile(r"[-_.](?:test|tests|unittest|unittests)$")
# `foo_spec` is a test only where the test runner says so: `pod_spec.go` and `job_spec.py` are not.
_SNAKE_SPEC_EXTS: frozenset[str] = frozenset(
    {"coffee", "cr", "cjs", "exs", "js", "jsx", "lua", "mjs", "rb", "ts", "tsx"}
)
# `FooTest` where a file is named for the class it holds.
_CAMEL_TEST = re.compile(r"[A-Za-z0-9]Tests?$")
_CAMEL_TEST_EXTS: frozenset[str] = frozenset(
    {
        "cc",
        "cpp",
        "cs",
        "cxx",
        "fs",
        "groovy",
        "h",
        "hpp",
        "java",
        "kt",
        "kts",
        "m",
        "mm",
        "php",
        "scala",
        "swift",
        "vb",
    }
)


def _split(path: str) -> tuple[list[str], str]:
    parts = [p for p in (path or "").replace("\\", "/").split("/") if p]
    return (parts[:-1], parts[-1]) if parts else ([], "")


def _is_test_dir(name: str, parent: str) -> bool:
    low = name.lower()
    if low in _TEST_DIRS or _TESTS_TARGET.search(name):
        return True
    if parent == "src" and _SOURCE_SET.search(name):
        return True
    return not _TEST_WORDS.isdisjoint(_DIR_WORDS.split(low)) and not _AB_TEST.search(low)


def _is_test_name(name: str) -> bool:
    low = name.lower()
    if low.startswith("test_") or ".test." in low or ".spec." in low:
        return True
    stem, _, ext = name.rpartition(".")
    if not stem:
        stem, ext = name, ""
    low_stem, ext = stem.lower(), ext.lower()
    return (
        low_stem in _STEM_ALONE
        or (bool(_WORD_TEST.search(low_stem)) and not _AB_TEST.search(low_stem))
        or (ext in _SNAKE_SPEC_EXTS and low_stem.endswith("_spec"))
        or (ext in _CAMEL_TEST_EXTS and bool(_CAMEL_TEST.search(stem)))
    )


def is_test_path(path: str) -> bool:
    """True when *path* is test code, by its directories or by its file name."""
    dirs, name = _split(path)
    if any(_is_test_dir(d, dirs[i - 1] if i else "") for i, d in enumerate(dirs)):
        return True
    return _is_test_name(name)


def is_non_production_path(path: str) -> bool:
    """True when *path* is a test, example, sample, benchmark, documentation or fixture file."""
    dirs, name = _split(path)
    if any(d.lower() in _OTHER_NON_PROD_DIRS for d in dirs):
        return True
    return name.rpartition(".")[0].lower() in {"bench", "benchmark"} or is_test_path(path)
