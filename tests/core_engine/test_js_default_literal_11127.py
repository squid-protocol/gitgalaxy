"""#11127: quoted member keys, and the members of an `export default {...}` literal."""

from gitgalaxy.galaxyscope import _js_exports


def _members(code: str, imported: dict | None = None) -> dict[str, str]:
    return {k: v for k, v in _js_exports(code, imported or {}).items() if "default." in k}


def test_default_literal_members_are_recorded_under_the_default_namespace():
    plain = _members("function sum() {}\nexport default { add: sum };\n")
    assert plain and all("default.add" in key for key in plain) and set(plain.values()) == {"sum"}
    assert _members("function sum() {}\nexport default { 'add': sum };\n") == plain


def test_default_literal_member_may_be_imported_or_required():
    imported = {"sum": {("total", "./math")}}
    assert list(_members("export default { add: sum };\n", imported).values()) == ["./math"]
    assert list(_members("export default { add: require('./math') };\n").values()) == ["./math"]


def test_a_spread_or_an_inline_value_records_nothing():
    assert not _members("export default { ...base, add: sum };\n")
    assert not _members("export default { add: function () {}, sub() {} };\n")


def test_a_quoted_module_exports_key_is_the_name_a_caller_writes():
    head = "function sum() {}\n"
    assert _js_exports(head + "module.exports = { 'add': sum };\n", {}) == _js_exports(
        head + "module.exports = { add: sum };\n", {}
    )
