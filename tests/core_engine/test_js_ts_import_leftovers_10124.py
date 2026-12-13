"""#10124: spaced member loaders, `importScripts` argument comments, build-output package targets, and the referee."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import import_graph_accuracy as iga
from _timing import assert_cpu_below

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.core.prism import Prism
from gitgalaxy.core.template_holes import blank_import_text
from gitgalaxy.galaxyscope import LEXICAL_FAMILY_HEURISTICS, extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

JS, TS = "javascript", "typescript"
LANGS = [JS, TS]


def _imports(lang: str, source: str) -> list:
    """The specifiers a real scan reads: comments split off, then the capture over the blanked code."""
    code = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, lang)["code_stream"]
    definition = LANGUAGE_DEFINITIONS[lang]
    capture = definition["rules"]["_dependency_capture"]
    return sorted(extract_raw_imports(capture, blank_import_text(code), definition))


GAPS = [" . ", " .", ". ", ".\n    ", "\n    . ", ". /* c */ "]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("gap", GAPS)
@pytest.mark.parametrize("loader", ["require", "import", "importScripts"])
def test_a_spaced_member_is_not_a_load(lang, gap, loader):
    assert _imports(lang, f'loader{gap}{loader}("./x");\n') == []


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "source",
    [
        'this.deps . require("./x");\n',
        'make() . require("./x");\n',
        'a.module . require("./x");\n',
        'loader?. require("./x");\n',
        'loader . createRequire(import.meta.url)("./x");\n',
        'loader. jest.requireActual("./x");\n',
        'loader.\n  vi.importActual("./x");\n',
    ],
)
def test_other_spaced_members_are_not_loads(lang, source):
    assert _imports(lang, source) == []


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "source",
    [
        'module . require("./x");\n',
        'module\n  .require("./x");\n',
        'window.\n  require("./x");\n',
        'require.main . require("./x");\n',
        'process.mainModule\n.require("./x");\n',
        'System . import("./x");\n',
        'self\n  . importScripts("./x");\n',
        'const a = [... require("./x")];\n',
        'const a = [...\n  require("./x")];\n',
        'count = 1.\nrequire("./x");\n',
    ],
)
def test_hosts_spreads_and_number_dots_still_load(lang, source):
    assert _imports(lang, source) == ["./x"]


def test_blanking_keeps_offsets_and_lines():
    source = 'module\n  .require("./a"); loader .\n require("./b");\n'
    out = blank_import_text(source)
    assert len(out) == len(source) and out.count("\n") == source.count("\n")


@pytest.mark.parametrize("unit", [". \n", " ", ".", "a . require "])
def test_long_runs_are_read_once(unit):
    source = "require" + unit * 20000
    assert_cpu_below(lambda: blank_import_text(source), 1.0, what="spaced member scan")


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "source",
    [
        'importScripts("./a.js", /* b */ "./b.js");\n',
        'importScripts(\n  "./a.js", // first\n  "./b.js"\n);\n',
        'self.importScripts("./a.js" /* a */, "./b.js" /* b */);\n',
    ],
)
def test_comments_between_import_scripts_arguments(lang, source):
    assert _imports(lang, source) == ["./a.js", "./b.js"]


BUILD = {"compilerOptions": {"outDir": "./dist", "rootDir": "./src"}}
FILES = {"app.ts": "export const a = 1;\n", "src/u.ts": "export const u = 1;\n"}


def _write(tmp_path: Path, files: dict) -> None:
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _edges(tmp_path: Path, manifests: dict, files: dict, specifier: str, importer: str = "app.ts") -> list:
    _write(tmp_path, {**{name: json.dumps(data) for name, data in manifests.items()}, **files})
    records = [
        {
            "path": name,
            "name": Path(name).name,
            "lang_id": TS if name.endswith(".ts") else JS,
            "raw_imports": [specifier] if name == importer else [],
        }
        for name in files
    ]
    sensor = NetworkRiskSensor()
    sensor.root = str(tmp_path)
    return sorted(target for source, target in sensor.resolve_import_edges(records) if source == importer)


def _referee(tmp_path: Path, files: dict, specifier: str, importer: str = "app.ts") -> list:
    group = iga.Group(files, tmp_path)
    source = f'import x from "{specifier}";\n'.encode()
    return sorted(set().union(*iga.js_imports(TS)(source, importer, group)))


DECLARATIONS = [
    ({"imports": {"#u": "./dist/u.js"}}, "#u"),
    ({"imports": {"#lib/*": "./dist/*.js"}}, "#lib/u"),
    ({"name": "pkg", "exports": {"./u": "./dist/u.js"}}, "pkg/u"),
]


@pytest.mark.parametrize(("manifest", "specifier"), DECLARATIONS)
def test_a_build_output_target_is_its_source(tmp_path, manifest, specifier):
    manifests = {"package.json": manifest, "tsconfig.json": BUILD}
    assert _edges(tmp_path, manifests, FILES, specifier) == ["src/u.ts"]
    assert _referee(tmp_path, FILES, specifier) == ["src/u.ts"]


def test_main_in_the_output_directory_of_a_directory_import(tmp_path):
    manifests = {"lib/package.json": {"main": "dist/u.js"}, "lib/tsconfig.json": BUILD}
    files = {"app.ts": "export const a = 1;\n", "lib/src/u.ts": "export const u = 1;\n"}
    assert _edges(tmp_path, manifests, files, "./lib/") == ["lib/src/u.ts"]


def test_the_build_directories_are_inherited(tmp_path):
    manifests = {
        "package.json": {"imports": {"#u": "./dist/u.js"}},
        "config/base.json": {"compilerOptions": {"outDir": "../dist", "rootDir": "../src"}},
        "tsconfig.json": {"extends": "./config/base"},
    }
    assert _edges(tmp_path, manifests, FILES, "#u") == ["src/u.ts"]
    assert _referee(tmp_path, FILES, "#u") == ["src/u.ts"]


@pytest.mark.parametrize(
    "options",
    [{"outDir": "./dist"}, {"rootDir": "./src"}, {"outDir": "./build", "rootDir": "./src"}],
)
def test_nothing_is_inferred(tmp_path, options):
    # `#api` shares no name with `u.ts`, so the alias-path fallback cannot find it either
    manifests = {"package.json": {"imports": {"#api": "./dist/u.js"}}, "tsconfig.json": {"compilerOptions": options}}
    assert _edges(tmp_path, manifests, FILES, "#api") == []
    assert _referee(tmp_path, FILES, "#api") == []


def test_a_scanned_output_file_wins(tmp_path):
    manifests = {"package.json": {"imports": {"#u": "./dist/u.js"}}, "tsconfig.json": BUILD}
    files = {**FILES, "dist/u.js": "export const u = 1;\n"}
    assert _edges(tmp_path, manifests, files, "#u") == ["dist/u.js"]
    assert _referee(tmp_path, files, "#u") == ["dist/u.js"]


@pytest.mark.parametrize(
    ("specifier", "expected"),
    [("#a", ["exact.ts"]), ("#lib/deep/x", ["deep/x.ts"]), ("#lib/y", ["lib/y.ts"]), ("#gone", []), ("fs", [])],
)
def test_the_referee_reads_imports_aliases_as_the_engine_does(tmp_path, specifier, expected):
    manifest = {"imports": {"#a": "./exact.ts", "#lib/*": "./lib/*.ts", "#lib/deep/*": "./deep/*.ts"}}
    files = {name: "export const v = 1;\n" for name in ("app.ts", "exact.ts", "deep/x.ts", "lib/y.ts")}
    assert _edges(tmp_path, {"package.json": manifest}, files, specifier) == expected
    assert _referee(tmp_path, files, specifier) == expected
