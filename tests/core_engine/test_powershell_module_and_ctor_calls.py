"""PowerShell script-level calls (#10708) and constructions that name a class away from command position (#10710)."""

import pytest

from gitgalaxy.core.command_module_text import module_text
from gitgalaxy.standards.language_standards.languages.powershell import DEFINITION

_REWRITE = DEFINITION["rules"]["_calls_out_rewrite"]
_CALLS = DEFINITION["rules"]["calls_out"]


def _calls(text: str) -> list[str]:
    return _CALLS.findall(_REWRITE(text))


@pytest.mark.parametrize(
    "header",
    ["function Missed {", "filter Missed {", "workflow Missed {", "configuration Missed {", "class Missed : Base {"],
)
def test_a_block_no_slicer_took_is_not_script_code(header):
    text = f"Get-Before\n{header}\n    if ($x) {{ Get-Inside }}\n}}\nGet-After\n"
    out = module_text(text, "powershell", text)
    assert _calls(out) == ["Get-Before", "Get-After"]
    assert out.count("\n") == text.count("\n")


def test_a_hashtable_default_does_not_open_the_body():
    text = "function Missed($a = @{}) {\n    Get-Inside\n}\nGet-After\n"
    assert _calls(module_text(text, "powershell", text)) == ["Get-After"]


def test_an_unclosed_block_is_dropped():
    text = "function Missed {\n    Get-Inside\n"
    assert _calls(module_text(text, "powershell", text)) == []


@pytest.mark.parametrize("keyword", ["function-helper", "class-thing"])
def test_a_command_that_starts_like_a_keyword_stays(keyword):
    text = f"{keyword} -x {{ Get-Inside }}\n"
    assert module_text(text, "powershell", text) == text


@pytest.mark.parametrize(
    "line",
    [
        "$b = [Box]::new()",
        "$b = [ Box ] :: New($x, -1)",
        "[Box]::new().Run()",
        "$b = New-Object Box",
        "$b = New-Object -TypeName Box",
        "$b = New-Object -TypeName:Box",
        "$b = New-Object Box -ArgumentList 1, 2",
        "$b = new-object Box $x",
    ],
)
def test_a_construction_names_its_class(line):
    assert "Box" in _calls(line)


@pytest.mark.parametrize(
    "line",
    [
        "$s = [System.Text.StringBuilder]::new()",
        "$v = [version]::new('1.0')",
        "$s = New-Object System.Text.StringBuilder",
        "$s = New-Object -ComObject Excel.Application",
        "$a = New-Object object[] 3",
        "$o = New-Object PSObject -Property @{}",
        "$t = New-Object $type",
        "$b = [Box]::Make",
        "$b = Get-New-Object Box",
        "$p = New-Object Box+POINT",
    ],
)
def test_no_repository_class_is_named(line):
    assert not {"System", "Excel", "Box", "version", "object", "PSObject", "type"} & set(_calls(line))
