"""#11125: the `state_mutation` parser oracles for Apex and Solidity, and the rules scored against them."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import family_oracle as fo
from _timing import assert_scales_linearly

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# Each statement sits in a method: the oracle and the rule must read it the same way.
_SOURCE = {
    "apex": "public class C {{\n void f(Integer x, Account a) {{\n {0}\n }}\n}}\n",
    "solidity": "contract C {{\n function f(uint x) public {{\n {0}\n }}\n}}\n",
}

_WRITES = {
    "apex": [
        "x = 1;",
        "x += 1;",
        "x >>>= 2;",
        "x++;",
        "--x;",
        "a.Name = 'n';",
        "ids[0] = x;",
        "rows[0].Name = 'n';",
        "for (x = 0; x < 3; x++) {}",
        "insert a;",
        "update a;",
        "upsert a Ext__c;",
        "merge a b;",
        "INSERT a;",
        "Database.insert(a, false);",
        "database.upsert(a);",
        "rows.add(a);",
        "rows.addAll(more);",
        "byId.put(a.Id, a);",
        "a.put('Name', 'n');",
        "rows.remove(0);",
        "seen.removeAll(more);",
        "seen.retainAll(more);",
        "rows.set(0, a);",
        "rows.sort();",
    ],
    "solidity": [
        "x = 1;",
        "x += 1;",
        "x <<= 2;",
        "x++;",
        "--x;",
        "s.total = x;",
        "m[x][x] = 1;",
        "g().v().value = x;",
        "_slot().getUint256Slot().value = x;",
        "(a, b) = (b, a);",
        "(, b) = g();",
        "xs.push(x);",
        "s.xs.pop();",
        "assembly { x := add(x, 1) }",
        "assembly {\n r := mload(0x40)\n }",
        "assembly {\n a, b := g()\n }",
    ],
}

_NOT_WRITES = {
    "apex": [
        "Integer y = 1;",
        "final Integer y = 1;",
        "List<Account> rows = new List<Account>();",
        "Account b = new Account(Name = 'n');",
        "Account b = new Account(\n Name = 'n',\n Industry = 'i'\n );",
        "insertRows(a);",
        "delete a;",
        "undelete a;",
        "Database.delete(a);",
        "rows.clear();",
        "if (x == 1) {}",
        "if (x != 1) {}",
        "if (x <= 1 || x >= 3) {}",
        "rows.get(0);",
        "add(x);",
    ],
    "solidity": [
        "uint y = x;",
        "(uint a, uint b) = (1, 2);",
        "(bool ok, ) = g();",
        "mapping(address => uint) storage m;",
        "delete m[x];",
        "if (x == 1) {}",
        "if (x != 1) {}",
        "if (x <= 1 || x >= 3) {}",
        "require(x > 0);",
        "push(x);",
        "assembly {\n let y := 2\n }",
        "assembly {\n let a, b := g()\n }",
        "assembly {\n for { let i := 0 } lt(i, 2) {} {}\n }",
    ],
}


def _sites(lang: str, statement: str) -> int:
    oracle = fo.get_oracle(lang)
    fn = next(node for (name, _), node in oracle.index(_SOURCE[lang].format(statement)).items() if name == "f")
    return oracle.count(fn)[0].get("mutation", 0)


def _rule(lang: str):
    return LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"]


@pytest.mark.parametrize(
    ("lang", "statement", "writes"),
    [(lang, s, True) for lang, forms in _WRITES.items() for s in forms]
    + [(lang, s, False) for lang, forms in _NOT_WRITES.items() for s in forms],
)
def test_oracle_and_rule_agree(lang, statement, writes):
    assert bool(_sites(lang, statement)) is writes, "oracle"
    assert bool(_rule(lang).search(f" {statement}")) is writes, "rule"


@pytest.mark.parametrize(
    "declaration", ["mapping(address => uint) m;", "mapping(uint => mapping(uint => bool)) public seen;"]
)
def test_a_solidity_mapping_arrow_is_not_an_assignment(declaration):
    assert not _rule("solidity").search(f"contract C {{\n {declaration}\n}}\n")


def test_a_soql_condition_on_its_own_line_is_an_open_form_of_the_apex_rule():
    """The parser reads a comparison; one line cannot tell it from an assignment."""
    statement = "List<Account> r = [SELECT Id FROM Account WHERE\n Name = 'n'];"
    assert not _sites("apex", statement)
    assert _rule("apex").search(statement)


@pytest.mark.parametrize("lang", ["apex", "solidity"])
def test_the_family_is_registered(lang):
    assert "state_flux" in {f.column for f in fo.get_oracle(lang).families}


@pytest.mark.parametrize(
    "unit",
    ["a.b().", "f().g()[", "(a, ", "( ,", "(a[1].b ", "a, ", "a.b , ", "x = x(", ",\nx = ", "{{{", "(((", "[[["],
)
@pytest.mark.parametrize("lang", ["apex", "solidity"])
def test_the_rule_is_linear(lang, unit):
    rule = _rule(lang)
    assert_scales_linearly(lambda n: rule.findall(" " + unit * n), 20_000, 160_000)
