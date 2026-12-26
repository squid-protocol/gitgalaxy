"""#10716: Perl `require "x.pl"` / `do "x.pl"` and PowerShell `(Join-Path $PSScriptRoot 'x')` name one file."""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _tokens(lang: str, source: str) -> set[str]:
    lang_def = LANGUAGE_DEFINITIONS[lang]
    return extract_raw_imports(lang_def["rules"]["_dependency_capture"], source, lang_def)


def _resolver(lang: str, importer: str, paths: tuple[str, ...]):
    mapper = NetworkRiskSensor()
    files = [{"path": p, "lang_id": lang} for p in (importer, *paths)]
    resolution_map = mapper._build_resolution_map(files)
    return lambda token: mapper._resolve_target(token, resolution_map, importer, src_lang=lang)


@pytest.mark.parametrize(
    "statement,token",
    [
        ('require "lib/helper.pl";', "lib/helper.pl"),
        ("require('App/Helper.pm');", "App/Helper.pm"),
        ('do "helper.conf";', "helper.conf"),
    ],
)
def test_perl_quoted_file_is_a_token(statement: str, token: str) -> None:
    assert _tokens("perl", statement + "\n") == {token}


@pytest.mark.parametrize(
    "statement",
    [
        'require "$dir/helper.pl";',
        'require "lib/helper.pl" . $suffix;',
        '$dbh->do("lib/helper.pl");',
        'do "a step";',
        "&do('lib/helper.pl');",
    ],
)
def test_perl_other_forms_name_no_file(statement: str) -> None:
    assert _tokens("perl", statement + "\n") == set()


@pytest.mark.parametrize(
    "statement,token",
    [
        (". (Join-Path $PSScriptRoot 'lib.ps1')", "__DIR__/lib.ps1"),
        ('. (Join-Path ${PSScriptRoot} "..\\eng\\lib.ps1")', "__DIR__/../eng/lib.ps1"),
        (". (Join-Path -Path $PSScriptRoot -ChildPath lib.ps1)", "__DIR__/lib.ps1"),
        ("Import-Module (Join-Path $PSScriptRoot 'lib.psm1') -Scope Global", "__DIR__/lib.psm1"),
        ("ipmo -Force (Join-Path $PSScriptRoot 'lib.psm1')", "__DIR__/lib.psm1"),
    ],
)
def test_powershell_join_path_is_one_token(statement: str, token: str) -> None:
    assert _tokens("powershell", statement + "\n") == {token}


@pytest.mark.parametrize(
    "statement",
    [
        ". (Join-Path $Other 'lib.ps1')",
        '. (Join-Path $PSScriptRoot "$Name.ps1")',
        ". (Join-Path $PSScriptRoot '*.ps1')",
    ],
)
def test_powershell_other_forms_are_not_script_dir_paths(statement: str) -> None:
    assert not any(t.startswith("__DIR__/") for t in _tokens("powershell", statement + "\n"))


def test_perl_file_token_resolves_to_that_file_only() -> None:
    resolve = _resolver("perl", "bin/main.pl", ("bin/near.pl", "lib/helper.pm", "lib/App/Helper.pm"))
    assert resolve("near.pl") == "bin/near.pl"
    assert resolve("App/Helper.pm") == "lib/App/Helper.pm"
    # a miss never falls back to a module of the same stem
    assert resolve("lib/helper.pl") is None
    assert resolve("../helper.pm") is None


def test_powershell_script_dir_token_resolves_from_the_importer_only() -> None:
    resolve = _resolver("powershell", "app/sub/main.ps1", ("app/lib.ps1", "other/only.ps1"))
    assert resolve("__DIR__/../lib.ps1") == "app/lib.ps1"
    assert resolve("__DIR__/only.ps1") is None
