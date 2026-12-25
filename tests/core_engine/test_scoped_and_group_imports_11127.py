"""#11127: PHP mixed group `use`, and a Crystal scoped mixin whose module no file name mirrors."""

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.galaxyscope import _expand_import_selectors


def test_php_group_item_kind_is_not_part_of_the_name():
    assert _expand_import_selectors("Util\\{function first, CONST LIMIT, Helper, functions}") == [
        "Util\\first",
        "Util\\LIMIT",
        "Util\\Helper",
        "Util\\functions",
    ]


def _sensor(declared: dict[str, list[str]]) -> NetworkRiskSensor:
    sensor = NetworkRiskSensor.__new__(NetworkRiskSensor)
    sensor._constant_paths = {name: set(paths) for name, paths in declared.items()}
    sensor._collapse_same_file = lambda hits: hits
    return sensor


def test_a_scoped_constant_names_only_its_single_declaring_file():
    def resolve(declared, full="N::M", importer="app.cr"):
        return _sensor(declared)._resolve_constant_declaration(full, importer, "crystal", None)

    assert resolve({"N::M": ["m.cr"]}) == (True, "m.cr")
    assert resolve({"N::M": ["m.cr", "n.cr"]}) == (False, None)  # reopened
    assert resolve({"N::M": ["app.cr", "m.cr"]}) == (False, None)  # the importer declares it
    assert resolve({"N::M": ["m.cr"], "A::N::M": ["a.cr"]}) == (False, None)  # lexical lookup could mean A::N::M
    assert resolve({"M": ["m.cr"]}, full="M") == (False, None)  # a bare name stays with the name search
    assert resolve({"N::M": ["spec/m.cr"]}) == (False, None)
    assert resolve({"N::M": ["spec/m.cr"]}, importer="spec/a.cr") == (True, "spec/m.cr")
