"""#8858: Python regex_execution also counts methods called on a compiled pattern."""

import pytest

from gitgalaxy.core.python_import_aliases import alias_hits, compiled_pattern_hits
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

RULE = LANGUAGE_DEFINITIONS["python"]["rules"]["regex_execution"]


def _n(src):
    return len(RULE.findall(src))


def test_issue_reproduction_finditer_on_compiled_pattern():
    src = 'import re\nPAT = re.compile("a+")\n\ndef f(s):\n    return [m.group(0) for m in PAT.finditer(s)]\n'
    assert _n("return [m.group(0) for m in PAT.finditer(s)]") == 1
    assert _n(src) == 2  # the compile and the finditer


def test_issue_reproduction_fullmatch_on_compiled_pattern():
    assert _n("return PAT.fullmatch(s)") == 1


@pytest.mark.parametrize("name", ["finditer", "fullmatch", "findall", "subn", "match", "search"])
def test_method_forms_count(name):
    assert _n(f"x = PAT.{name}(s)") == 1
    assert _n(f"x = self._pat.{name} (s)") == 1
    assert _n(f"x = re.compile('a').{name}(s)") == 2


@pytest.mark.parametrize(
    "name", ["compile", "search", "match", "fullmatch", "sub", "subn", "findall", "finditer", "split"]
)
def test_module_forms_count_once(name):
    assert _n(f"x = re.{name}('a', s)") == 1


@pytest.mark.parametrize(
    "src",
    [
        "research(x)",
        "matched = 1",
        "x = PAT.match",
        "x = PAT.search + 1",
        "pre.match",
        "def search(self): pass",
        "x = obj.researcher(s)",
        "x = obj.rematch(s)",
        "x = refinditer(s)",
    ],
)
def test_non_regex_shapes_do_not_count(src):
    assert _n(src) == 0


@pytest.mark.parametrize(
    "src",
    [
        "return self.index.search(key)",
        "hit = table.search(key)",
        "x = store.match(k)",
        "x = get_index().search(k)",
        "x = p.match(s)",
    ],
)
def test_non_pattern_receivers_do_not_count_9591(src):
    assert _n(src) == 0


@pytest.mark.parametrize(
    "src",
    [
        "PAT.match(s)",
        "self._pat.match (s)",
        "EMAIL_RE.search(x)",
        "date_pattern.fullmatch(x)",
        "emailRe.search(x)",
        "self.compiled_re.match(x)",
    ],
)
def test_pattern_named_receivers_count_9591(src):
    assert _n(src) == 1


@pytest.mark.parametrize(
    "src",
    [
        "m = namepattern.match(s)",
        "m = _intentcallbackpattern.match(s)",
        "m = typespattern4implicit.match(s)",
        "m = real16pattern.search(s)",
        "m = wordregex.findall(s)",
        "m = typespattern[0].match(s)",
        "m = beginpattern[0].match (s)",
        "m = pat[0].match(s)",
        "m = self.res[i].search(s)",
        "m = emailRe[0].search(s)",
    ],
)
def test_glued_and_indexed_pattern_receivers_count_9591(src):
    assert _n(src) == 1


@pytest.mark.parametrize(
    "src",
    [
        "x = store[0].match(k)",
        "x = tables[name].search(k)",
        "x = self.index[0].search(k)",
        "x = dispatch.match(k)",
    ],
)
def test_glued_short_tokens_and_indexed_non_patterns_do_not_count_9591(src):
    assert _n(src) == 0


# #9591: a compiled pattern under a name the rule cannot read as a pattern is recovered from its assignment.


@pytest.mark.parametrize(
    "src",
    [
        'header = re.compile(r"^#")\nif header.match(line):\n    pass\n',
        'kvPair = re.compile("a")\nm = kvPair.search(s)\n',
        'class P:\n    def __init__(self):\n        self.cont1 = re.compile("x")\n    def f(self, s):\n        return self.cont1.match(s)\n',
        'VERRE = re.compile("v")\nm = VERRE[0].match(s)\n',
        'expr: Pattern[str] = re.compile("h")\nexpr.fullmatch(s)\n',
    ],
)
def test_compiled_binding_recovers_unnamed_pattern_9591(src):
    assert len(compiled_pattern_hits(src)) == 1
    assert len(alias_hits(src)["regex_execution"]) == 1  # no import line needed


@pytest.mark.parametrize(
    "src",
    [
        "return self.index.search(key)",
        "header = make_pattern()\nheader.match(line)\n",
        'header = re.compile("a")\nother.match(line)\n',
        'header = re.compile("a")\nmyheader.match(line)\n',
        'header = re.compile("a")\ndef header(): pass\nheader.match(x)\n',
        'header = re.compile("a")\nheader.sub("b", s)\n',
    ],
)
def test_compiled_binding_ignores_other_receivers_9591(src):
    assert compiled_pattern_hits(src) == []
