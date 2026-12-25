"""#11127 (#10715): an import that names a declaration by package reaches the file whose `package` / `namespace`
header says so, whatever directory holds it (Kotlin `import util.topRun` from `Util/Helper.kt`, PHP
`use function Util\\helper`). Only a top-level declaration: never a method, an external name or a test's helper."""

import pytest

from gitgalaxy.core.network_risk_sensor import PACKAGE_HEADER_PREFIX, NetworkRiskSensor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _file(path, lang="kotlin", package=None, funcs=(), methods=(), declared=(), imports=()):
    functions = [{"name": n} for n in funcs] + [{"name": n, "parent_class_name": "Helper"} for n in methods]
    return {
        "path": path,
        "lang_id": lang,
        "functions": functions,
        "declared_names": [*declared, *([PACKAGE_HEADER_PREFIX + package] if package else [])],
        "raw_imports": list(imports),
    }


def _edges(importer, token, *others, lang="kotlin"):
    main = _file(importer, lang, imports=[token])
    edges = NetworkRiskSensor()._resolve_edges([main, *others])
    return sorted(dst for src, dst in edges if src == importer)


def test_a_header_stands_for_the_directory():
    helper = _file("Util/Helper.kt", package="util", funcs=["topRun"], declared=["limit"])
    assert _edges("App/Main.kt", "util.topRun", helper) == ["Util/Helper.kt"]
    assert _edges("App/Main.kt", "util.limit", helper) == ["Util/Helper.kt"]
    assert _edges("App/Main.kt", "other.topRun", helper) == []


def test_every_overload_file_of_the_package_is_linked():
    files = [_file(f"src/{n}.kt", package="a.b", funcs=["fmt"]) for n in ("Ints", "Longs")]
    assert _edges("App.kt", "a.b.fmt", *files) == ["src/Ints.kt", "src/Longs.kt"]


def test_a_mirroring_directory_is_preferred():
    mirrored = _file("util/A.kt", package="util", funcs=["topRun"])
    elsewhere = _file("Other/B.kt", package="util", funcs=["topRun"])
    assert _edges("App.kt", "util.topRun", mirrored, elsewhere) == ["util/A.kt"]


@pytest.mark.parametrize(
    "other",
    [
        _file("Util/Helper.kt", package="util", methods=["topRun"]),  # a method, not a top-level function
        _file("Util/Helper.kt", "java", package="util", funcs=["topRun"]),  # another language
        _file("Util/Helper.kt", funcs=["topRun"]),  # no header
        _file("src/test/kotlin/Helper.kt", package="util", funcs=["topRun"]),  # a test's helper
    ],
)
def test_no_edge_without_importable_production_evidence(other):
    assert _edges("App/Main.kt", "util.topRun", other) == []


def test_php_reads_the_namespace_header_only():
    funcs = _file("src/x/funcs.php", "php", package="App\\Util", funcs=["helper"], declared=["LIMIT"])
    for token in ("App\\Util\\helper", "\\App\\Util\\helper", "App\\Util\\LIMIT"):
        assert _edges("app/Main.php", token, funcs, lang="php") == ["src/x/funcs.php"]
    assert _edges("app/Main.php", "Vendor\\Util\\helper", funcs, lang="php") == []
    # a `require` path is no namespace name, and a mirroring directory is no evidence against the header
    decoy = _file("App/Util/other.php", "php", package="Elsewhere", funcs=["helper", "php"])
    assert _edges("app/Main.php", "App\\Util\\helper", decoy, lang="php") == []
    assert _edges("app/Main.php", "App/Util.php", decoy, lang="php") == []


@pytest.mark.parametrize(
    "lang,code,header",
    [
        ("kotlin", '@file:JvmName("U")\n\npackage a.b.util\n\nfun f() {}\n', ["a.b.util"]),
        ("kotlin", "val packageName = 1\n", []),
        ("php", "<?php\nnamespace App\\Util;\n", ["App\\Util"]),
        ("php", "<?php namespace App {\n}\n", ["App"]),
        ("php", "<?php\n$x = namespace\\helper();\n", []),
        # two blocks: the scan records a header only for a file with exactly one, and it names a namespace
        ("php", "<?php\nnamespace {\n}\nnamespace Ssl {\n}\n", ["", "Ssl"]),
    ],
)
def test_header_capture(lang, code, header):
    assert LANGUAGE_DEFINITIONS[lang]["package_header_capture"].findall(code) == header
