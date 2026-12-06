"""#10126: an Ada unit declared by several files is picked by the GNAT project files that compile the importer.

A project's `Source_Dirs` (with its `with` / `extends` closure) says which alternative a build takes. An edge is
drawn only when every project holding the importer takes the same one file; anything else stays unlinked.
"""

import pytest

from gitgalaxy.core.ada_projects import AdaProjects
from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor

F4 = "dev/f4/stm32-device.ads"
F7 = "dev/f7/stm32-device.ads"
APP = "demo/src/main.adb"


def _tree(tmp_path, projects):
    for path, text in projects.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return str(tmp_path)


def _prj(body="", head="", name="P"):
    return f"{head}\nproject {name} is\n{body}\nend {name};\n"


def _dirs(*items):
    return "for Source_Dirs use (" + ", ".join(f'"{d}"' for d in items) + ");"


DEMO = _prj(_dirs("src"), 'with "../boards/f4.gpr";')
BOARD = _prj(_dirs("../dev/f4"))


def _pick(tmp_path, projects, importer=APP, candidates=(F4, F7)):
    return AdaProjects(_tree(tmp_path, projects)).pick(importer, list(candidates))


@pytest.mark.parametrize(
    "projects",
    [
        # a `with`ed board project
        {"demo/demo.gpr": DEMO, "boards/f4.gpr": BOARD},
        # the reference without its suffix, `limited with`, and a comma list
        {"demo/demo.gpr": _prj(_dirs("src"), 'limited with "aunit", "../boards/f4";'), "boards/f4.gpr": BOARD},
        # an `extends` chain
        {
            "demo/demo.gpr": 'project D extends "../common/c.gpr" is\n' + _dirs("src") + "\nend D;\n",
            "common/c.gpr": 'project C extends all "../boards/f4.gpr" is\n' + _dirs("gui") + "\nend C;\n",
            "boards/f4.gpr": BOARD,
        },
        # a recursive source dir
        {"all.gpr": _prj(_dirs("demo/**", "dev/f4/**"))},
        # string variables and `&`
        {
            "boards/f4.gpr": _prj('Root : String := "..";\nfor Source_Dirs use (Root & "/dev/f4/", Root & "/demo/src");')
        },
        # `X'Source_Dirs &` and `Project'Project_Dir`
        {
            "demo/demo.gpr": _prj(
                "for Source_Dirs use F4'Source_Dirs & (Project'Project_Dir & \"src\");", 'with "../boards/f4.gpr";'
            ),
            "boards/f4.gpr": BOARD,
        },
        # scenario branches that all give the one candidate
        {
            "all.gpr": _prj(
                _dirs("demo/src") + '\ncase Mode is\n when "a" => for Source_Dirs use Project\'Source_Dirs & ("dev/f4");'
                '\n when "b" => for Source_Dirs use Project\'Source_Dirs & ("dev/f4", "extra");\nend case;'
            )
        },
        # several projects that agree
        {"demo/demo.gpr": DEMO, "demo/other.gpr": DEMO, "boards/f4.gpr": BOARD},
        # a commented-out line is not read
        {"all.gpr": _prj(_dirs("demo/src", "dev/f4") + '\n-- for Source_Dirs use ("dev/f7");')},
        # a `with` cycle ends
        {
            "demo/demo.gpr": _prj(_dirs("src"), 'with "../boards/f4.gpr";'),
            "boards/f4.gpr": _prj(_dirs("../dev/f4"), 'limited with "../demo/demo.gpr";'),
        },
    ],
)
def test_the_project_files_pick_the_one_compiled_file(tmp_path, projects):
    assert _pick(tmp_path, projects) == F4


@pytest.mark.parametrize(
    "projects",
    [
        pytest.param({}, id="no-gpr"),
        pytest.param({"boards/f4.gpr": BOARD}, id="no-project-holds-the-importer"),
        pytest.param(
            {
                "demo/demo.gpr": DEMO,
                "boards/f4.gpr": BOARD,
                "demo/f7.gpr": _prj(_dirs("src", "../dev/f7")),
            },
            id="projects-disagree",
        ),
        pytest.param(
            {"demo/demo.gpr": DEMO, "boards/f4.gpr": BOARD, "demo/bare.gpr": _prj(_dirs("src"))},
            id="a-project-holds-no-candidate",
        ),
        pytest.param({"all.gpr": _prj(_dirs("demo/src", "dev/f4", "dev/f7"))}, id="a-project-holds-two"),
        pytest.param(
            {
                "all.gpr": _prj(
                    _dirs("demo/src") + '\ncase M is\n when "a" => for Source_Dirs use ("demo/src", "dev/f4");'
                    '\n when "b" => for Source_Dirs use ("demo/src", "dev/f7");\nend case;'
                )
            },
            id="scenarios-differ",
        ),
    ],
)
def test_no_single_answer_draws_nothing(tmp_path, projects):
    assert _pick(tmp_path, projects) is None


@pytest.mark.parametrize(
    "extra",
    [
        'for Source_Dirs use ("src", external ("DIR", "x"));',
        "for Source_Dirs use (Other.Dir);",
        'for Source_Dirs use ("/opt/ada/src");',
        'D := "a";\nD := "b";\nfor Source_Dirs use (D);',
        'D := D & "a";\nfor Source_Dirs use (D);',
        'for Excluded_Source_Dirs use ("x");',
        'for Excluded_Source_Files use ("a.ads");',
        'for Source_Files use ("a.ads");',
        'for Source_List_File use "list.txt";',
        'for Locally_Removed_Files use ("a.ads");',
        'package Naming is\n for Spec_Suffix ("Ada") use ".1.ada";\nend Naming;',
    ],
)
def test_an_unreadable_project_refuses(tmp_path, extra):
    board = _prj(_dirs("../dev/f4") + "\n" + extra)
    assert _pick(tmp_path, {"demo/demo.gpr": DEMO, "boards/f4.gpr": board}) is None


@pytest.mark.parametrize(
    "head, project",
    [
        ('with "../gone/lib.gpr";', "project D is"),
        ("", 'project D extends "base.gpr" is'),
        # a bare name that is not beside the project but is somewhere in the repo: a search path finds it
        ('with "shared";', "project D is"),
    ],
)
def test_a_reference_that_cannot_be_followed_refuses(tmp_path, head, project):
    demo = f"{head}\n{project}\n{_dirs('src', '../dev/f4')}\nend D;\n"
    assert _pick(tmp_path, {"demo/demo.gpr": demo, "lib/shared.gpr": _prj()}) is None


def test_default_and_empty_source_dirs(tmp_path):
    importer, near = "demo/main.adb", "demo/stm32-device.ads"
    assert _pick(tmp_path, {"demo/d.gpr": _prj()}, importer, (near, F7)) == near
    abstract = {"demo/d.gpr": "abstract project D is\nend D;\n"}
    assert _pick(tmp_path / "b", abstract, importer, (near, F7)) is None


def test_no_root_and_windows_paths(tmp_path):
    assert AdaProjects(None).pick(APP, [F4, F7]) is None
    projects = {"demo/demo.gpr": DEMO, "boards/f4.gpr": BOARD}
    win = F4.replace("/", "\\")
    assert _pick(tmp_path, projects, APP.replace("/", "\\"), (win, F7)) == win


def _edges(root, decls, importer=APP, lang="ada", token="STM32.Device"):
    files = [{"path": importer, "lang_id": lang, "raw_imports": [token]}]
    files += [{"path": p, "lang_id": lang, "raw_imports": [], "declared_names": [token]} for p in decls]
    sensor = NetworkRiskSensor()
    sensor.root = root
    return {dst for (src, dst) in sensor._resolve_edges(files) if src == importer}


def test_the_sensor_draws_the_project_pick(tmp_path):
    root = _tree(tmp_path, {"demo/demo.gpr": DEMO, "boards/f4.gpr": BOARD})
    assert _edges(root, [F4, F7]) == {F4}
    assert _edges(None, [F4, F7]) == set()


def test_the_importers_own_directory_still_wins(tmp_path):
    root = _tree(tmp_path, {"demo/demo.gpr": DEMO, "boards/f4.gpr": BOARD})
    beside = "demo/src/stm32-device.ads"
    assert _edges(root, [F4, F7, beside]) == {beside}


def test_another_declaration_language_reads_no_gpr(tmp_path):
    root = _tree(tmp_path, {"demo/demo.gpr": DEMO, "boards/f4.gpr": BOARD})
    assert _edges(root, [F4, F7], lang="fortran") != {F4}
