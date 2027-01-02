"""#11127: which names a Perl file imports, and which a module exports unasked."""

import pytest

from gitgalaxy.core.perl_calls import import_bindings, known_subs


@pytest.mark.parametrize(
    "line",
    [
        "use Helper qw(assist aid);",
        "use Helper qw[assist aid];",
        "use Helper qw/assist aid/;",
        "use Helper 1.02 qw(assist\n    aid);",
        "use Helper 'assist', \"aid\";",
        "use Helper ('assist', qw(aid));",
        "Helper->import(qw(assist aid));",
    ],
)
def test_named_imports(line):
    assert import_bindings(line) == ({"assist": "Helper", "aid": "Helper"}, set(), set())


@pytest.mark.parametrize("line", ["use Helper;", "use Helper 1.02;", "Helper->import;", "Helper->import();"])
def test_default_import(line):
    assert import_bindings(line) == ({}, {"Helper"}, set())


@pytest.mark.parametrize(
    "line",
    [
        "use Helper ();",
        "use Helper qw();",
        "use Helper prefix => 'assist';",
        "use Helper $name;",
        "use Helper qw(:all !aid);",
        "# use Helper qw(assist);",
    ],
)
def test_binds_no_name(line):
    assert import_bindings(line) == ({}, set(), set())


def test_a_name_asked_of_two_modules_binds_neither():
    assert import_bindings("use A qw(assist);\nuse B qw(assist aid);\n")[0] == {"aid": "B"}


def test_default_exports_only():
    code = "our @EXPORT = qw(assist);\npush @EXPORT, 'aid';\nour @EXPORT_OK = qw(extra);\n"
    assert import_bindings(code)[2] == {"assist", "aid"}


def test_a_quoted_import_is_a_known_sub():
    raw = "use Helper 'assist';\n"
    assert known_subs(raw, raw) == {"assist": 0}


@pytest.mark.parametrize("line", ["use lib 'lib';", "use constant 'x', 1;", "use parent 'Base';"])
def test_a_pragma_setting_is_no_sub(line):
    assert known_subs(line, line) == {}
    assert import_bindings(line) == ({}, set(), set())
