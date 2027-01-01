"""#5286: the status slide renders from fixtures into valid XML, every number on it is the matching progress.json
value, GitHub-fed parts read "not measured" offline (never a number), both colour schemes are present, and the
READMEs show it as a picture linking to the full page."""

import copy
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import capability_ledger as cl  # noqa: E402
import progress_report as pr  # noqa: E402
import progress_slide as ps  # noqa: E402

REPO = TOOLS.parents[1]
FIXTURE_REPORTS = REPO / "tests" / "fixtures" / "evidence_report"
END = "2026-10-16T12:00:00Z"
IMAGE = "https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_status/progress.svg"
PAGE = "https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md"
READMES = ("README.md", "gitgalaxy/tools/cobol_to_java/README.md")


def _issue(n, scope="core", state="open", milestone=None):
    return {
        "number": n,
        "state": state,
        "created_at": "2026-09-01T00:00:00Z",
        "closed_at": None if state == "open" else "2026-10-15T00:00:00Z",
        "labels": [f"scope:{scope}"],
        "milestone": milestone,
    }


def _cache(epics=None):
    return {
        "fetched_at": END,
        "issues": [_issue(1, milestone=28), _issue(2, state="closed"), _issue(3, scope="frontier", milestone=30)],
        "milestones": [
            {"number": 10, "title": "Enter the Mainframe", "open_issues": 3, "closed_issues": 17},
            {"number": 28, "title": "Training Montage", "open_issues": 23, "closed_issues": 3},
        ],
        "title_counts": {"cics": {"total": 97, "closed": 78}, "cobol": {"total": 139, "closed": 123}},
        "epics": epics or {"4890": "open", "4891": "open", "4892": "open", "4893": "open", "4894": "open"},
    }


def _gather(tmp_path, monkeypatch, cache):
    pytest.importorskip("tree_sitter_language_pack")  # cics_spec_status reads the det translator live
    import readiness_report

    monkeypatch.setattr(readiness_report, "REPORTS", FIXTURE_REPORTS)
    path = tmp_path / "issues.json"
    if cache is not None:
        path.write_text(json.dumps(cache))
    monkeypatch.setenv(pr.CACHE_ENV, str(path))
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    pr._issues_once.cache_clear()
    try:
        return pr.gather()
    finally:
        pr._issues_once.cache_clear()


@pytest.fixture
def report(tmp_path, monkeypatch):
    return _gather(tmp_path, monkeypatch, _cache())


@pytest.fixture
def offline(tmp_path, monkeypatch):
    return _gather(tmp_path, monkeypatch, None)


def _titles(svg):
    root = ET.fromstring(svg)
    return [(e.text or "").strip() for e in root.iter("{http://www.w3.org/2000/svg}title")]


def _texts(svg):
    root = ET.fromstring(svg)
    return [(e.text or "").strip() for e in root.iter("{http://www.w3.org/2000/svg}text")]


def test_the_slide_is_valid_xml_and_renders_twice_identically(report):
    svg = ps.render(report)
    root = ET.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert ps.render(report) == ps.render(report)


def test_every_number_on_the_slide_is_the_progress_json_value(report):
    texts = _texts(ps.render(report))
    comp, lad, iss = report["components"], report["ladder"], report["issues"]
    want = [
        f"{comp['translator']['whole']} / {comp['translator']['of']}",
        f"{lad['total']['l2_plus']} / {lad['total']['programs']}",
        f"{comp['cics']['modelled_both_runtimes']} / {comp['cics']['burned_commands']}",  # the CICS ledger row
        f"{comp['det_mutation']['total']['caught']:,}",  # the L5 tile: planted bugs caught by tests
        f"Runtime fidelity: {comp['cobolrt_rules']['status'].get('MATCHED', 0)} of "
        f"{comp['cobolrt_rules']['rules']} rules match IBM",
        f"{iss['core']['closed']} / {iss['core']['total']}",
        str(iss["frontier"]["total"]),
        "78 / 97",
        "123 / 139",
        "85%  (17/20)",
    ]
    for w in want:
        assert w in texts, w
    assert f"{lad['total']['l4_plus']} / {lad['total']['programs']}" in texts  # the highlighted L4 tile
    # each row's L0-L5 level bar carries L4 and L5 directly as distinct segments
    titles = _titles(ps.render(report))
    if lad["total"]["levels"]["L4"]:
        assert f"All real codebases: {lad['total']['levels']['L4']} at L4 Every branch" in titles
    if lad["total"]["levels"]["L5"]:
        assert f"All real codebases: {lad['total']['levels']['L5']} at L5 Catches planted bugs" in titles
    for key, estate in lad["estates"].items():
        nm = ps.ESTATE_NAMES.get(key, key)
        if estate["levels"]["L4"]:
            assert f"{nm}: {estate['levels']['L4']} at L4 Every branch" in titles
        if estate["levels"]["L5"]:
            assert f"{nm}: {estate['levels']['L5']} at L5 Catches planted bugs" in titles
    for era, row in report["eras"].items():
        if era != "none" and row["programs"]:
            assert f"{row['programs']} programs" in texts
            assert f"same output (L2+): {row['l2_plus']} ({100 * row['l2_plus'] / row['programs']:.0f}%)" in texts


def _fresh(blind_draws=(1,), planned=17, with_l2=True):
    """A journey with the census rehearsal and blind draws, plus a trials ledger for draw 1."""
    est = [{
        "key": "census", "name": "Census", "kind": "census", "measure": "L1", "program_basis": 39,
        "first_contact": {"date": "d0", "value": 8, "total": 40, "source": "s"},
        "milestones": [{"value": 13, "total": 39, "prs": 108, "days": 3.3}],
        "series": [{"date": "2026-11-04 1:46 PM ET", "prs": 0, "value": 8, "accounted": None, "total": 40, "source": "s"},
                   {"date": "2026-11-07 8:42 PM ET", "prs": 108, "value": 13, "accounted": 37, "total": 39,
                    "source": "s"}],
    }]  # fmt: skip
    t0, l2_at, read = "2026-11-07 10:32 PM ET", "2026-11-11 06:50:22 UTC", "2026-11-13 1:17 PM UTC"
    for d in blind_draws:
        est.append({
            "key": f"blind-{d}", "name": f"Blind {d}", "kind": "blind", "draw": d, "estate": f"estate-{d}",
            "trial": f"trial-00{d}", "measure": "L1", "program_basis": 29,
            "first_contact": {"date": "d0", "value": 0, "total": 29, "source": "s"},
            "milestones": [{"value": 25, "total": 29, "prs": 5, "days": 0.4}],
            "series": [{"date": t0, "prs": 0, "value": 0, "accounted": 7, "total": 29, "source": "s"},
                       {"date": read, "prs": 68, "value": 28, "accounted": None, "total": 29, "source": "s"}],
            **({"l2_series": [{"date": t0, "prs": 0, "value": 0, "total": 29, "source": "s"},
                              {"date": "2026-11-10 12:10:24 UTC", "prs": 27, "value": 2, "total": 29, "source": "s"},
                              {"date": l2_at, "prs": 46, "value": 28, "total": 29, "source": "s"},
                              {"date": read, "prs": 68, "value": 28, "total": 29, "source": "s"}]} if with_l2 else {}),
        })  # fmt: skip
    progs = {f"P{i}": {"final": "proven@1", "attempts": [{"n": 1}]} for i in range(23)}
    progs |= {f"Q{i}": {"final": "proven@2(engine)", "attempts": [{"n": 1}, {"n": 2}]} for i in range(5)}
    trials = {"trials": [{"id": "trial-001", "estate": "estate-1", "closed": "2026-11-12", "eligible": list(progs),
                          "system": {"engine_version": "v2.12.0"}, "programs": progs}]}  # fmt: skip
    return pr.fresh_component({"estates": est}, trials, planned)


def test_fresh_code_is_counted_from_the_journey_and_the_trial_ledger():
    fr = _fresh()
    (c,), (b,) = fr["census"], fr["blind"]
    assert (c["l1"]["first"], c["l1"]["first_total"], c["l1"]["now"], c["accounted"]["now"]) == (8, 40, 13, 37)
    assert (b["l1"]["first"], b["l1"]["now"], b["l2"]["now"], b["l2"]["prs_to_now"]) == (0, 28, 28, 46)
    assert (b["l2"]["days_to_now"], b["l1"]["days_to_now"], c["l1"]["days_to_now"]) == (3.1, 5.4, 3.3)  # ET and UTC
    assert b["accounted"] is None  # measured at T0 only: an old reading is never shown as the current one
    ft = b["first_try"]
    assert (ft["proven_first"], ft["judged"], ft["proven_final"]) == (23, 28, 28)  # fixes never turn into first try


def test_a_date_that_does_not_parse_leaves_the_days_out():
    assert pr.journey_time("d0") is None and pr.journey_time(None) is None
    assert pr._climb([{"date": "d0", "prs": 0, "value": 0, "total": 2}, {"prs": 3, "value": 2, "total": 2}])[
        "days_to_now"] is None  # fmt: skip


def _panel_widths(svg):
    return {m[2]: float(m[1]) for m in re.finditer(r'<rect [^>]*width="([\d.]+)"[^>]*><title>Blind (\d+): ', svg)}


def test_every_planned_draw_has_a_slot_and_a_drawn_one_shows_its_climb_and_days(report):
    svg = ps.render({**report, "fresh": _fresh()})
    texts = _texts(svg)
    assert "Blind trials: 1 of 17 drawn" in texts
    assert texts.count("not yet drawn") == 16
    assert "0/29 → 28/29" in texts and "23 / 28" in texts and "82%" in texts
    assert "Same output (L2): 0 → 28 of 29" in texts and "46 PRs · 3.1 days" in texts
    assert "Blind 1: L2 from 0 to 28 of 29" in _titles(svg)
    assert not any("no blind codebase has been measured yet" in t for t in texts)
    # owner, 2026-11-13: right under the tiles, before the ladder; a drawn panel two cells wide while few are drawn
    assert texts.index("Blind trials: 1 of 17 drawn") < next(
        i for i, t in enumerate(texts) if t.startswith("Results:"))  # fmt: skip
    assert _panel_widths(svg)["1"] > 2 * 180


def test_from_wide_until_draws_a_drawn_panel_is_one_cell(report):
    many = ps.render({**report, "fresh": _fresh(blind_draws=tuple(range(1, ps.WIDE_UNTIL + 1)))})
    assert len(set(_panel_widths(many).values())) == 1 and max(_panel_widths(many).values()) < 200
    assert _texts(many).count("not yet drawn") == 17 - ps.WIDE_UNTIL


def test_the_census_is_not_on_the_slide_its_gains_are_on_the_capability_rows(report):
    # owner, 2026-11-13: no census card or row; what the trials made us build shows on the capability ledger instead
    svg = ps.render({**report, "fresh": _fresh()})
    texts = _texts(svg)
    assert not any("Census" in t or "8/40" in t for t in texts)
    found = {r["name"]: r["found"] for r in report["components"]["capabilities"]["rows"] if r.get("found")}
    assert {"Copybook search", "JSON GENERATE / PARSE", "Db2 embedded SQL"} <= set(found)
    for f in found.values():
        assert f in texts and f.startswith(("Gap found by ", "Tested by "))


def test_a_draw_without_cases_is_drawn_at_l1_never_l2(report):
    svg = ps.render({**report, "fresh": _fresh(blind_draws=(1, 2), with_l2=False)})
    texts = _texts(svg)
    assert "Translates whole (L1): 0 → 28 of 29" in texts and "68 PRs · 5.4 days" in texts
    assert not any(t.startswith("Same output (L2)") for t in texts)
    assert texts.count("not yet drawn") == 15


def test_with_no_fresh_code_the_section_is_absent(report):
    texts = _texts(ps.render({**report, "fresh": pr.fresh_component(None, None, 17)}))
    assert not any(t.startswith("Blind trials") for t in texts)


def test_the_family_rows_come_from_the_rules_families(report):
    texts = _texts(ps.render(report))
    for fam in ("SQL", "LE", "DLI"):
        c = report["components"]["cobolrt_rules"]["families"].get(fam, {})
        assert f"{c.get('MATCHED', 0)} / {sum(c.values())}" in texts
    c = report["components"]["cobolrt_rules"]["families"].get("MQ", {})
    assert any(f"{c.get('MATCHED', 0)} of {sum(c.values())} rules match IBM" in t for t in texts)


def test_offline_the_github_parts_are_not_measured_and_print_no_number(offline):
    assert offline["issues"]["measured"] is False
    svg = ps.render(offline)
    texts = _texts(svg)
    assert texts.count(ps.NOT_MEASURED) >= 4  # the four issue boxes
    assert any(t.startswith("Milestones: not measured") for t in texts)
    assert not any(re.search(r"\(\d+/\d+\)", t) for t in texts)  # no milestone fraction


def test_every_ledger_row_is_on_the_slide_with_its_state_and_count(report):
    texts = _texts(ps.render(report))
    joined = " ".join(texts)  # a long `have` is wrapped into consecutive lines (owner 2026-11-21: it ran under the bar)
    caps = report["components"]["capabilities"]
    for r in caps["rows"]:
        assert r["name"] in texts and " ".join(r["have"].split()) in joined
        assert cl.STATE_LABEL[r["state"]] in texts
        if r["of"]:
            assert f"{r['done']} / {r['of']}" in texts
    # a row with no list to count against gets no bar and no fraction (said once, in the subtitle)
    assert not any("no list to count against" in t for t in texts)
    assert sum(1 for t in texts if re.fullmatch(r"\d+ / \d+", t)) >= sum(1 for r in caps["rows"] if r["of"])


def test_a_state_comes_from_the_count_or_the_code_never_from_a_hand_typed_row():
    assert [cl.of_state(*c) for c in ((0, 7), (3, 7), (7, 7))] == ["none", "partial", "works"]
    assert cl.seen(cl.DET / "dfsort.py", "class Refused", "partial") == "partial"
    assert cl.seen(cl.DET / "dfsort.py", "code that went away", "partial") == "none"
    assert cl.seen(cl.DET / "no_such_file.py", "x", "works") == "none"


def test_the_language_row_leaves_out_the_families_that_are_not_cobol():
    rules = [
        {"family": "CBL", "status": "MATCHED"},
        {"family": "NUM", "status": "DIFFERS"},
        {"family": "CICS", "status": "MATCHED"},
    ]
    assert cl.family_counts(rules, cl.LANGUAGE_FAMILIES) == (1, 2)


def test_the_spec_tables_are_shown_as_depth_of_the_rules_not_as_more_rules(report):
    row = next(r for r in report["components"]["capabilities"]["rows"] if r["name"] == "Runtime spec tables")
    assert row["of"] is None and "part of the rules above" in row["note"]


def test_external_and_internal_estates_are_apart_and_the_levels_show_their_build(report):
    texts = _texts(ps.render(report))
    joined = " ".join(texts)
    bands = ["1. Training codebases", "All real codebases", "2. Our own test suites"]
    at = [joined.index(b) for b in bands]
    assert at == sorted(at)
    for lv in report["components"]["crucibles"]["estate_crucible"]["levels"]:
        assert lv["name"] in texts
        assert f"built {lv['built']} of {lv['constructs']} planned constructs ({lv['built_pct'] or 0:.0f}%)" in texts
        fr, now, lad = lv["first_run"], lv.get("latest_translate"), lv.get("ladder")
        if fr:  # the first-time number is measured once (rule 5) and stays on the right, whatever follows
            assert f"first run {fr['date']}: {fr['translate']['whole']} of {fr['translate']['programs']} whole" in texts
        else:
            assert "first run pending" in texts
        if lad:  # #11407: a published ladder is the measurement; the hand-kept numbers do not draw the row
            left = f"{lad['translated_whole']} of {lad['programs']} translate whole"
            assert (left + (f", {lad['l4_plus']} at L4" if lad["l4_plus"] else "")) in texts
        elif now:  # a re-measure sits beside the first-time number, which stays
            assert f"translated {now['whole']} of {now['programs']} whole" in texts
        elif fr:
            assert f"translated {fr['translate']['whole']} of {fr['translate']['programs']} whole" in texts
    # a level that has no translate run and no ladder says so instead of drawing a zero
    unrun = [
        lv
        for lv in report["components"]["crucibles"]["estate_crucible"]["levels"]
        if not lv["first_run"] and not lv.get("ladder")
    ]
    assert texts.count("Translate not yet run") >= len(unrun)
    assert "not translated yet by design" not in " ".join(texts)


def test_every_program_below_l4_is_named_with_its_reason(report):
    texts = _texts(ps.render(report))
    below = report["ladder"]["below_l4"]
    if not below:
        pytest.skip("the fixture estates have no program below L4")
    assert f"The {len(below)} not at every branch yet, each named: none dropped" in texts
    joined = " ".join(" ".join(texts).split())  # a long reason is wrapped over several lines, and stays whole
    for b in below:
        assert any(b["program"] in t for t in texts), b["program"]
        assert " ".join(b["why"].split()) in joined, b["why"]


def test_a_test_estate_is_shown_and_never_counted():
    prog = {"level": "L1", "program": "x/CAA.cbl", "translation": {"whole": True}}
    rep = pr.ladder([prog, {**prog, "level": "L0", "translation": {"whole": False}}])
    assert rep["levels"]["L1"] == 1 and rep["programs"] == 2
    out = pr._test_estate_lines({"cics-crucible": rep})
    assert any("`cics-crucible` | 2 | 1 | 1 |" in line for line in out)
    assert pr._test_estate_lines({}) == []


def _program(name, level, **mutation):
    return {"program": f"src/{name}.cbl", "level": level, "mutation": mutation}


def test_ready_is_not_l5_and_the_raw_score_and_sample_stay_beside_it():
    reports = {"e": {"programs": [
        _program("A", "L4", score=0.5, l5=True, current=False, killed=5, survived=5),
        _program("B", "L5", score=1.0, l5=True, current=True, killed=10, survived=0),
        _program("C", "L4", score=None),
    ]}}  # fmt: skip
    ledger = {
        "e-a": {"program": "A", "chosen": 10, "mutants": 100},
        "e-b": {"program": "B", "chosen": 10, "mutants": 10},
    }
    claims = {"e-a": [{"verdict": "equivalent"}] * 3 + [{"verdict": "unreachable"}] * 2}
    r = pr.det_mutation_component(reports, ledger, claims)["estates"]["e"]
    assert (r["measured"], r["l5"], r["ready"], r["programs"]) == (2, 1, 1, 3)
    assert (r["raw_pct"], r["sampled"], r["mutants"]) == (75.0, 20, 110)
    assert (r["equivalent"], r["unreachable"]) == (3, 2)


def test_the_hand_port_score_is_not_called_the_translators(report):
    text = " ".join(_texts(ps.render(report)))
    assert "translator mutants caught" not in text
    assert "hand-written ports, not the translator" in text
    assert "not started" not in text.lower()


def test_the_house_style_is_dark_with_no_scheme_switch(report):
    """Owner 2026-11-08: dark always, matching the README films. GitHub renders the SVG through an <img>,
    where prefers-color-scheme follows the viewer's OS, so a scheme switch would show white to light-OS viewers."""
    svg = ps.render(report)
    assert "prefers-color-scheme" not in svg
    assert f".bg {{ fill: {ps.SURFACE}; }}" in svg
    for colour in (*ps.LADDER_DARK, *ps.STATUS_DARK, *ps.SY_DARK):
        assert colour in svg


def test_the_page_is_registered_and_publishable():
    import generated_docs

    rel = "docs/language_status/progress.svg"
    assert rel in generated_docs.PAGES
    assert f"docs/language_status/progress.svg" in (REPO / ".github/workflows/generated-docs.yml").read_text()
    assert 'cron: "17 5 * * *"' in (REPO / ".github/workflows/generated-docs.yml").read_text()


@pytest.mark.parametrize("rel", READMES)
def test_each_readme_shows_the_slide_linking_to_the_full_page(rel):
    text = (REPO / rel).read_text(encoding="utf-8")
    assert f"[![CICS to Java: where we stand]({IMAGE})]({PAGE})" in text


def test_the_slide_inputs_are_added_only_when_the_cache_carries_them():
    old = pr.issues_component({"fetched_at": END, "issues": [_issue(1)]})
    assert not {"milestones", "title_counts", "epics"} & set(old)  # an older cache still loads (#5100)
    new = pr.issues_component(_cache())
    assert new["milestones"][1] == {"number": 28, "title": "Training Montage", "open": 23, "closed": 3, "total": 26}
    assert new["title_counts"]["cics"] == {"closed": 78, "total": 97}
    assert new["epics"]["4890"] == "open"


def test_the_code_page_rows_are_counted_from_the_codecs_the_gauntlet_and_the_crucible(report):
    rows = {r["name"]: r for r in report["components"]["capabilities"]["rows"]
            if r["group"] == "Code pages and national text"}  # fmt: skip
    cp = cl.code_pages()
    assert (rows["EBCDIC code pages"]["done"], rows["EBCDIC code pages"]["of"]) == (cp["java"], cp["pages"])
    assert cp["dbcs"] >= 1 and cp["sbcs"] >= 1
    g = cl.cultural_gauntlet()
    assert f"{g['failing']} failing cells (Cultural Gauntlet)" in rows["Cultural dialects"]["note"]
    ok, n = cl.multicultural_estate()
    assert (rows["Multicultural test estate"]["done"], rows["Multicultural test estate"]["of"]) == (
        ok or None,
        n or None,
    ) or not n


# ---- #8888: an S0-S5 bar beside each training codebase (50/50 split with L0-L5) --------------------------------------
def _s_caption(sy):
    held = [sy["levels"][lv] or 0 for lv in ("S2", "S3", "S4", "S5")]  # exclusive; the caption is cumulative
    a2, a5 = sy.get("assumed_from_s1", 0), sy.get("s5_assumed", 0)
    apart = [a2, a2 - sy.get("s2_assumed", 0), sy.get("s4_assumed", 0) + a5 - sy.get("assumed_from_s4", 0), a5]
    rungs = [(f"S{i + 2}", sum(held[i:]), a) for i, a in enumerate(apart)]
    return " · ".join(f"{lv} {n + a}{'*' * bool(a)}" for lv, n, a in rungs if n or a or lv == "S2")


def test_each_training_codebase_has_an_s_bar_from_the_report(report):
    estates = report["ladder"]["estates"]
    svg = ps.render(report)
    titles, texts = _titles(svg), _texts(svg)
    drawn = 0
    for key, e in estates.items():
        sy, nm = e["system"], ps.ESTATE_NAMES.get(key, key)
        if sy["jobs"] and sy.get("of") == 0:  # #10208: no operating job, said so, never an empty "0 of 0" bar
            assert any(t.startswith("No operating jobs (of ") for t in texts)
        elif sy["jobs"]:
            n0 = sy["levels"]["S0"]
            if n0:  # a segment with no job is not drawn, so an estate with every job past S0 has no S0 title (#11320)
                assert f"{nm}: {n0} job{'s' * (n0 != 1)} at S0 (jobs inventoried)" in titles
            what = "operating" if sy["denominator"] == "operating" else "jobs"
            assert any(f"{_s_caption(sy)} / {sy['of']} {what}" in t for t in texts)
            drawn += 1
    assert drawn  # the committed estate sizes (tests/fixtures/estate_size.json) give the fixture estates their jobs
    assert not any("S5" in t and "not measured" in t for t in texts if t.startswith("(S"))  # its record is committed
    # verify 50/50 equal width for the L0-L6 and S0-S5 legend cards
    root = ET.fromstring(svg)
    leg_cards = [
        float(e.get("width", 0))
        for e in root.iter("{http://www.w3.org/2000/svg}rect")
        if e.get("class") == "card" and float(e.get("height", 0)) == 152.0  # three rows: L0-L6
    ]
    assert len(leg_cards) == 2 and leg_cards[0] == leg_cards[1]


def test_the_l5_tile_counts_only_finished_programs_and_says_how_many_wait(report):
    dt = report["components"]["det_mutation"]["total"]
    closed = dt["closed_caught"] + dt["closed_survived"]
    waiting = dt["caught"] + dt["survived"] - closed
    texts = _texts(ps.render(report))
    assert f"{closed:,}" in texts and "planted bugs accounted for" in texts
    assert f"caught or explained, in {dt['closed']} finished programs" in texts
    assert f"{waiting:,} more waiting evaluation" in texts


def test_wrap_keeps_every_line_inside_its_width():
    text = "dataflow/scenarios.json: 6 of 6 agree (file has 7); fixture/scenarios.json: 8 of 8 agree (file has 14)"
    lines = ps.wrap(text, 300, 6.4)
    assert " ".join(lines) == text and len(lines) > 1
    assert all(len(ln) <= 300 // 6.4 for ln in lines)
    assert ps.wrap("short", 300, 6.4) == ["short"] and ps.wrap("", 300, 6.4) == [""]


def test_the_unmeasured_github_boxes_keep_their_height(offline):
    svg = ps.render(offline)
    root = ET.fromstring(svg)
    cards = [e for e in root.iter("{http://www.w3.org/2000/svg}rect") if e.get("class") == "card"
             and float(e.get("x", 0)) > ps.W / 2 and float(e.get("height", 0)) < 80]  # fmt: skip
    assert cards and all(float(e.get("height")) >= 52 for e in cards)


def test_a_test_estates_l5_work_is_shown_apart_and_never_totalled():
    """#9632: the crucible's L5 programs were counted in its ladder row but its L5 bar said 'no planted-bug run yet'."""
    burned = {"b": {"programs": [_program("A", "L5", score=1.0, l5=True, current=True, killed=4, survived=0)]}}
    tests = {"t": {"programs": [
        _program("X", "L5", score=1.0, l5=True, current=True, killed=6, survived=0),
        _program("Y", "L4", score=0.5, l5=False, current=True, killed=1, survived=1),
    ]}}  # fmt: skip
    dm = {
        **pr.det_mutation_component(burned, {}, {}),
        "test_estates": pr.det_mutation_component(tests, {}, {})["estates"],
    }
    assert dm["total"]["l5"] == 1 and dm["test_estates"]["t"]["l5"] == 1 and dm["test_estates"]["t"]["measured"] == 2
    lines = pr._det_mutation_lines(dm)
    assert lines[-1].startswith("| `t` (test estate, not in the total) | 2 | 2 | 1 |")
    assert lines[-2].startswith("| **Total** | 1 | 1 | 1 |")


def _with_ladder(report):
    """The fixture reports hold no estate-crucible report, so give one level a measured ladder (#11407)."""
    rep = copy.deepcopy(report)
    ec = rep["components"]["crucibles"]["estate_crucible"]
    ec["level_cap"] = {"level": "L4", "why": "L1-L4 only (#11407)"}
    row = ec["levels"][0]
    row["ladder"] = {
        "programs": 9,
        "levels": {"L0": 4, "L1": 2, "L2": 0, "L3": 0, "L4": 3, "L5": 0},
        "translated_whole": 5,
        "l4_plus": 3,
        "l2_plus": 3,
    }
    return rep, row


def test_a_level_app_with_a_ladder_is_drawn_from_it_not_from_the_hand_kept_numbers(report):
    """#11407: BDLD/AIXA/HKEP/MQSA climb to L4. Before this, the row could only ever draw L0 and L1, from
    levels.json's hand-kept latest_translate -- so merged L2-L4 work never reached the slide."""
    rep, row = _with_ladder(report)
    titles = _titles(ps.render(rep))
    name = row["name"]
    assert f"{name}: 3 at L4 Every branch" in titles
    assert f"{name}: 4 at L0 Read" in titles and f"{name}: 2 at L1 Translates whole" in titles
    # the superseded caption, drawn from levels.json, is gone; the measured one replaces it
    texts = _texts(ps.render(rep))
    assert "5 of 9 translate whole, 3 at L4" in texts
    now = row.get("latest_translate")
    if now:
        assert f"translated {now['whole']} of {now['programs']} whole" not in texts


def test_a_level_app_with_measured_jobs_is_drawn_from_the_record_never_as_not_measured(report):
    """#7065: Batch Badlands' jobs were recorded at S0-S3 and the row still said "S1–S5 not measured yet", fixed text."""
    import s1_wired

    levels = report["components"]["crucibles"]["estate_crucible"]["levels"]
    svg = ps.render(report)
    titles, texts = _titles(svg), _texts(svg)
    measured = [lv for lv in levels if lv["system"]]
    assert {lv["app"] for lv in measured} == set(s1_wired.LEVEL_APPS)  # every measured app reaches its row
    for lv in measured:
        sy = lv["system"]
        assert sy == report["ladder"]["open_world_system"][s1_wired.LEVEL_ESTATE]["system"]
        # a job credited on an assumption is recorded at S1 and drawn at the rung it reaches (owner 2026-12-24)
        from_s1, s2_a, s3_a = (sy.get(k) or 0 for k in ("assumed_from_s1", "s2_assumed", "s3_assumed"))
        assert from_s1 == s2_a + s3_a and not sy.get("assumed_from_s4")  # a higher assumed rung needs its own shift
        drawn = dict(sy["levels"])
        drawn["S1"] -= from_s1
        drawn["S2"] += s2_a
        drawn["S3"] += s3_a
        for rung, n in drawn.items():
            if n:
                assert any(t.startswith(f"{lv['name']}: {n} job{'s' * (n != 1)} at {rung} (") for t in titles)
        if from_s1:  # owner 2027-01-01: the footnote gives the level app's proven / assumed split too
            assert f"{lv['name']}, in no total: " in " ".join(texts)
        assert any(f"{_s_caption(sy)} / {sy['of']} operating" in t for t in texts)
    assert texts.count("S1–S5 not measured yet") == sum(1 for lv in levels if lv["jobs"] and not lv["system"])


def test_an_estate_with_no_job_record_is_not_measured_never_no_jobs(report):
    rep = copy.deepcopy(report)
    rep["ladder"]["test_estates"] = {
        "cics-crucible": {k: v for k, v in rep["ladder"]["total"].items() if k != "system"}
    }
    titles = _titles(ps.render(rep))
    assert "CICS test suite: JCL jobs not measured" in titles
    assert not any(t.startswith("CICS test suite: no JCL job") for t in titles)


def test_an_assumed_job_is_counted_at_the_rung_it_reaches_with_a_footnote(report):
    """Owner 2026-12-24: a job at S4 on an assumption is in the S4 count, not back at S1; a `*` leads to the footnote with the split."""
    rep = copy.deepcopy(report)
    key, e = next((k, e) for k, e in rep["ladder"]["estates"].items() if e["system"].get("of"))
    for k in [k for k in e["system"] if "assumed" in k]:
        del e["system"][k]
    e["system"].update(levels={"S0": 0, "S1": 6, "S2": 1, "S3": 2, "S4": 1}, of=10, assumed={"X": {}},
                       s2_assumed=1, s3_assumed=2, s4_assumed=1, assumed_from_s1=4)  # fmt: skip
    svg = ps.render(rep)
    assert any("S1 10 · S2 8* · S3 6* · S4 2* / 10 operating" in t and "assumed" not in t for t in _texts(svg))
    nm = ps.ESTATE_NAMES.get(key, key)
    mine = [t for t in _titles(svg) if t.startswith(f"{nm}: ") and re.search(r" jobs? at S\d", t)]
    assert [t.removeprefix(f"{nm}: ") for t in mine][1:] == [
        "2 jobs at S2 (1 proven + 1 assumed)", "4 jobs at S3 (2 proven + 2 assumed)", "2 jobs at S4 (1 proven + 1 assumed)"]  # fmt: skip
    assert mine[0].startswith(f"{nm}: 2 jobs at S1 (") and "Striped" not in svg and "<pattern" not in svg
    # one proven at S3 that is at S4 on an assumption leaves the S3 part: no job is drawn twice
    e["system"].update(s4_assumed=2)
    titles = _titles(ps.render(rep))
    assert f"{nm}: 3 jobs at S4 (1 proven + 2 assumed)" in titles
    assert f"{nm}: 3 jobs at S3 (1 proven + 2 assumed)" in titles
    sums = [x["system"] for x in rep["ladder"]["estates"].values() if x["system"].get("jobs") is not None]
    proven = sum((x["levels"].get("S4") or 0) + (x["levels"].get("S5") or 0) for x in sums)
    assumed = sum(ps._assumed_from(x)[2] for x in sums)
    notes = " ".join(_texts(ps.render(rep)))
    assert "* Includes jobs that match only on a named assumption" in notes
    assert f"S4: {proven} proven + {assumed} assumed" in notes


def test_an_s5_job_counts_at_s4_too_and_is_drawn_once():
    sy = {"levels": {"S0": 0, "S1": 1, "S2": 0, "S3": 0, "S4": 2, "S5": 3}, "s5_assumed": 2, "assumed_from_s1": 1,
          "assumed_from_s4": 1}  # fmt: skip
    # at S5 on an assumption: one job proven only at S1, and one proven at S4 (already in S4's proven count)
    assert ps._assumed_from(sy) == (1, 1, 1, 2)
    assert "S5: 3 proven + 2 assumed; S4: 5 proven + 1 assumed" in ps.assumed_footnote(sy)


def test_a_chart_with_no_assumed_job_has_no_star_and_no_footnote():
    assert ps.assumed_footnote(None) == ps.assumed_footnote({"levels": {"S2": 3, "S3": 1, "S4": None}}) == ""


def test_an_estate_whose_jobs_all_reach_s5_shows_a_full_s5_bar(report):
    """CBSA and GenApp (the fixture holds no Example Health): every operating job at S5, one of the two on an assumption."""
    svg = ps.render(report)
    for key in ("cics-banking-sample-application-cbsa", "cics-genapp"):
        mine = [t for t in _titles(svg) if re.match(re.escape(ps.ESTATE_NAMES[key]) + r": \d+ jobs? at S", t)]
        assert mine and all(" at S5" in t for t in mine)


def test_a_level_app_never_draws_a_segment_above_its_cap(report):
    """The cap is a ruling (no L5 for these apps), so the bar stops there -- and no program is dropped to do it."""
    rep, row = _with_ladder(report)
    titles = [t for t in _titles(ps.render(rep)) if t.startswith(row["name"] + ":")]
    assert not any("at L5" in t for t in titles)
    assert sum(int(re.search(r": (\d+) at L", t).group(1)) for t in titles if " at L" in t) == 9


def test_a_level_app_above_its_cap_keeps_its_programs_on_the_bar(report):
    """A report above the cap is a bug upstream, but the slide must still show every program, not swallow it."""
    rep, row = _with_ladder(report)
    row["ladder"]["levels"]["L5"] = 1
    row["ladder"]["programs"] = 10
    titles = [t for t in _titles(ps.render(rep)) if t.startswith(row["name"] + ":")]
    assert f"{row['name']}: 1 at L5 Catches planted bugs" in titles
    assert sum(int(re.search(r": (\d+) at L", t).group(1)) for t in titles if " at L" in t) == 10


def test_the_first_run_number_stays_beside_the_ladder(report):
    """Open World rule 5: the first-time run is measured once and never replaced by a later measurement."""
    rep, row = _with_ladder(report)
    texts = _texts(ps.render(rep))
    fr = row["first_run"]
    assert f"first run {fr['date']}: {fr['translate']['whole']} of {fr['translate']['programs']} whole" in texts


def _overflowing(svg, char_em=0.52):
    """Text whose estimated right edge falls outside the canvas. `char_em` is an average advance per character for the
    slide's sans; it only has to be close, because the generator wraps with a slightly wider estimate than this."""
    out = []
    for e in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text"):
        txt = (e.text or "").strip()
        if not txt:
            continue
        w = len(txt) * char_em * float(e.get("font-size") or 13)
        x, anchor = float(e.get("x", 0)), e.get("text-anchor")
        left = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
        if left < 0 or left + w > ps.W:
            out.append((round(left + w - ps.W), len(txt), txt[:60]))
    return out


def test_no_text_runs_off_the_canvas(report):
    """Prose on the slide is wrapped, wherever it is drawn from. Four runs of text used to overflow the 1280px
    canvas -- band 2's subtitle by 838px -- because each was hand-split, or not split at all."""
    assert _overflowing(ps.render(report)) == []


def test_a_long_below_l4_reason_is_wrapped_and_kept_whole(report):
    """A ruling's reason is data: one in the fixtures runs 577 characters. It must wrap onto the card, not run off
    the edge and not be cut short -- the section's whole point is that no program is dropped."""
    rep = copy.deepcopy(report)
    below = rep["ladder"]["below_l4"]
    if not below:
        pytest.skip("the fixture estates have no program below L4")
    words = [f"word{i}" for i in range(90)]
    below[0]["why"] = " ".join(words)
    svg = ps.render(rep)
    assert _overflowing(svg) == []
    joined = " ".join(_texts(svg))
    for w in words:
        assert w in joined, w


def test_the_card_grows_with_a_wrapped_reason(report):
    """The below-L4 card's height is computed from its rows, so a wrapped reason must not spill out of it."""
    if not report["ladder"]["below_l4"]:
        pytest.skip("the fixture estates have no program below L4")
    short = copy.deepcopy(report)
    short["ladder"]["below_l4"][0]["why"] = "short"
    tall = copy.deepcopy(report)
    tall["ladder"]["below_l4"][0]["why"] = " ".join(f"word{i}" for i in range(90))
    height = lambda svg: int(re.search(r'viewBox="0 0 \d+ (\d+)"', svg).group(1))  # noqa: E731
    assert height(ps.render(tall)) > height(ps.render(short))
