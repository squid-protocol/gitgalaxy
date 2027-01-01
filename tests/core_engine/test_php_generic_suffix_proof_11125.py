"""
#11125: Drupal's `.install` / `.profile` / `.module` / `.engine` / `.theme` are generic suffixes elsewhere, so PHP
claims a file with one of them only on a `<?php` (or `<?=`) marker.
"""

import pytest

from gitgalaxy.standards.language_lens import LanguageDetector
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_SUFFIXES = [".install", ".profile", ".module", ".engine", ".theme"]
_DRUPAL = "<?php\n\nfunction mymodule_install() {\n  $x = 1;\n}\n"
_OTHER = "usr/lib/@DEB_HOST_MULTIARCH@/*.so\nexport PATH=$HOME/bin:$PATH\n"


def _lang(name: str, content: str) -> str:
    return LanguageDetector(LANGUAGE_DEFINITIONS, {}).focus(name, content)[0]


@pytest.mark.parametrize("wrapper", ["", ".in"])
@pytest.mark.parametrize("suffix", _SUFFIXES)
def test_marker_makes_the_file_php(suffix, wrapper):
    assert _lang(f"mymodule{suffix}{wrapper}", _DRUPAL) == "php"


@pytest.mark.parametrize("wrapper", ["", ".in"])
@pytest.mark.parametrize("suffix", _SUFFIXES)
def test_no_marker_is_not_php(suffix, wrapper):
    assert _lang(f"libfoo{suffix}{wrapper}", _OTHER) != "php"
