"""#11127: an export (or an exported object's member) that holds `new X()` names X in the export table."""

from gitgalaxy.galaxyscope import _js_exports

PUMP = {"Pump": {("Pump", "./pump")}}


def _instances(code: str, imported: dict | None = None) -> dict[str, str]:
    """`path -> class or specifier` for the table's instance entries (`path()`)."""
    table = _js_exports(code, PUMP if imported is None else imported)
    out = {}
    for key, value in table.items():
        parts = [p for p in key.split(" ") if p.endswith("()")]
        if parts:
            out[parts[0].rsplit(":", 1)[-1][:-2]] = value
    return out


def test_every_export_form_records_the_member():
    for code in (
        "export const plant = { pump: new Pump() };\n",
        "export const plant: Plant = {\n  pump: new Pump({ size: 1 }),\n} as const;\n",
        "const plant = { pump: new Pump() };\nexport { plant };\n",
    ):
        assert _instances(code) == {"plant.pump": "./pump"}, code
    assert _instances("const plant = { pump: new Pump() };\nexport default plant;\n") == {"default.pump": "./pump"}
    assert _instances("export default { pump: new Pump() };\n") == {"default.pump": "./pump"}
    assert _instances("module.exports = { pump: new Pump() };\n") == {"pump": "./pump"}


def test_an_instance_a_shorthand_and_a_class_of_the_file():
    assert _instances("export const station = new Pump();\n") == {"station": "./pump"}
    assert _instances("const pump = new Pump();\nexport const plant = { pump };\n") == {"plant.pump": "./pump"}
    assert _instances("class Valve {}\nexport const plant = { pump: new Valve() };\n", {}) == {"plant.pump": "Valve"}


def test_a_value_that_is_not_the_instance_records_nothing():
    for code in (
        "export const plant = { pump: new Pump().build() };\n",
        "export const plant = { pump: new Pump(), ...extra };\n",
        "export const station = new Pump()\n  .build();\n",
        "export let station = new Pump();\n",
        "const plant = { pump: new Pump() };\n",
    ):
        assert not _instances(code), code
    # a class neither imported nor declared here (a global) names no repo class
    assert not _instances("export const seen = new Map();\n", {})
