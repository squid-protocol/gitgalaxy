"""#11125: the `state_mutation` parser oracle for Lua and PowerShell, and the rules scored against it."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import family_oracle as fo
from _timing import assert_scales_linearly

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_WRAP = {
    "lua": "function f(x, t)\n  {}\nend\n",
    "powershell": "function f {{\n  {}\n}}\n",
}

# (statement, writes): the oracle and the rule must read each one the same way.
_WRITES = {
    "lua": [
        "count = 1",
        "self.total = self.total + 1",
        "t[i] = v",
        "a, b = b, a",
        "x[l], x[m] = x[m], x[l]",
        "if x then count = 1 end",
        "for i = 1, 10 do t[i] = i end",
        "if x then y() else count = 2 end",
        "repeat i = i + 1 until i > 3",
        "g(function (v) v = nil end)",
        "table.insert(t, x)",
        "table.sort(t)",
    ],
    "powershell": [
        "$count = 1",
        "$script:total += $n",
        "$this.Name = $name",
        '$this."run-date" = $date',
        "${env:PATH} = $path",
        "$items[0] = $value",
        "[Console]::OutputEncoding = $utf8",
        "$i++",
        "--$i",
        "$list.Add($value)",
        "[void]$links.Add($info)",
        "$ps.Commands.Clear()",
        "[array]::Reverse($commits)",
        "Set-Variable -Name total -Value 1",
    ],
}

_NOT_WRITES = {
    "lua": [
        "local count = 0",
        "local a, b = 1, 2",
        "if a == b then g() end",
        "if a ~= b then g() end",
        "if a <= b then g() end",
        "g(table.sort)",
        "return table.concat(t)",
    ],
    "powershell": [
        "$null = New-Item $path",
        "if ($a -eq $b) { g }",
        "g $list.Count",
        "gh pr checks $PR --repo $repo",
        "$name.Replace('a', 'b')",
    ],
}

_CASES = [(lang, s, True) for lang, rows in _WRITES.items() for s in rows] + [
    (lang, s, False) for lang, rows in _NOT_WRITES.items() for s in rows
]


def _rule(lang):
    return LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"]


@pytest.mark.parametrize(("lang", "statement", "writes"), _CASES)
def test_oracle_and_rule_agree(lang, statement, writes):
    source = _WRAP[lang].format(statement)
    oracle = fo.get_oracle(lang)
    fn = next(node for (name, _), node in oracle.index(source).items() if name == "f")
    counts, _ = oracle.count(fn)
    assert bool(counts.get("mutation", 0)) is writes, "oracle"
    assert bool(_rule(lang).search(statement)) is writes, "rule"


@pytest.mark.parametrize("lang", sorted(_WRITES))
def test_the_family_is_registered(lang):
    assert "state_flux" in {f.column for f in fo.get_oracle(lang).families}


def test_a_powershell_parameter_default_is_a_declaration():
    block = 'param(\n    [string]$Repo = "a/b",\n    [int]$Days = 3, # window\n    $Last\n)\n'
    assert not _rule("powershell").search(block)
    oracle = fo.get_oracle("powershell")
    fn = next(iter(oracle.index("function f {\n  " + block + "}\n").values()))
    assert not oracle.count(fn)[0].get("mutation", 0)


@pytest.mark.parametrize(
    ("lang", "unit"),
    [("lua", "a[1], b.c, "), ("lua", ")a."), ("powershell", "$e.t[."), ("powershell", "$a.b.c.d.e.")],
)
def test_the_rules_are_linear(lang, unit):
    assert_scales_linearly(lambda n: _rule(lang).findall(unit * n), 20_000, 160_000)
