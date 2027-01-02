"""#5280: the progress page renders from fixtures, its denominators are fixed, the ETA never prints a date the numbers
cannot support, and the READMEs carry no hand-written status number (they link the generated page)."""

import json
import re
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import progress_report as pr  # noqa: E402

REPO = TOOLS.parents[1]
FIXTURE_REPORTS = REPO / "tests" / "fixtures" / "evidence_report"
END = "2026-10-16T12:00:00Z"


def issue(n, scope="core", state="open", created="2026-09-01T00:00:00Z", closed=None, milestone=None, extra=()):
    return {
        "number": n,
        "state": state,
        "created_at": created,
        "closed_at": closed,
        "labels": [f"scope:{scope}", *extra],
        "milestone": milestone,
    }


def cache(*issues):
    return {"fetched_at": END, "issues": list(issues)}


# ---- the ETA, both directions ---------------------------------------------------------------------------------------


def test_eta_is_not_converging_when_the_net_is_zero_or_positive():
    # 2 opened and 2 closed in the window: net 0
    zero = pr.issues_component(
        cache(
            issue(1),
            issue(2),
            issue(3, state="closed", created="2026-10-12T00:00:00Z", closed="2026-10-13T00:00:00Z"),
            issue(4, state="closed", created="2026-10-12T00:00:00Z", closed="2026-10-14T00:00:00Z"),
        )
    )
    assert zero["core_last_window"]["net_closed"] == 0 and zero["eta"] == pr.NOT_CONVERGING
    # 3 opened, 1 closed: the backlog grows
    grows = pr.issues_component(
        cache(
            issue(1, created="2026-10-12T00:00:00Z"),
            issue(2, created="2026-10-13T00:00:00Z"),
            issue(3, created="2026-10-14T00:00:00Z"),
            issue(4, state="closed", created="2026-08-01T00:00:00Z", closed="2026-10-14T00:00:00Z"),
        )
    )
    assert grows["core_last_window"]["net_closed"] == -2 and grows["eta"] == pr.NOT_CONVERGING


def test_eta_is_a_number_of_days_only_when_the_backlog_shrinks():
    # 10 open, 7 closed in the window and none opened: net 7 over 7 days = 1 a day -> 10 days
    issues = [issue(n) for n in range(1, 11)] + [
        issue(100 + n, state="closed", created="2026-08-01T00:00:00Z", closed="2026-10-13T00:00:00Z") for n in range(7)
    ]
    out = pr.issues_component(cache(*issues))
    assert out["core_last_window"] == {"opened": 0, "closed": 7, "net_closed": 7}
    assert out["eta"] == "10 days"


def test_eta_with_nothing_open_is_not_a_division():
    assert pr.eta(0, 0.0) == "none open"
    assert pr.eta(0, -3.0) == "none open"
    assert pr.eta(5, 0.0) == pr.NOT_CONVERGING
    assert pr.eta(5, -1.0) == pr.NOT_CONVERGING
    assert pr.eta(6, 2.0) == "3 days"


def test_the_window_edges_and_the_milestones_and_pull_requests():
    out = pr.issues_component(
        cache(
            issue(1, milestone=28),
            issue(2, state="closed", closed="2026-10-09T12:00:00Z", milestone=28),  # exactly 7 days back: outside
            issue(3, state="closed", closed="2026-10-09T12:00:01Z"),  # just inside
            {**issue(4), "pull_request": {"url": "x"}},  # a PR is not an issue
            issue(5, scope="frontier", created="2026-10-14T00:00:00Z", milestone=30),
            issue(6, scope="frontier", state="closed", created="2026-08-01T00:00:00Z", closed="2026-09-01T00:00:00Z"),
            issue(7, scope="sweep"),
            issue(8, scope="infra", state="closed", closed="2026-09-01T00:00:00Z"),
        )
    )
    assert out["core"] == {"open": 1, "closed": 2, "total": 3}
    assert out["core_milestone"] == {"number": 28, "open": 1, "closed": 1, "total": 2}
    assert out["core_last_window"]["closed"] == 1
    assert out["frontier"] == {"open": 1, "closed": 1, "total": 2, "found_last_window": 1}
    assert out["frontier_milestone"]["total"] == 1
    assert out["sweep"]["open"] == 1 and out["infra"]["closed"] == 1


def test_no_cache_and_no_token_is_not_measured_and_prints_no_number(tmp_path, monkeypatch):
    monkeypatch.setenv(pr.CACHE_ENV, str(tmp_path / "absent.json"))
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert pr.load_issues() is None
    assert pr.issues_component(None) == {"measured": False, "note": "not measured: no issues cache and no GITHUB_TOKEN"}


# ---- the burned-only CICS denominator -----------------------------------------------------------------------------


def _row(key, entry="full", translator="yes (3 options)", stub="yes"):
    return {"key": key, "entry": entry, "translator": translator, "stub": stub}


def test_cics_denominator_is_the_commands_a_burned_program_uses():
    census = {
        "READ": {"burned": 3, "non_burned": 9, "programs": 12},
        "XCTL": {"burned": 1, "non_burned": 0, "programs": 1},
        "ENGINE ONLY": {"burned": 1, "non_burned": 0, "programs": 1},
        "NAME ONLY": {"burned": 2, "non_burned": 0, "programs": 2},
        "DUMP": {"burned": 0, "non_burned": 5, "programs": 5},  # non-burned only: out of the denominator
        "(unlisted) INQUIRE": {"burned": 7, "non_burned": 0, "programs": 7},
        "(unparsed)": {"burned": 1, "non_burned": 0, "programs": 1},
    }
    rows = [
        _row("READ"),
        _row("XCTL", translator="refused whole"),
        _row("ENGINE ONLY", entry="engine-only", stub="refused whole"),
        _row("NAME ONLY", entry="name-only", translator="refused whole", stub="refused whole"),
        _row("DUMP", entry="name-only", translator="refused whole", stub="refused whole"),
        _row("OTHER"),
    ]
    out = pr.cics_component(census, rows)
    assert out["burned_commands"] == 6
    assert out["modelled_both_runtimes"] == 1
    assert out["not_modelled"] == 5
    assert out["unlisted_or_unparsed"] == 2  # the unlisted and unparsed forms are in, and never modelled
    assert "DUMP" not in out["not_modelled_commands"]
    assert out["spec"] == {
        "entries": 6,
        "full": 3,
        "engine_only": 1,
        "name_only": 2,
    }  # the whole spec: frontier context


# ---- the rest of the components ---------------------------------------------------------------------------------------


def test_rules_and_mutation_components():
    rules = {
        "rules": [
            {"status": "MATCHED", "calibration": "uncalibrated"},
            {"status": "MATCHED", "calibration": "z/OS 2.5"},
            {"status": "DIFFERS"},
            {"status": "ASSUMED", "calibration": "uncalibrated"},
        ]
    }
    out = pr.rules_component(rules)
    assert out["status"] == {"MATCHED": 2, "DIFFERS": 1, "ASSUMED": 1, "REFUSED": 0}
    assert out["measured_on_zos"] == 1
    t = {"killed": 9, "survived": 3, "equivalent": 1, "unreachable": 1}
    mut = pr.mutation_component({"ports": [{"total": t}, {"total": t}]})
    assert (mut["killed"], mut["adjusted_total"], mut["raw_total"]) == (18, 20, 24)
    assert mut["adjusted_kill_pct"] == 90.0 and mut["raw_kill_pct"] == 75.0


def test_crucibles_component():
    out = pr.crucibles_component(
        {
            "crucible_ref": "v1",
            "programs": {"a/A": {"scenarios": {"s1": {}, "s2": {}}}, "b/B": {"scenarios": {"s": {}}}},
        },
        {"pinned_ref": "v2", "horrors": {"H1": "PASS", "H2": "FAIL"}},
    )
    assert out["cics_crucible"] == {"ref": "v1", "programs": 2, "scenarios": 3}
    assert out["estate_crucible"] == {"ref": "v2", "horrors": 2, "pass": 1, "levels": []}


def test_a_level_construct_is_built_only_when_all_its_horrors_are_pinned():
    plan = {"levels": [{"name": "Lv", "region": 1, "app": "LV", "about": "x", "issues": [1], "constructs": [
        {"name": "pinned", "horrors": ["H1", "H2"]},
        {"name": "half pinned", "horrors": ["H2", "H9"]},
        {"name": "planned", "horrors": []},
    ]}]}  # fmt: skip
    (lv,) = pr.estate_levels(plan, {"horrors": {"H1": "PASS", "H2": "FAIL"}})
    assert (lv["built"], lv["constructs"], lv["horrors"], lv["pass"]) == (1, 3, 2, 1)
    assert lv["built_pct"] == 33.3 and lv["next"] == ["half pinned", "planned"] and lv["first_run"] is None


def test_the_committed_level_plan_names_only_pinned_or_merged_horrors():
    """A built construct's horrors are all in the baseline; a construct is never half pinned (an id typo or a
    renumbered horror would read as built-but-missing)."""
    plan = json.loads(pr.ESTATE_LEVELS.read_text())
    pinned = json.loads(pr.ESTATE_CRUCIBLE.read_text())["horrors"]
    names = [lv["name"] for lv in plan["levels"]]
    assert names[0] == "Batch Badlands" and len(set(names)) == len(names)
    for lv in plan["levels"]:
        assert lv["constructs"], lv["name"]
        for c in lv["constructs"]:
            hit = [h for h in c["horrors"] if h in pinned]
            assert not hit or len(hit) == len(c["horrors"]), (lv["name"], c["name"])


def test_a_recorded_first_run_is_complete_and_consistent():
    """Open World rule 5 (#7065): a level's first-time run is recorded once, with its date, the engine commit and the
    key; its scan numbers add up and name every failing horror, and it reaches the report and the slide."""
    plan = json.loads(pr.ESTATE_LEVELS.read_text())
    pinned = json.loads(pr.ESTATE_CRUCIBLE.read_text())["horrors"]
    recorded = [lv for lv in plan["levels"] if lv["first_run"]]
    assert {
        "Batch Badlands",
        "Alternate Index Archipelago",
        "Warlords of the Message Seas",
        "The Hierarchy Keep",
    } <= {lv["name"] for lv in recorded}
    for lv in recorded:
        fr = lv["first_run"]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", fr["date"]), lv["name"]
        assert re.fullmatch(r"[0-9a-f]{7,40}", fr["engine"]), lv["name"]
        assert re.fullmatch(r"v\d+\.\d+\.\d+", fr["key"]), lv["name"]
        scan = fr["scan"]
        assert scan["pass"] + len(scan["fail"]) == scan["horrors"], lv["name"]
        assert set(scan["fail"]) <= set(pinned), lv["name"]
        tr = fr["translate"]
        assert tr["whole"] + tr["holes"] + tr["refused"] == tr["programs"], lv["name"]
    for lv in plan["levels"]:
        now = lv.get("latest_translate")
        if now:  # development data beside the first-time number (rule 5): it adds up, and it never replaces first_run
            assert lv["first_run"], lv["name"]
            assert now["whole"] + now["holes"] + now["refused"] == now["programs"], lv["name"]
            assert 0 <= now["translated"] <= now["statements"], lv["name"]
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", now["date"]), lv["name"]
            assert now["date"] >= lv["first_run"]["date"], lv["name"]
            assert re.fullmatch(r"[0-9a-f]{7,40}", now["engine"]) and re.fullmatch(r"v\d+\.\d+\.\d+", now["key"])
    out = pr.estate_levels(plan, {"horrors": pinned})
    assert {lv["name"]: lv.get("latest_translate") for lv in out} == {
        lv["name"]: lv.get("latest_translate") for lv in plan["levels"]
    }
    assert {lv["name"]: lv["first_run"]["date"] for lv in out if lv["first_run"]} == {
        lv["name"]: lv["first_run"]["date"] for lv in recorded
    }


def test_estate_levels_members_match_the_pinned_key():
    """members_at_pin is the level app's COBOL / JCL count in the pinned release's key; checked against a local
    estate-crucible clone when one is present (ESTATE_CRUCIBLE_PATH, else ../estate-crucible beside the checkout)."""
    import os
    import subprocess
    from collections import Counter

    repo = Path(os.environ.get("ESTATE_CRUCIBLE_PATH") or pr.REPO.parent / "estate-crucible")
    ref = json.loads(pr.ESTATE_CRUCIBLE.read_text())["pinned_ref"]
    r = subprocess.run(["git", "-C", str(repo), "show", f"{ref}:key/manifest.json"], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"no estate-crucible clone with tag {ref} at {repo}")
    members = json.loads(r.stdout)["members"].values()
    count = Counter((m["app"], m["language"]) for m in members)
    for lv in json.loads(pr.ESTATE_LEVELS.read_text())["levels"]:
        want = {"cobol": count[(lv["app"], "cobol")], "jcl": count[(lv["app"], "jcl")]}
        assert lv["members_at_pin"] == want, lv["name"]


def test_below_l4_names_the_ruling_or_the_next_step(monkeypatch):
    hold = {"kind": "owner_held", "issue": "#7577", "reason": "r", "short": "s"}
    monkeypatch.setitem(
        pr.ladder_exclusions.HELD_BELOW_L4, ("cics-banking-sample-application-cbsa", "bankdata.cbl"), hold
    )
    reports = {
        "aws-mainframe-modernization-carddemo": {"programs": [
            {"program": "app/cbl/CBEXPORT.cbl", "level": "L0"},
            {"program": "app/cbl/COSGN00C.cbl", "level": "L4"},
        ]},
        "cics-banking-sample-application-cbsa": {"programs": [
            {"program": "src/base/cobol_src/BANKDATA.cbl", "level": "L3", "next": ["branch coverage"]},
            {"program": "src/base/cobol_src/XYZ.cbl", "level": "L2*", "next": ["paragraph coverage"]},
        ]},
    }  # fmt: skip
    out = {b["program"]: b for b in pr.below_l4(reports)}
    assert set(out) == {"CBEXPORT", "BANKDATA", "XYZ"}
    assert (out["CBEXPORT"]["kind"], out["CBEXPORT"]["issue"]) == ("source_defect", "#5866")
    assert (out["BANKDATA"]["kind"], out["BANKDATA"]["issue"]) == ("owner_held", "#7577")
    assert out["XYZ"] == {"estate": "cics-banking-sample-application-cbsa", "program": "XYZ", "level": "L2",
                          "kind": "open", "issue": None, "why": "paragraph coverage"}  # fmt: skip


def test_below_l4_names_the_health_callees_that_were_never_published():
    # #11192 (owner, 2026-12-16): HCMRESTW and HCTRESTW stop at L3 on callees no one published; the slide says so
    reports = {"example-health-apis": {"programs": [
        {"program": "HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCMRESTW.cbl", "level": "L3"},
        {"program": "HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCTRESTW.cbl", "level": "L3"},
        {"program": "HCAZ_Source/IBMUSER.ZMOBILE.COBOL/HCPRESTW.cbl", "level": "L3", "next": ["branch coverage"]},
    ]}}  # fmt: skip
    out = {b["program"]: b for b in pr.below_l4(reports)}
    for name, callee in (("HCMRESTW", "HCM1BU01"), ("HCTRESTW", "HCT1BU01")):
        assert (out[name]["kind"], out[name]["issue"]) == ("clone_defect", "#11192")
        assert callee in out[name]["why"] and "never published" in out[name]["why"]
    assert out["HCPRESTW"]["kind"] == "open"  # its callees are in cics-genapp: borrowed under #11192, not held
    assert pr.ladder_exclusions.KIND_SHORT["clone_defect"] == "Missing file"


def test_ladder_percentages_and_the_era_table():
    progs = [{"level": lv, "translation": {"whole": lv != "L0"}} for lv in ("L0", "L1", "L2", "L4", "L4", "L5")]
    out = pr.ladder(progs)
    assert out["l2_plus"] == 4 and out["l4_plus"] == 3 and out["l5"] == 1 and out["translated_whole"] == 5
    assert out["l2_plus_pct"] == 66.7 and out["l4_plus_pct"] == 50.0
    total = pr.sum_ladders([out, out])
    top = pr.ladder([{"level": lv, "translation": {"whole": True}} for lv in ("L4", "L5", "L6")])
    assert (top["l5"], top["l6"], top["l4_plus"]) == (2, 1, 3) and pr.sum_ladders([top, top])["l5"] == 4
    assert total["programs"] == 12 and total["l2_plus"] == 8 and total["levels"]["L4"] == 4
    eras = pr.era_table({"x": [("2", "L4"), ("2", "L1"), ("none", "L2")], "y": [("4", "L5")]})
    assert eras["2"] == {"programs": 2, "l2_plus": 1, "l4_plus": 1}
    assert eras["none"]["l2_plus"] == 1 and eras["4"]["l4_plus"] == 1 and eras["0"]["programs"] == 0


# ---- the whole page, from fixtures ---------------------------------------------------------------------------------


@pytest.fixture
def report(tmp_path, monkeypatch):
    pytest.importorskip("tree_sitter_language_pack")  # cics_spec_status reads the det translator live
    import readiness_report

    monkeypatch.setattr(readiness_report, "REPORTS", FIXTURE_REPORTS)
    c = tmp_path / "issues.json"
    c.write_text(json.dumps(cache(issue(1, milestone=28), issue(2, scope="frontier", created="2026-10-14T00:00:00Z"))))
    monkeypatch.setenv(pr.CACHE_ENV, str(c))
    pr._issues_once.cache_clear()
    yield pr.gather()
    pr._issues_once.cache_clear()


def test_a_burned_estate_without_an_inventory_is_on_the_ladder_but_not_in_the_eras(tmp_path, monkeypatch):
    # a burned estate with a published report and no feature inventory yet (blind 1 was one until its clone was
    # recovered from the CI cache): an invented name, added to the burned list for this test only
    pytest.importorskip("tree_sitter_language_pack")
    import shutil

    import estate4_draw
    import readiness_report

    monkeypatch.setattr(estate4_draw, "BURNED_NAMES", estate4_draw.BURNED_NAMES | {"uninventoried-fixture"})

    reports = tmp_path / "reports"
    shutil.copytree(FIXTURE_REPORTS, reports)
    donor = next(d for d in sorted(reports.iterdir()) if (d / "report.json").is_file())
    (reports / "uninventoried-fixture").mkdir()
    shutil.copy(donor / "report.json", reports / "uninventoried-fixture" / "report.json")
    monkeypatch.setattr(readiness_report, "REPORTS", reports)
    monkeypatch.delenv(pr.CACHE_ENV, raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    pr._issues_once.cache_clear()
    try:
        rep = pr.gather()
    finally:
        pr._issues_once.cache_clear()
    n = rep["ladder"]["estates"]["uninventoried-fixture"]["programs"]
    assert n and rep["eras_undated"] == {"uninventoried-fixture": n}
    assert sum(r["programs"] for r in rep["eras"].values()) == rep["ladder"]["total"]["programs"] - n


def test_the_page_has_all_five_sections_and_the_fixed_denominator(report):
    text = pr.render(report)
    for head in (
        "## 1. Burned-estate ladder",
        "## 2. Components",
        "## 3. Eras",
        "## 4. Core burn-down",
        "## 5. Gap Atlas",
    ):
        assert head in text
    n = sum(
        len(json.loads((d / "report.json").read_text())["programs"]) for d in FIXTURE_REPORTS.iterdir() if d.is_dir()
    )
    assert report["ladder"]["total"]["programs"] == n
    assert report["components"]["translator"]["of"] == n
    assert "not z/OS" in text and report["commit"] in text
    assert pr.NOT_CONVERGING in text  # one open core issue, none closed: the rule shows on the page
    assert json.loads(pr.render_json(report))["format"] == pr.FORMAT


def test_the_page_never_says_proven_bare(report):
    # the evidence wording policy: levels and counts; the word only as part of an identifier
    assert not re.search(r"(?<![\w])proven(?![\w])", pr.render(report), re.I)


def test_two_renders_are_identical(report):
    assert pr.render(report) == pr.render(report)
    assert pr.render_json(report) == pr.render_json(report)


def test_an_estate_report_that_is_not_burned_is_refused():
    assert pr.burned_estates_ok(["cics-genapp", "zecs"]) == []
    assert pr.burned_estates_ok(["cics-genapp", "some-census-repo"]) == ["some-census-repo"]


# ---- the READMEs hold no hand-written number --------------------------------------------------------------------------

READMES = ("README.md", "gitgalaxy/tools/cobol_to_java/README.md")
PAGE = "generated/docs/language_status/progress.md"
# a count of estates, programs, commands, scenarios, records, mutants or ports, a fraction, or a percentage
COUNT = re.compile(
    r"(?<!Java )\b\d[\d,]*(?:\.\d+)?\s*(?:/\s*\d|%)|\b\d[\d,]*\s+(?:programs?|estates?|commands?|scenarios?|records?|mutants?|ports?)\b"
    r"|\b(?:six|seven|eight|nine)\s+(?:public|burned|reference)\s+estates?\b",
    re.I,
)


def _section(text, start, stop=None):
    a = text.index(start)
    b = text.index(stop, a + len(start)) if stop else len(text)
    return text[a:b]


def _prose_only(text):
    # a <details> block is a dated, labelled snapshot (the model-written ports table), not a live status number
    return re.sub(r"<details>.*?</details>", "", text, flags=re.S)


def test_the_cics_to_java_readmes_carry_no_hand_written_status_number():
    hits = []
    for rel in READMES:
        text = (REPO / rel).read_text(encoding="utf-8")
        if rel == "README.md":
            text = _section(text, "## CICS to Java, built on the scanner", "\n## ")
            # the CICS tile of the hero table (the other tiles are the scanner's numbers, not this status)
            tiles = re.findall(r"<td[^>]*>.*?</td>", (REPO / rel).read_text(encoding="utf-8"), flags=re.S)
            text += "\n".join(t for t in tiles if "CICS" in t)
        for n, line in enumerate(_prose_only(text).splitlines(), 1):
            for m in COUNT.finditer(line):
                hits.append(f"{rel}: {m.group(0)!r} in {line.strip()[:90]!r}")
    assert not hits, "hand-written numbers (read them off the progress page instead, #5280):\n" + "\n".join(hits)


@pytest.mark.parametrize("rel", READMES)
def test_each_readme_points_at_the_generated_progress_page(rel):
    assert PAGE in (REPO / rel).read_text(encoding="utf-8")


def test_the_readmes_do_not_carry_a_marker_block():
    """The docs bot never writes to main (#5057), so a rendered block would go stale: the READMEs link instead."""
    for rel in READMES:
        assert "progress:begin" not in (REPO / rel).read_text(encoding="utf-8")


def test_det_survey_is_a_dated_snapshot_with_no_current_proof_count():
    text = (REPO / "docs/language_status/det_survey.md").read_text(encoding="utf-8")
    assert "Dated historical snapshot" in text and PAGE in text
    assert "programs are proven" not in text


# ---- docs/language_status pages that quote a status count are dated snapshots (#5282) ---------------------------------

SNAPSHOT_PAGES = (
    "det_survey.md",
    "det_port_design.md",
    "cics_mainframe_facts.md",
    "construct_correspondence.md",
)


@pytest.mark.parametrize("name", SNAPSHOT_PAGES)
def test_a_status_page_with_counts_is_a_dated_snapshot_pointing_at_the_progress_page(name):
    text = (REPO / "docs/language_status" / name).read_text(encoding="utf-8")
    assert re.search(r"Dated historical snapshot \(\d{4}-\d{2}-\d{2}\)", text), name
    assert PAGE in text, name


def test_no_status_page_states_a_current_proof_count_undated():
    text = (REPO / "docs/language_status/det_port_design.md").read_text(encoding="utf-8")
    assert "**Status (2026-10-02): 48 programs" not in text
    assert "Breadth outside CardDemo** is" not in text


def test_fact_ownership_quotes_no_corpus_size():
    text = (REPO / "docs/language_status/fact_ownership.md").read_text(encoding="utf-8")
    universe = _section(text, "- **Universe:**", "- **Engine side:**")
    assert not re.search(r"\b\d+\s+(?:sources|programs|copybooks|COBOL programs)\b", universe), universe


# ---- the READMEs that quoted a command / program count by hand (#5282, reusing the guard above) -----------------------

SWEPT_READMES = (
    "gitgalaxy/standards/cics/README.md",
    "gitgalaxy/tools/cobol_to_cobol/README.md",
    "tests/README.md",
    "docs/ecosystem.md",
    "docs/self_scan/README.md",
)


@pytest.mark.parametrize("rel", SWEPT_READMES)
def test_a_swept_readme_carries_no_hand_written_status_number(rel):
    text = _prose_only((REPO / rel).read_text(encoding="utf-8"))
    hits = [f"{m.group(0)!r} in {line.strip()[:90]!r}" for line in text.splitlines() for m in COUNT.finditer(line)]
    assert not hits, f"{rel}: hand-written numbers (read them off the generated page, #5282):\n" + "\n".join(hits)


# ---- #8888: the S ladder (system testing), a second axis beside L0-L5 ------------------------------------------------
def test_job_cases_name_their_corpus_and_jcl_job():
    jobs = pr.job_cases()
    assert "TRANREPT" in jobs.get("aws-mainframe-modernization-carddemo", [])
    assert all(names == sorted(set(names)) for names in jobs.values())


def test_the_s_ladder_counts_jobs_at_s0_s1_and_s2_without_double_counting():
    sy = pr.system_ladder(10, ["TRANREPT"])
    assert sy["levels"] == {
        "S0": 10,
        "S1": None,
        "S2": 0,
        "S3": None,
        "S4": None,
        "S5": None,
    }  # a written job case moves nothing
    assert sy["measured"] == ["S0", "S2"] and sy["job_cases"] == ["TRANREPT"]
    assert pr.system_ladder(10, [], proven=["A", "B", "A"])["levels"]["S2"] == 2
    assert pr.system_ladder(1, [], proven=["A", "B"])["levels"] == {
        "S0": 0,
        "S1": None,
        "S2": 1,
        "S3": None,
        "S4": None,
        "S5": None,
    }
    # S1 + S2, cumulative (owner 2026-12-07, #10208): B's case passes but B is not wired, so B stays at S0 and is
    # listed; A is wired and proven (S2), C and D wired only (S1); counts sum to total jobs
    sy_both = pr.system_ladder(10, ["A", "B"], proven=["A", "B"], wired=["A", "C", "D"])
    assert sy_both["measured"] == ["S0", "S1", "S2"]
    assert sy_both["levels"] == {"S0": 7, "S1": 2, "S2": 1, "S3": None, "S4": None, "S5": None}
    assert sy_both["wired_jobs"] == ["A", "C", "D"]
    assert sy_both["chain_proven"] == ["A", "B"]
    assert sy_both["s2_without_s1"] == ["B"]
    assert sy_both["denominator"] == "all jobs" and sy_both["of"] == 10


def test_the_s_ladder_counts_operating_jobs_only_by_file_and_position():  # #10208
    # two jobs named DUP in different files: one operating and wired, one build; a name alone would count both
    classes = {
        "counts": {"operating": 3, "build": 2, "unclassified": 1},
        "operating_keys": {"a.jcl#0": "DUP", "b.jcl#0": "PROVEN", "c.jcl#0": "AHEAD"},
    }
    wired_keys = ["a.jcl#0", "b.jcl#0", "z.jcl#0"]  # z.jcl#0 is wired but a build job: not on the S bar
    sy = pr.system_ladder(6, [], proven=["PROVEN", "AHEAD"], wired=["DUP", "PROVEN", "Z"], classes=classes,
                          wired_keys=wired_keys)  # fmt: skip
    assert sy["denominator"] == "operating" and sy["of"] == 3 and sy["jobs"] == 6
    assert sy["levels"] == {"S0": 1, "S1": 1, "S2": 1, "S3": None, "S4": None, "S5": None}  # sums to the operating jobs
    assert sy["s2_without_s1"] == ["AHEAD"]  # its case passes, it is not wired: counted at S0, listed
    assert sy["classes"] == {"operating": 3, "build": 2, "unclassified": 1}
    lines = "\n".join(pr._system_ladder_lines({"est": {"system": sy}}, "src"))
    assert "| `est` | 6 | 2 | 1 | 3 | 1 | 1 |" in lines and "`est` AHEAD" in lines
    assert "operating jobs only" in lines and "cumulative" in lines


def test_the_recorded_s_fixtures_share_their_job_keys():  # #10208: job_class and s1_wired key jobs the same way
    import job_class
    import s1_wired

    classes, s1 = job_class.load(), s1_wired.load()
    for estate, row in s1.items():
        census = len(row.get("census_jobs") or [])
        keys = set(row.get("wired_keys") or [])
        assert len(keys) == row["counts"]["wired_both"], estate
        op = set((classes.get(estate) or {}).get("operating_keys") or {})
        assert len(op) == (classes.get(estate) or {}).get("counts", {}).get("operating", 0), estate
        assert census >= 0  # names may repeat; the keys above are what the ladder counts


def test_s3_moves_only_an_s2_job_up_and_is_not_measured_without_a_record():
    classes = {"operating_keys": {"a#0": "A", "b#0": "B", "c#0": "C"}}
    kw = {"classes": classes, "wired_keys": ["a#0", "b#0", "c#0"], "wired": ["A", "B", "C"]}
    sy = pr.system_ladder(3, [], proven=["A", "B"], s3=["A", "C"], **kw)  # C is not at S2, so it stays at S1
    assert sy["levels"] == {"S0": 0, "S1": 1, "S2": 1, "S3": 1, "S4": None, "S5": None} and sy["measured"][-1] == "S3"
    assert pr.system_ladder(3, [], proven=["A", "B"], **kw)["levels"]["S3"] is None


def test_a_job_credited_on_an_assumption_is_a_count_of_its_own():
    classes = {"operating_keys": {"a#0": "A", "b#0": "B", "c#0": "C"}, "counts": {"operating": 3}}
    kw = {"classes": classes, "wired_keys": ["a#0", "b#0"], "wired": ["A", "B"], "proven": ["A"]}
    plain = pr.system_ladder(3, [], **kw)
    sy = pr.system_ladder(3, [], assumed_credit={"A", "B", "C"}, **kw)  # A is proven and C is not wired: only B
    assert sy["s2_assumed"] == 1 and sy["levels"] == plain["levels"] and "s2_assumed" not in plain
    row = next(ln for ln in pr._system_ladder_lines({"e": {"system": sy}}, "x") if ln.startswith("| `e`"))
    assert "| 0 |" in row and "| 1 + 1 assumed |" in row


def test_assumed_jobs_count_once_at_their_highest_rung_and_move_no_proven_count():
    names = {"p": "PROVEN", "a": "AT2", "b": "AT3", "c": "AT4", "d": "NOT_AT2"}
    kw = {"classes": {"operating_keys": names, "counts": {"operating": 5}}, "wired_keys": list(names),
          "wired": list(names.values()), "proven": ["PROVEN"], "s3": ["PROVEN"], "s4": []}  # fmt: skip
    plain = pr.system_ladder(5, [], **kw)
    sy = pr.system_ladder(5, [], assumed_credit={"AT2", "AT3", "AT4"}, s3_assumed={"AT3", "AT4", "NOT_AT2"},
                          s4_assumed={"AT4", "AT2", "PROVEN"}, **kw)  # fmt: skip
    assert sy["levels"] == plain["levels"]
    # PROVEN keeps its proven S3 place and is at S4 on an assumption
    assert (sy["s2_assumed"], sy["s3_assumed"], sy["s4_assumed"], sy["assumed_from_s1"]) == (1, 1, 2, 3)
    row = next(ln for ln in pr._system_ladder_lines({"e": {"system": sy}}, "x") if ln.startswith("| `e`"))
    assert "| 0 + 1 assumed | 1 + 1 assumed | 0 + 2 assumed | not measured |" in row


def test_a_one_way_s4_credit_is_labelled():
    classes = {"operating_keys": {"a#0": "A"}, "counts": {"operating": 1}}
    sy = pr.system_ladder(1, [], classes=classes, wired_keys=["a#0"], wired=["A"], proven=["A"], s3=["A"], s4=["A"])
    said = lambda s: [ln for ln in pr._system_ladder_lines({"e": {"system": s}}, "x") if "one-way" in ln]  # noqa: E731
    assert not said(sy)
    assert said({**sy, "s4_one_way": ["A"]})[0].endswith("and not back: `e` A.")


def test_each_level_app_has_its_own_system_row_and_is_in_no_estate_total(report):
    import s1_wired

    level = s1_wired.LEVEL_ESTATE
    assert level not in report["ladder"]["estates"]
    rows = report["ladder"]["open_world_system"]
    assert set(rows) == set(s1_wired.LEVEL_APPS)
    text = pr.render(report)
    for app, row in rows.items():
        sy = row["system"]
        assert sum(v or 0 for v in sy["levels"].values()) == sy["of"] == sy["classes"]["operating"]
        assert f"| `{level}/{app}` | {sy['jobs']} |" in text


def test_the_level_estate_records_are_split_per_app_and_the_apps_add_up():
    """#12901: one row per level app in each record; a job name two apps share cannot be split, so it raises."""
    import job_class
    import s1_wired

    level = s1_wired.LEVEL_ESTATE
    s1_row, class_row = (m.load(m.RECORD)[level] for m in (s1_wired, job_class))
    split = pr.level_app_records(s1_row, class_row)
    assert set(split) == set(s1_wired.LEVEL_APPS)
    assert sum(a["counts"]["jobs"] for a, _, _ in split.values()) == s1_row["counts"]["jobs"]
    assert sorted(k for _, c, _ in split.values() for k in c["operating_keys"]) == sorted(class_row["operating_keys"])
    twice = {"apps": {"A": {"census_jobs": ["J"]}, "B": {"census_jobs": ["J"]}}}
    with pytest.raises(RuntimeError, match="two level apps"):
        pr.level_app_records(twice, {"apps": {"A": {}, "B": {}}})
    with pytest.raises(RuntimeError, match="no per-app rows"):
        pr.level_app_records({}, class_row)


def test_s4_moves_only_an_s3_job_up_and_is_not_measured_without_a_record():
    classes = {"operating_keys": {"a#0": "A", "b#0": "B", "c#0": "C"}}
    kw = {"classes": classes, "wired_keys": ["a#0", "b#0", "c#0"], "wired": ["A", "B", "C"], "proven": ["A", "B", "C"]}
    sy = pr.system_ladder(3, [], s3=["A", "B"], s4=["A", "C"], **kw)  # C is not at S3, so it stays at S2
    assert sy["levels"] == {"S0": 0, "S1": 0, "S2": 1, "S3": 1, "S4": 1, "S5": None} and sy["measured"][-1] == "S4"
    assert pr.system_ladder(3, [], s4=["A"], **kw)["levels"]["S4"] is None  # no S3 record: nothing to stand on


def test_s5_moves_only_an_s4_job_up_and_its_assumed_jobs_are_counted_once():
    names = {"a": "A", "b": "B", "c": "C", "d": "D"}
    kw = {"classes": {"operating_keys": names, "counts": {"operating": 4}}, "wired_keys": list(names),
          "wired": list(names.values()), "proven": ["A", "B", "C"], "s3": ["A", "B", "C"], "s4": ["A", "B"],
          "assumed_credit": {"D"}, "s3_assumed": {"D"}, "s4_assumed": {"D"}}  # fmt: skip
    sy = pr.system_ladder(4, [], s5=["A", "C"], s5_assumed={"D", "B"}, **kw)  # C is not at S4, so it stays at S3
    assert sy["levels"] == {"S0": 0, "S1": 1, "S2": 0, "S3": 1, "S4": 1, "S5": 1} and sy["measured"][-1] == "S5"
    # D counts once, at S5 and no longer at S4; B keeps its proven S4 place
    assert (sy["s5_assumed"], sy.get("s4_assumed"), sy["assumed_from_s1"], sy["assumed_from_s4"]) == (2, None, 1, 1)
    assert "S5" not in pr.system_ladder(4, [], **kw)["measured"]


def test_without_a_recorded_size_the_jobs_are_not_measured_never_zero():
    sy = pr.system_ladder(None, ["TRANREPT"])
    assert sy["jobs"] is None and set(sy["levels"].values()) == {None}


def _ow_program(app, name, level, whole=True):
    return {"program": f"estate/apps/{app}/cobol/{name}.cbl", "level": level, "translation": {"whole": whole}}


OW_REPORT = {
    "estate": "estate-crucible",
    "burned": True,
    "level_cap": {"level": "L4", "why": "L1-L4 only (#11407)"},
    "programs": [
        _ow_program("BDLD", "BDLDRPT", "L4"),
        _ow_program("BDLD", "BDLDDB2", "L4"),
        _ow_program("AIXA", "AIXAESD", "L4"),
        _ow_program("AIXA", "AIXAKSD", "L0", whole=False),
        _ow_program("MQSA", "MQSAPUT", "L1"),
    ],
}


def test_the_open_world_report_is_split_per_level_app():
    """#11407: one report covers four apps; the page and the slide draw one row each, so it is split by app."""
    out = pr.open_world_ladders(OW_REPORT)
    assert sorted(out) == ["AIXA", "BDLD", "MQSA"]  # HKEP has no program here, so it gets no row
    assert out["BDLD"]["programs"] == 2 and out["BDLD"]["levels"]["L4"] == 2
    assert out["AIXA"]["levels"] == {"L0": 1, "L1": 0, "L2": 0, "L3": 0, "L4": 1, "L5": 0, "L6": 0}
    assert out["AIXA"]["translated_whole"] == 1 and out["AIXA"]["l4_plus"] == 1
    assert out["MQSA"]["levels"]["L1"] == 1
    assert pr.open_world_ladders(None) == {} and pr.open_world_ladders({}) == {}


def test_a_program_outside_the_ruled_apps_is_refused_not_silently_dropped():
    """The ruling names four apps; anything else in the survey is a bug that must not vanish from the counts."""
    bad = {"programs": [_ow_program("BDLD", "BDLDRPT", "L4"), _ow_program("OTHER", "X", "L1")]}
    with pytest.raises(RuntimeError, match="OTHER"):
        pr.open_world_ladders(bad)


def test_a_level_row_carries_its_measured_ladder_and_the_cap():
    plan = {"levels": [{"name": "Batch Badlands", "region": 1, "app": "BDLD", "about": "JCL", "issues": [1],
                        "constructs": [{"name": "c", "horrors": ["H1"]}],
                        "members_at_pin": {"cobol": 5, "jcl": 19}}]}  # fmt: skip
    out = pr.crucibles_component(
        {"crucible_ref": "v1", "programs": {}}, {"pinned_ref": "v2", "horrors": {"H1": "PASS"}}, plan, OW_REPORT
    )
    ec = out["estate_crucible"]
    assert ec["level_cap"] == {"level": "L4", "why": "L1-L4 only (#11407)"}
    row = ec["levels"][0]
    assert row["ladder"]["programs"] == 2 and row["ladder"]["levels"]["L4"] == 2
    # members_at_pin counts COBOL members, the ladder counts surveyed programs: they are not the same number
    assert row["programs"] == 5
    # with no report the row keeps its hand-kept fields and says nothing above L1
    plain = pr.crucibles_component({"crucible_ref": "v1", "programs": {}}, {"pinned_ref": "v2", "horrors": {}}, plan)
    assert plain["estate_crucible"]["levels"][0]["ladder"] is None
    assert "level_cap" not in plain["estate_crucible"]


def test_the_page_shows_the_level_apps_with_their_cap():
    plan = {"levels": [{"name": "Batch Badlands", "region": 1, "app": "BDLD", "about": "JCL", "issues": [1],
                        "constructs": [{"name": "c", "horrors": ["H1"]}],
                        "members_at_pin": {"cobol": 5, "jcl": 19}}]}  # fmt: skip
    cc = pr.crucibles_component(
        {"crucible_ref": "v1", "programs": {}}, {"pinned_ref": "v2", "horrors": {"H1": "PASS"}}, plan, OW_REPORT
    )["estate_crucible"]
    lines = "\n".join(pr._open_world_lines(cc))
    assert "#11407" in lines and "capped at L4" in lines
    assert "| Batch Badlands | `BDLD` | 2 | 0 | 0 | 0 | 0 | 2 | n/a | n/a | 2 |" in lines
