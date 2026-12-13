# ruff: noqa: S101
"""#9623: Python `test` counts one site per framework-naming statement, not one per framework word."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

TEST_RULE = LANGUAGE_DEFINITIONS["python"]["rules"]["test"]


def _sites(src):
    return len(list(TEST_RULE.finditer(src)))


@pytest.mark.parametrize(
    "src",
    [
        "class TestMath(unittest.TestCase):",
        "@pytest.fixture",
        "@pytest.fixture(scope='module')",
        "@pytest.mark.parametrize('n', [1, 2])",
        "@unittest.mock.patch('os.getcwd')",
        "@mock.patch('os.getcwd')",
        "import pytest",
        "import unittest",
        "import unittest.mock",
        "from unittest import TestCase",
        "from unittest import TestCase, mock",
        "from unittest.mock import patch, MagicMock",
        "from pytest import fixture",
        "    import pytest",
        "import os, pytest",
        "suite = unittest",
        "x = Mock()",
        "def test_add():",
    ],
)
def test_one_statement_is_one_site(src):
    assert _sites(src) == 1, src


def test_each_import_line_is_one_site():
    assert _sites("import pytest\nfrom unittest import TestCase\n") == 2


def test_class_and_method_are_separate_sites():
    src = "class TestA(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 1)\n"
    assert _sites(src) == 3


def test_decorator_and_def_are_separate_sites():
    assert _sites("@pytest.fixture\ndef test_data():\n    pass\n") == 2


@pytest.mark.parametrize(
    "src",
    [
        "testing = 1",
        "latest = 2",
        "protest = self.protest",
        "def testify(w):",
        "from os import path",
        "import contest",
        "assert x",
    ],
)
def test_non_framework_text_is_not_a_site(src):
    assert _sites(src) == 0, src


EMBEDDED_RULE = LANGUAGE_DEFINITIONS["embedded_python"]["rules"]["test"]


@pytest.mark.parametrize(
    ("src", "count"),
    [
        ("import pytest", 1),
        ("from unittest import Mock", 1),
        ("import pytest, unittest", 1),
        ("from unittest.mock import patch, Mock", 1),
        ("import pytest\nfrom unittest import Mock\n", 2),
        ("class T(unittest.TestCase):", 1),
        ("def test_a():", 1),
        ("testing = 1", 0),
    ],
)
def test_embedded_python_twin_counts_one_site_per_statement(src, count):
    assert len(list(EMBEDDED_RULE.finditer(src))) == count, src
