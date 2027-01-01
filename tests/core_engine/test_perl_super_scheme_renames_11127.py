"""Perl `->SUPER::` calls and Scheme imports under another name (#11127). The edges are pinned by the
graph-shape catalog (CALL-PL-018, CALL-SC-010/011); this pins the reading itself, spelling by spelling."""

import pytest

from gitgalaxy.core.perl_calls import class_parents, super_call
from gitgalaxy.core.scheme_imports import scheme_renames


@pytest.mark.parametrize(
    "text",
    ["$self->SUPER::help();", "$s -> SUPER::help;", "shift->SUPER::help(@_)", "__PACKAGE__->SUPER::help"],
)
def test_a_super_method_call_is_read(text):
    assert super_call(text, text.index("help"))


@pytest.mark.parametrize("text", ["$self->help;", "SUPER::help($x);", "$self->SUPERB::help;", "Foo::help();"])
def test_another_call_is_not_super(text):
    assert not super_call(text, text.index("help"))


@pytest.mark.parametrize(
    ("body", "parents"),
    [
        ("package C;\nuse parent 'A';\n", ["A"]),
        ('package C;\nuse parent -norequire, "A", "B::D";\n', ["A", "B::D"]),
        ("package C;\nuse base qw(A B);\n", ["A", "B"]),
        ("package C;\nuse parent qw/A/;\n", ["A"]),
        ("package C;\nour @ISA = ('A', 'B');\n", ["A", "B"]),
        ("package C;\n@C::ISA = qw(A);\n", ["A"]),
        ("package C;\npush @ISA, 'A';\n", ["A"]),
        ("package C;\nuse Moose;\nextends 'A', 'B';\n", ["A", "B"]),
        ("package C;\nextends 'A' => { -version => '1.2' };\n", ["A"]),
        ("package C;\nuse Mojo::Base 'A', -signatures;\n", ["A"]),
        ("package C;\nuse Mojo::Base -base;\n", []),
        ("package C;\nmy %o = (extends => 'A');\nuse parents 'B';\n", []),
        ("package C;\n1;\npackage D;\nuse parent 'A';\n", []),
    ],
)
def test_the_parents_of_a_package(body, parents):
    assert class_parents(body) == parents


@pytest.mark.parametrize(
    ("code", "name", "original"),
    [
        ("(import (prefix (my util) u:))", "u:run", "run"),
        ("(import (rename (my util) (run go2)))", "go2", "run"),
        ("(import (rename (prefix (my util) u:) (u:run go2)))", "go2", "run"),
        ("(import (prefix (only (my util) run) u:))", "u:run", "run"),
        ("(import (for (prefix (my util) u:) run expand))", "u:run", "run"),
        ("(define-library (a) (import (prefix (my util) u:)))", "u:run", "run"),
        ("(use-modules ((my util) #:prefix u:))", "u:run", "run"),
        ("(use-modules ((my util) #:select ((run . go2))))", "go2", "run"),
        ("(define-module (a) #:use-module ((my util) #:prefix u:))", "u:run", "run"),
        ('(require (prefix-in u: "util.rkt"))', "u:run", "run"),
        ('(require (rename-in "util.rkt" [run go2]))', "go2", "run"),
        ('(require (only-in "util.rkt" [run go2] other))', "go2", "run"),
    ],
)
def test_a_renamed_import_gives_the_original_name(code, name, original):
    assert scheme_renames(code).get(name) == original


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("(import (my util))", "run"),
        ("(import (prefix (my util) u:))", "run"),
        ("(import (prefix (only (my util) other) u:))", "u:run"),
        ("(import (prefix (except (my util) run) u:))", "u:run"),
        ("(import (rename (my util) (run go2)))", "run"),
        ("(import (prefix (scheme base) s:))", "s:map"),
        ("(import (prefix (my util) u:)) (define (u:run) 1)", "u:run"),
        ("'(import (prefix (my util) u:))", "u:run"),
    ],
)
def test_a_name_the_import_does_not_bind_is_left_alone(code, name):
    assert name not in scheme_renames(code)
