"""#10126 (import contract, R and HCL exception): a package or module is its folder, so an import of one held in
the repository is an edge to each file of the folder. Nothing else gets that expansion.
"""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor

HCL_TREE = (
    "main.tf",
    "m/a.tf",
    "m/b.tf",
    "m/vars.tfvars",
    "m/sub/c.tf",
    "envs/prod/main.tf",
    "other/z.tf",
)


def _edges(tmp_path, tree, importer, tokens, lang, desc=None):
    for rel, text in (desc or {}).items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    paths = dict.fromkeys((importer, *tree))
    files = [{"path": p, "lang_id": lang, "raw_imports": tokens if p == importer else []} for p in paths]
    sensor = NetworkRiskSensor()
    sensor.root = str(tmp_path)
    edges = sensor._resolve_edges(files)
    return {dst: e["import_statements"] for (src, dst), e in edges.items() if src == importer}


@pytest.mark.parametrize(
    "token, importer, targets",
    [
        ("./m", "main.tf", {"m/a.tf", "m/b.tf"}),
        ("../../m", "envs/prod/main.tf", {"m/a.tf", "m/b.tf"}),
        (".", "m/a.tf", {"m/b.tf"}),
        ("..", "m/sub/c.tf", {"m/a.tf", "m/b.tf"}),
        ("../other", "m/a.tf", {"other/z.tf"}),
    ],
)
def test_a_relative_module_source_is_an_edge_to_each_tf_file_of_the_folder(tmp_path, token, importer, targets):
    assert _edges(tmp_path, HCL_TREE, importer, [token], "hcl") == dict.fromkeys(targets, 1)


@pytest.mark.parametrize(
    "token",
    [
        "terraform-aws-modules/vpc/aws",
        "git::https://example.com/x.git//m",
        "github.com/org/repo",
        "./missing",
        "../../../outside",
        "m",
    ],
)
def test_a_module_source_that_is_no_repo_folder_draws_no_edge(tmp_path, token):
    assert _edges(tmp_path, HCL_TREE, "main.tf", [token], "hcl") == {}


R_TREE = (
    "pkg/R/a.R",
    "pkg/R/b.r",
    "pkg/R/sub/c.R",
    "pkg/R/data.txt",
    "pkg/tests/run.R",
    "one/R/only.R",
    "other/R/x.R",
    "fix1/R/f.R",
    "fix2/R/g.R",
    "fix1/tests/t.R",
    "script.R",
    "empty/tests/run.R",
)
DESC = {
    "pkg/DESCRIPTION": "Package: mypkg\nVersion: 1\n",
    "one/DESCRIPTION": "Package: onepkg\n",
    "other/DESCRIPTION": "Package: otherpkg\n",
    "fix1/DESCRIPTION": "Package: dup\n",
    "fix2/DESCRIPTION": "Package: dup\n",
    "empty/DESCRIPTION": "Package: dup\n",
}


@pytest.mark.parametrize(
    "token, importer, targets",
    [
        ("mypkg", "script.R", {"pkg/R/a.R", "pkg/R/b.r"}),
        ("mypkg", "pkg/tests/run.R", {"pkg/R/a.R", "pkg/R/b.r"}),
        ("onepkg", "script.R", {"one/R/only.R"}),
        ("dup", "fix1/tests/t.R", {"fix1/R/f.R"}),
        # a package with no R files still holds its own tests: the importer's package wins over the one with files
        ("dup", "empty/tests/run.R", set()),
    ],
)
def test_a_library_of_a_repo_package_is_an_edge_to_each_r_file_of_the_package(tmp_path, token, importer, targets):
    assert _edges(tmp_path, R_TREE, importer, [token], "r", DESC) == dict.fromkeys(targets, 1)


@pytest.mark.parametrize("token, importer", [("dup", "script.R"), ("ggplot2", "script.R"), ("mypkg", "pkg/R/a.R")])
def test_an_ambiguous_missing_or_self_package_draws_no_foreign_edge(tmp_path, token, importer):
    got = _edges(tmp_path, R_TREE, importer, [token], "r", DESC)
    assert got == ({"pkg/R/b.r": 1} if importer == "pkg/R/a.R" else {})


def test_no_other_language_expands_a_folder(tmp_path):
    assert _edges(tmp_path, HCL_TREE, "main.tf", ["./m"], "python") == {}
    assert _edges(tmp_path, R_TREE, "script.R", ["mypkg"], "ruby", DESC) == {}
