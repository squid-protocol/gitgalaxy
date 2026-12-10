"""#10124: JS/TS specifiers that name a file by a Node / TypeScript lookup rule (IMP-JS-029, IMP-TS-017, IMP-TS-019):
directory spellings, declaration files and tsconfig / jsconfig path mappings."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.core.tsconfig_paths import parse_jsonc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_cpu_below

_LANGS = {".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript"}


def _edges(root: Path, files: dict[str, str], importer: str, spec: str) -> list[str]:
    """The files `importer`'s import of `spec` draws an edge to; `files` maps a path to its text (configs are read)."""
    records = []
    for path, text in {importer: "", **files}.items():
        full = root / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(text, encoding="utf-8")
        if not path.endswith(".json"):
            records.append(
                {
                    "path": path,
                    "name": Path(path).name,
                    "lang_id": _LANGS.get(Path(path).suffix, "javascript"),
                    "raw_imports": [spec] if path == importer else [],
                }
            )
    sensor = NetworkRiskSensor()
    sensor.root = str(root)
    return sorted(dst for src, dst in sensor.resolve_import_edges(records) if src == importer)


def _check(tmp_path: Path, files: str, importer: str, spec: str, want: str | None, texts: dict | None = None) -> None:
    everything = {**dict.fromkeys(files.split(), ""), **(texts or {})}
    assert _edges(tmp_path, everything, importer, spec) == ([want] if want else [])


@pytest.mark.parametrize(
    "files, importer, spec, want",
    [
        ("index.js", "app.js", ".", "index.js"),
        ("index.ts", "app.ts", "./", "index.ts"),
        ("lib/index.js", "lib/app.js", ".", "lib/index.js"),
        ("lib/index.ts", "lib/a/app.ts", "..", "lib/index.ts"),
        ("lib/index.ts", "lib/a/app.ts", "../", "lib/index.ts"),
        ("index.js", "a/b/app.js", "../..", "index.js"),
        # the directory, never the file beside it
        ("lib.js lib/index.js", "lib/app.js", ".", "lib/index.js"),
        ("lib.js lib/index.js", "app.js", "./lib/", "lib/index.js"),
        ("lib.js lib/index.js", "app.js", "./lib", "lib.js"),
        # no entry, or the importer is the entry: no edge, and no name search
        ("other/index.js", "lib/app.js", ".", None),
        ("lib.js", "lib/app.js", ".", None),
        ("", "index.js", ".", None),
    ],
)
def test_directory_spellings(tmp_path, files, importer, spec, want):
    _check(tmp_path, files, importer, spec, want)


@pytest.mark.parametrize("spec", [".", "./pkg", "./pkg/"])
def test_a_directory_takes_its_manifest_entry_before_its_index(tmp_path, spec):
    importer = "pkg/app.js" if spec == "." else "app.js"
    manifest = {"pkg/package.json": '{"main": "src/main.js"}'}
    _check(tmp_path, "pkg/index.js pkg/src/main.js", importer, spec, "pkg/src/main.js", manifest)


def test_a_manifest_entry_that_is_not_scanned_leaves_the_index(tmp_path):
    manifest = {"pkg/package.json": '{"main": "dist/main.js"}'}
    _check(tmp_path, "pkg/index.js", "app.js", "./pkg", "pkg/index.js", manifest)


@pytest.mark.parametrize(
    "files, importer, spec, want",
    [
        ("types.d.ts", "app.ts", "./types", "types.d.ts"),
        ("types.d.mts", "app.ts", "./types", "types.d.mts"),
        ("types.d.cts", "app.ts", "./types", "types.d.cts"),
        ("types.d.ts", "app.tsx", "./types.js", "types.d.ts"),
        ("types.d.mts", "app.ts", "./types.mjs", "types.d.mts"),
        ("types.d.cts", "app.ts", "./types.cjs", "types.d.cts"),
        ("types/index.d.ts", "app.ts", "./types", "types/index.d.ts"),
        ("types/index.d.ts", "types/app.ts", ".", "types/index.d.ts"),
        ("api.types.d.ts", "app.ts", "./api.types", "api.types.d.ts"),
        ("user.service.ts", "app.ts", "./user.service", "user.service.ts"),
        # a source beats a declaration; the declaration file beats a directory index
        ("types.ts types.d.ts", "app.ts", "./types", "types.ts"),
        ("types.js types.d.ts", "app.ts", "./types", "types.js"),
        ("types.d.ts types/index.ts", "app.ts", "./types", "types.d.ts"),
        # a JavaScript importer loads no declaration file
        ("types.d.ts", "app.js", "./types", None),
        ("types/index.d.ts", "types/app.js", ".", None),
    ],
)
def test_declaration_files(tmp_path, files, importer, spec, want):
    _check(tmp_path, files, importer, spec, want)


def _config(**options) -> str:
    import json

    return json.dumps({"compilerOptions": options})


_ALIAS = _config(baseUrl=".", paths={"@lib/*": ["src/lib/*"]})


@pytest.mark.parametrize(
    "options, spec, want",
    [
        ({"baseUrl": ".", "paths": {"@lib/*": ["src/lib/*"]}}, "@lib/helpers", "src/lib/helpers.ts"),
        ({"paths": {"@lib/*": ["./src/lib/*"]}}, "@lib/helpers", "src/lib/helpers.ts"),
        ({"paths": {"helpers": ["src/lib/helpers"]}}, "helpers", "src/lib/helpers.ts"),
        ({"paths": {"~*": ["src/*"]}}, "~lib/helpers.js", "src/lib/helpers.ts"),
        # the longest prefix wins over the catch-all, and an exact key over both
        ({"paths": {"*": ["other/*"], "@lib/*": ["src/lib/*"]}}, "@lib/helpers", "src/lib/helpers.ts"),
        ({"paths": {"@lib/*": ["other/*"], "@lib/helpers": ["src/lib/helpers"]}}, "@lib/helpers", "src/lib/helpers.ts"),
        # targets are tried in order
        ({"paths": {"@lib/*": ["gen/*", "src/lib/*"]}}, "@lib/helpers", "src/lib/helpers.ts"),
        ({"baseUrl": "src"}, "lib/helpers", "src/lib/helpers.ts"),
        ({"baseUrl": "./src/"}, "lib", "src/lib/index.ts"),
        # nothing declared places it
        ({"paths": {"@lib/*": ["src/lib/*"]}}, "@other/helpers", None),
        ({"paths": {"@lib/*": ["../outside/*"]}}, "@lib/helpers", None),
        ({"baseUrl": "src"}, "react", None),
        ({"strict": True}, "@lib/helpers", None),
        # #10128: a dotted leaf (`layout.config`) is a name, not an extension
        ({"paths": {"@/*": ["./*"]}}, "@/app/layout.config", "app/layout.config.ts"),
        ({"paths": {"@/*": ["./*"]}}, "@/app/layout.config.ts", "app/layout.config.ts"),
        ({"paths": {"@/*": ["./*"]}}, "@/app/layout.config.json", None),
    ],
)
def test_tsconfig_mappings(tmp_path, options, spec, want):
    files = "src/lib/helpers.ts src/lib/index.ts app/layout.config.ts"
    _check(tmp_path, files, "app/main.ts", spec, want, {"tsconfig.json": _config(**options)})


def test_comments_trailing_commas_and_a_byte_order_mark(tmp_path):
    text = (
        chr(0xFEFF) + '{\n  // aliases\n  "compilerOptions": {\n    /* "paths": {} */\n'
        '    "paths": { "@lib/*": ["src/lib/*",], },\n  },\n  "include": ["**/*"],\n}\n'
    )
    _check(tmp_path, "src/lib/helpers.ts", "app.ts", "@lib/helpers", "src/lib/helpers.ts", {"tsconfig.json": text})
    assert parse_jsonc('{"a": "//x /*y*/ ,}"}') == {"a": "//x /*y*/ ,}"}


@pytest.mark.parametrize("extends", ['"./config/base"', '"./config/base.json"', '["./missing", "./config/base.json"]'])
def test_relative_extends_resolves_from_the_declaring_config(tmp_path, extends):
    texts = {
        "tsconfig.json": '{"extends": ' + extends + "}",
        "config/base.json": _config(paths={"@lib/*": ["../src/lib/*"]}),
    }
    _check(tmp_path, "src/lib/helpers.ts", "app.ts", "@lib/helpers", "src/lib/helpers.ts", texts)


@pytest.mark.parametrize(
    "text",
    ["{ not json", "[1]", '{"extends": "./tsconfig.json"}', '{"extends": "@tsconfig/node18"}', "[" * 100000],
    ids=["malformed", "not-an-object", "cycle", "package-extends", "too-deep"],
)
def test_an_unusable_config_draws_no_edge(tmp_path, text):
    _check(tmp_path, "src/lib/helpers.ts", "app.ts", "@lib/helpers", None, {"tsconfig.json": text})


def test_the_nearest_config_decides(tmp_path):
    texts = {"tsconfig.json": _ALIAS, "pkg/tsconfig.json": _config(paths={"@lib/*": ["own/*"]})}
    files = "src/lib/helpers.ts pkg/own/helpers.ts"
    _check(tmp_path, files, "pkg/src/app.ts", "@lib/helpers", "pkg/own/helpers.ts", texts)


@pytest.mark.parametrize("importer, want", [("app.js", "js/helpers.js"), ("app.ts", "ts/helpers.ts")])
def test_each_language_prefers_its_own_config(tmp_path, importer, want):
    texts = {
        "jsconfig.json": _config(paths={"@lib/*": ["js/*"]}),
        "tsconfig.json": _config(paths={"@lib/*": ["ts/*"]}),
    }
    _check(tmp_path, "js/helpers.js ts/helpers.ts", importer, "@lib/helpers", want, texts)


@pytest.mark.parametrize(
    "files, spec, want",
    [
        ("src/lib/types.d.ts", "@lib/types", "src/lib/types.d.ts"),
        ("src/lib/user.service.ts", "@lib/user.service", "src/lib/user.service.ts"),
    ],
)
def test_a_mapped_target_follows_the_same_file_rules(tmp_path, files, spec, want):
    _check(tmp_path, files, "app.ts", spec, want, {"tsconfig.json": _ALIAS})


@pytest.mark.parametrize("piece", ["/* ", '"', '"\\', ",", ", ", "//\n", "*"], ids=repr)
def test_reading_a_hostile_config_is_linear(piece):
    payload = piece * (200_000 // len(piece))

    def read() -> None:
        with pytest.raises(ValueError):
            parse_jsonc(payload)

    assert_cpu_below(read, 2.0)
