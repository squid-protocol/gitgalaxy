"""#10715 IMP-DART-009: a Dart `package:` URI is placed by the `name:` of each pubspec.yaml."""

from pathlib import Path

import pytest

from gitgalaxy.core.dart_packages import DartPackages, parse_pubspec_name
from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor


@pytest.mark.parametrize(
    "text",
    [
        "name: app\n",
        "name: app  # the app\n",
        "name: 'app'\n",
        'name: "app"\n',
        "# pubspec\r\nname: app\r\nversion: 1.0.0\r\n",
        "description: x\nname: app",
    ],
)
def test_the_declared_name_is_read(text):
    assert parse_pubspec_name(text) == "app"


@pytest.mark.parametrize(
    "text",
    ["", "flutter:\n  name: app\n", "# name: app\n", "name:\n  app\n", "name: 'app\"\n", "hostname: app\n"],
)
def test_only_a_top_level_scalar_name_counts(text):
    assert parse_pubspec_name(text) is None


def _tree(tmp_path: Path, pubspecs: dict[str, str], sources: list[str]) -> tuple[list[dict], dict[str, str]]:
    for directory, name in pubspecs.items():
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
        (tmp_path / directory / "pubspec.yaml").write_text(f"name: {name}\n", encoding="utf-8")
    return [{"path": p, "lang_id": "dart"} for p in sources], {p: p for p in sources}


def test_two_packages_of_one_name_mean_the_one_holding_the_importer(tmp_path):
    files, by_path = _tree(
        tmp_path,
        {"a/example": "example", "b/example": "example"},
        ["a/example/lib/main.dart", "b/example/lib/main.dart", "tool/run.dart"],
    )
    packages = DartPackages(files, by_path, str(tmp_path))
    assert packages.resolve("example", "main.dart", "b/example/test/t.dart") == "b/example/lib/main.dart"
    assert packages.resolve("example", "main.dart", "tool/run.dart") is None


def test_a_uri_cannot_leave_the_package_lib(tmp_path):
    files, by_path = _tree(tmp_path, {"": "app"}, ["lib/a.dart", "tool/b.dart"])
    packages = DartPackages(files, by_path, str(tmp_path))
    assert packages.resolve("app", "a.dart", "tool/b.dart") == "lib/a.dart"
    assert packages.resolve("app", "../tool/b.dart", "lib/a.dart") is None


def test_without_a_root_no_name_is_declared(tmp_path):
    files, by_path = _tree(tmp_path, {"": "app"}, ["lib/a.dart"])
    assert not DartPackages(files, by_path, None).declares("app")


def test_every_uri_directive_and_an_undeclared_name(tmp_path):
    """A conditional import and a `part` resolve like an import; a name no pubspec declares
    keeps the path tail (#3597), and a package outside the repository draws nothing."""
    _tree(tmp_path, {"": "app"}, [])
    imports = {
        "lib/main.dart": [
            "dart:io",
            "package:app/src/stub.dart",
            "package:app/src/io.dart",
            "package:app/src/piece.dart",
            "package:other/x.dart",
            "package:flutter/material.dart",
        ],
        "lib/src/stub.dart": [],
        "lib/src/io.dart": [],
        "lib/src/piece.dart": [],
        "third/other/lib/x.dart": [],
    }
    files = [
        {"path": p, "name": Path(p).name, "lang_id": "dart", "coding_loc": 10, "raw_imports": raw}
        for p, raw in imports.items()
    ]
    sensor = NetworkRiskSensor()
    sensor.root = str(tmp_path)
    assert set(sensor.resolve_import_edges(files)) == {
        ("lib/main.dart", "lib/src/stub.dart"),
        ("lib/main.dart", "lib/src/io.dart"),
        ("lib/main.dart", "lib/src/piece.dart"),
        ("lib/main.dart", "third/other/lib/x.dart"),
    }
