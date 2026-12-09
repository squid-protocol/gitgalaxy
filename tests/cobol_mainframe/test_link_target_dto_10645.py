"""#10645 -- a port ticket names the contract DTO of EVERY program the port LINKs to, and the rule that
`CicsTask.link` takes it (the facade refuses a String / byte[] where the target has a DTO)."""

from __future__ import annotations

from pathlib import Path

from gitgalaxy.tools.cobol_to_java.cobol_to_java_port_tickets import (
    DTO_SUBPACKAGE,
    link_rules,
    link_target_facts,
    ticket_markdown,
)

PKG = "com.acme"


def _dto(java_dir: Path, name: str, callee: str) -> None:
    d = java_dir / "src" / "main" / "java" / "com" / "acme" / DTO_SUBPACKAGE.replace(".", "/")
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.java").write_text(
        f"/**\n * COBOL record DFHCOMMAREA ({callee}), 10 bytes.\n */\npublic class {name} {{}}\n", encoding="utf-8"
    )


def _skeleton(rows: list[tuple[str, str, str]]) -> dict:
    nav = [{"from": "HCIPDB01.cbl", "line": n, "verb": v, "to": to, "via": "static"} for n, v, to in rows]
    return {"program": {"file": "HCIPDB01.cbl"}, "sections": {"navigation": {"facts": nav}}}


def test_every_link_target_gets_its_dto_and_only_link_targets(tmp_path):
    _dto(tmp_path, "HcazerrsDfhcommarea", "HCAZERRS.cbl")
    _dto(tmp_path, "HcbbDfhcommarea", "HCBB.cbl")
    _dto(tmp_path, "HcxDfhcommarea", "HCX.cbl")  # an XCTL target: not a LINK
    sk = _skeleton([
        (10, "LINK", "HCAZERRS.cbl"), (20, "LINK", "HCAZERRS.cbl"), (30, "LINK", "HCBB.cbl"),
        (40, "LINK", "OPAQUE.cbl"), (50, "XCTL", "HCX.cbl"), (60, "LOAD", "HCX.cbl"),
    ])  # fmt: skip
    got = {lk["program"]: lk["class"] for lk in link_target_facts(sk, tmp_path, PKG)}
    assert got == {"HCAZERRS.cbl": "HcazerrsDfhcommarea", "HCBB.cbl": "HcbbDfhcommarea", "OPAQUE.cbl": None}
    (rule,) = link_rules(link_target_facts(sk, tmp_path, PKG))
    for name in ("HcazerrsDfhcommarea", "HcbbDfhcommarea", f"{PKG}.{DTO_SUBPACKAGE}.HcazerrsDfhcommarea"):
        assert name in rule
    assert "HcxDfhcommarea" not in rule and "OPAQUE.cbl: pass its area as a String" in rule
    assert "never a String or byte[]" in rule


def test_a_program_with_no_link_gets_no_rule_and_no_section(tmp_path):
    sk = _skeleton([(5, "XCTL", "HCX.cbl")])
    assert link_target_facts(sk, tmp_path, PKG) == []
    assert link_rules([]) == []


def test_commarea_contract_rows_count_and_the_markdown_lists_the_dto(tmp_path):
    _dto(tmp_path, "HcazerrsDfhcommarea", "HCAZERRS.cbl")
    sk = {"program": {"file": "A.cbl"}, "sections": {"commarea_contracts": {"facts": [
        {"caller": "A.cbl", "line": 7, "verb": "LINK", "callee": "HCAZERRS.cbl"},
        {"caller": "B.cbl", "line": 8, "verb": "LINK", "callee": "OTHER.cbl"},
    ]}}}  # fmt: skip
    links = link_target_facts(sk, tmp_path, PKG)
    assert [lk["program"] for lk in links] == ["HCAZERRS.cbl"]
    t = {
        "ticket": "PORT-A", "priority": None, "rounding": [], "worklist": [], "paragraphs": [],
        "program": {"key": "A", "language": "cobol", "file": "A.cbl", "lines": 1},
        "target": {"file": "f", "service": "S", "overlay": "o", "methods_to_port": [], "config": {}},
        "rules": link_rules(links), "facts": {}, "generated": {"imports": [], "link_targets": links},
        "deliverable": {"return": "r", "proof": "p"},
        "source": {"program": {"file": "A.cbl", "listing": None}, "copybooks": []},
    }  # fmt: skip
    md = ticket_markdown(t)
    assert "## LINK targets (EXEC CICS LINK)" in md and "`HcazerrsDfhcommarea`" in md
