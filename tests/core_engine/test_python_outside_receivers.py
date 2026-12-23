"""#10711 / #10712: which Python receivers belong to a module outside the repository."""

from gitgalaxy.core.python_outside_receivers import (
    is_constructor_chain,
    is_outside_receiver,
    outside_names,
    repo_module_names,
)

_FILE = {
    "raw_imports": ["sys, logging", "util", ".sibling", ("pathlib", "Path")],
    "namespace_imports": {"np": "numpy", "Jar": "util.Jar", "from PIL": "Image"},
}


def test_only_modules_the_scan_does_not_hold_are_outside():
    repo = repo_module_names(["app.py", "util.py", "pkg/logging.py"])
    assert outside_names(_FILE, repo) == {"sys", "pathlib", "np"}


def test_a_package_scan_root_trusts_only_the_standard_library():
    """`src/requests/` scanned on its own: `import requests` names a directory no path shows."""
    repo = repo_module_names(["__init__.py", "api.py"])
    assert outside_names({"raw_imports": ["requests", "sys"]}, repo) == {"sys"}


def test_constructor_chains():
    assert is_constructor_chain("threading.Event")
    assert is_constructor_chain("logging.getLogger")
    assert not is_constructor_chain("copy.copy")


def test_the_unit_binding_beats_the_module_binding():
    outside = frozenset({"logging"})
    held = {"log": "getLogger", "@from:log": "logging"}
    assert is_outside_receiver("log", {}, held, frozenset(), outside)
    # the unit binds `log` itself, or takes it as a parameter: the module's logger is not it
    assert not is_outside_receiver("log", {"log": "Jar"}, held, frozenset(), outside)
    assert not is_outside_receiver("log", {}, held, frozenset({"log"}), outside)


def test_a_name_the_module_rebinds_is_judged_by_what_binds_it():
    outside = frozenset({"sys"})
    assert is_outside_receiver("sys", {}, {}, frozenset(), outside)
    assert not is_outside_receiver("sys", {}, {"sys": "make_sys"}, frozenset(), outside)
