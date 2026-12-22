"""#11127 (#10715): Groovy's `import static a.b.C.member` reaches C's file, and a dotted import is a path: the
last segment alone never binds a like-named file elsewhere (`org.junit.Assert` -> a local `x/Assert.groovy`)."""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor


def _edges(token, *paths):
    files = [{"path": "app.groovy", "lang_id": "groovy", "functions": [], "raw_imports": [token]}]
    files += [
        {"path": p, "lang_id": "java" if p.endswith(".java") else "groovy", "functions": [], "raw_imports": []}
        for p in paths
    ]
    return sorted(dst for src, dst in NetworkRiskSensor()._resolve_edges(files) if src == "app.groovy")


@pytest.mark.parametrize(
    ("token", "target"),
    [
        ("a.b.D.e", "a/b/D.groovy"),
        ("a.b.D.e", "a/b/D.java"),
        ("a.b.D.Inner", "src/main/groovy/a/b/D.groovy"),
    ],
)
def test_a_member_or_nested_import_reaches_the_owning_class(token, target):
    assert _edges(token, target) == [target]


@pytest.mark.parametrize(
    ("token", "other"),
    [
        ("org.junit.Assert", "x/Assert.groovy"),  # external class, local file of the same name
        ("org.junit.Assert.assertEquals", "x/Assert.groovy"),  # external static member
        ("org.foo.Bar.e", "x/e.groovy"),  # a file named like the member
    ],
)
def test_a_name_outside_the_repo_draws_no_edge(token, other):
    assert _edges(token, other) == []
