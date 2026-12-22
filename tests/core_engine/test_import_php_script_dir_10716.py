"""#10716: PHP `require __DIR__ . '/x.php'` names one file from the importer's directory."""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

PHP = LANGUAGE_DEFINITIONS["php"]


def _tokens(statement: str) -> set[str]:
    return extract_raw_imports(PHP["rules"]["_dependency_capture"], f"<?php\n{statement}\n", PHP)


@pytest.mark.parametrize(
    "statement,token",
    [
        ("require_once __DIR__ . '/part.php';", "__DIR__/part.php"),
        ('require(__DIR__."/part.php");', "__DIR__/part.php"),
        ("include __DIR__ . '/../part.php';", "__DIR__/../part.php"),
        ("require dirname(__FILE__) . '/part.php';", "__DIR__/part.php"),
        ("require_once(dirname(__FILE__).'/part.php');", "__DIR__/part.php"),
        ("include_once dirname( __DIR__ ) . '/part.php';", "__DIR__/../part.php"),
        ("require dirname(__DIR__, 2) . '/part.php';", "__DIR__/../../part.php"),
        ("require dirname(dirname(__FILE__)) . '/part.php';", "__DIR__/../part.php"),
        ("$c = require __DIR__ . DIRECTORY_SEPARATOR . 'cfg' . '/app.php';", "__DIR__/cfg/app.php"),
    ],
)
def test_script_dir_path_is_one_token(statement: str, token: str) -> None:
    assert _tokens(statement) == {token}


@pytest.mark.parametrize(
    "statement",
    [
        "require __DIR__ . 'part.php';",  # a sibling of the directory, not a file in it
        "require __FILE__ . '/part.php';",
        "require __DIR__ . '/' . $name;",
        'require __DIR__ . "/{$name}.php";',
        "require ABSPATH . WPINC . '/part.php';",
        "require dirname(__DIR__ . '/part.php';",  # unbalanced
        "require __DIR__ . '/';",
    ],
)
def test_other_expressions_stay_as_written(statement: str) -> None:
    assert not any(token.startswith("__DIR__/") for token in _tokens(statement))


def test_token_resolves_from_the_importer_only() -> None:
    mapper = NetworkRiskSensor()
    files = [{"path": p, "lang_id": "php"} for p in ("app/sub/Main.php", "app/part.php", "lib/only.php")]
    resolution_map = mapper._build_resolution_map(files)

    def resolve(token: str) -> str | None:
        return mapper._resolve_target(token, resolution_map, "app/sub/Main.php", src_lang="php")

    assert resolve("__DIR__/../part.php") == "app/part.php"
    # a miss draws nothing: never the same-named file elsewhere
    assert resolve("__DIR__/only.php") is None
    assert resolve("__DIR__/../../../part.php") is None
