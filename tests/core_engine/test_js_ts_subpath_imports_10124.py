"""#10124: package.json `imports` aliases (`#utils`) and loader calls with type arguments."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor  # noqa: E402
from gitgalaxy.core.package_self_reference import Package, import_targets  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

JS = "javascript"
TS = "typescript"


def _imports(lang: str, source: str) -> list[str]:
    pattern = LANGUAGE_DEFINITIONS[lang]["rules"]["_dependency_capture"]
    return sorted(m.group(m.lastindex) for m in pattern.finditer(source) if m.lastindex)


@pytest.mark.parametrize(
    ("specifier", "expected"),
    [
        ("#utils", ["./src/helpers/u.js"]),
        ("#internal/a", ["./src/internal/a.js"]),
        ("#internal/deep/b", ["./src/deep/b.js"]),
        ("#cond", ["./node.js", "./web.js"]),
        ("#list", ["./first.js", "./second.js"]),
        ("#dep", ["left-pad"]),
        ("#nope", None),
        ("#internal/*", ["./src/internal/*.js"]),
    ],
)
def test_import_targets_exact_key_longest_pattern_and_conditions(specifier, expected):
    pkg = Package(
        "",
        {
            "imports": {
                "#utils": "./src/helpers/u.js",
                "#internal/*": "./src/internal/*.js",
                "#internal/deep/*": "./src/deep/*.js",
                "#cond": {"node": "./node.js", "default": "./web.js"},
                "#list": ["./first.js", "./second.js"],
                "#dep": "left-pad",
            }
        },
    )
    assert import_targets(pkg, specifier) == expected


@pytest.mark.parametrize("manifest", [{}, {"imports": "./x.js"}, {"imports": ["./x.js"]}, {"imports": None}])
def test_a_manifest_with_no_imports_table_declares_nothing(manifest):
    assert import_targets(Package("", manifest), "#x") is None


def _graph(tmp_path, manifests: dict[str, str], files: dict[str, str], specifier: str, importer: str):
    for path, text in {**manifests, **files}.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    records = [
        {
            "path": path,
            "name": Path(path).name,
            "lang_id": TS if path.endswith(".ts") else JS,
            "raw_imports": [specifier] if path == importer else [],
        }
        for path in files
    ]
    sensor = NetworkRiskSensor()
    sensor.root = str(tmp_path)
    return sorted(dst for src, dst in sensor.resolve_import_edges(records) if src == importer)


MANIFEST = json.dumps(
    {
        "imports": {
            "#utils": "./src/helpers/u.js",
            "#lib/*": "./src/lib/*.js",
            "#vendor": "left-pad",
            "#gone": "./dist/gone.js",
            "#up": "./../outside.js",
        }
    }
)
FILES = {
    "src/app.ts": "export const a = 1;\n",
    "src/helpers/u.ts": "export const u = 1;\n",
    "src/lib/deep/x.js": "export const x = 1;\n",
    "src/vendor.js": "export const v = 1;\n",
    "src/other/thing.js": "export const t = 1;\n",
}


@pytest.mark.parametrize(
    ("specifier", "expected"),
    [
        ("#utils", ["src/helpers/u.ts"]),  # the `.js` target's `.ts` source
        ("#lib/deep/x", ["src/lib/deep/x.js"]),
        ("#vendor", []),  # another package: `src/vendor.js` is not it
        ("#gone", []),  # a target that was not scanned
        ("#up", []),  # a target outside the package
        ("#other/thing", ["src/other/thing.js"]),  # undeclared: the alias is still read by its path
        ("#undeclared", []),
    ],
)
def test_an_alias_resolves_to_the_file_the_manifest_declares(tmp_path, specifier, expected):
    assert _graph(tmp_path, {"package.json": MANIFEST}, FILES, specifier, "src/app.ts") == expected


def test_the_nearest_manifest_decides(tmp_path):
    manifests = {
        "package.json": json.dumps({"imports": {"#u": "./root.js"}}),
        "packages/a/package.json": json.dumps({"imports": {"#u": "./own.js"}}),
    }
    files = {
        "root.js": "export const r = 1;\n",
        "packages/a/own.js": "export const o = 1;\n",
        "packages/a/src/app.js": "export const a = 1;\n",
    }
    assert _graph(tmp_path, manifests, files, "#u", "packages/a/src/app.js") == ["packages/a/own.js"]


def test_a_malformed_manifest_declares_nothing(tmp_path):
    assert _graph(tmp_path, {"package.json": "{"}, FILES, "#utils", "src/app.ts") == []


@pytest.mark.parametrize("lang", [JS, TS])
@pytest.mark.parametrize(
    "source",
    [
        'import u from "#utils";\n',
        'export * from "#utils";\n',
        'const u = require("#utils");\n',
        'const u = await import("#utils");\n',
    ],
)
def test_every_load_form_reads_the_alias(lang, source):
    assert _imports(lang, source) == ["#utils"]


@pytest.mark.parametrize(
    "callee",
    ["require", "jest.requireActual", "jest.requireMock", "vi.importActual", "vi.importMock", "vi.requireActual"],
)
@pytest.mark.parametrize(
    "type_args",
    [
        "<Mod>",
        "<A | B[]>",
        "<Record<string, Array<Set<X>>>>",
        "<{ a: string; b: () => void }>",
        "<typeof Mod, (x: number) => string>",
        "<\n  Mod\n>",
    ],
)
def test_a_loader_with_type_arguments_is_a_load(callee, type_args):
    assert _imports(TS, f'const m = {callee}{type_args}("./m");\n') == ["./m"]


def test_the_type_import_and_the_loaded_file_are_both_read():
    source = 'const m = await vi.importActual<typeof import("./types")>("./m");\n'
    assert _imports(TS, source) == ["./m", "./types"]


@pytest.mark.parametrize(
    "source",
    [
        'a.require<T>("./m");\n',
        'this.#require<T>("./m");\n',
        'other.requireActual<T>("./m");\n',
        'jest.mock<T>("./m");\n',
        'const x = require < limit && limit > ("./m").length;\n',
        "require<T>(name);\n",
    ],
)
def test_other_calls_with_type_arguments_are_not_loads(source):
    assert _imports(TS, source) == []


@pytest.mark.parametrize("unit", ["require<", "require<a<", "require<(", "vi.importActual<=>", "require<a>"])
def test_unclosed_type_arguments_do_not_backtrack(unit):
    pattern = LANGUAGE_DEFINITIONS[TS]["rules"]["_dependency_capture"]
    source = unit * 3000
    assert_cpu_below(lambda: list(pattern.finditer(source)), 1.0, what="unclosed type arguments")
