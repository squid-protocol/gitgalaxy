"""Claude Code reads one key from a `.claude/rules/*.md` frontmatter: `paths`. Every other key is ignored.

Until 2026-11-29 the rules used Cursor/Antigravity keys (`globs:`, `name:`): Claude Code ignored them and loaded all 13
rules into every session, including three written for Antigravity only. A rule is either always loaded (no `paths`) or
scoped by `paths`; a key that looks like scoping but is not must never come back.
(https://code.claude.com/docs/en/memory, "Path-specific rules".)
"""

import re
from pathlib import Path

import yaml

RULES = Path(__file__).resolve().parents[2] / ".claude" / "rules"
ALLOWED = {"description", "paths"}


def _frontmatter(path: Path) -> dict:
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    if not m:
        return {}
    doc = yaml.safe_load(m.group(1))
    assert isinstance(doc, dict), f"{path.name}: frontmatter does not parse as a mapping (Claude Code would ignore it)"
    return doc


def test_rules_use_only_keys_claude_code_reads():
    for path in sorted(RULES.glob("*.md")):
        extra = set(_frontmatter(path)) - ALLOWED
        assert not extra, f"{path.name}: {sorted(extra)} is ignored by Claude Code; scope with `paths:` or drop it"


def test_paths_are_a_list_of_globs():
    for path in sorted(RULES.glob("*.md")):
        paths = _frontmatter(path).get("paths")
        if paths is not None:
            assert isinstance(paths, list) and paths and all(isinstance(p, str) and p for p in paths), path.name


def test_antigravity_only_rules_live_in_antigravity_md():
    text = (RULES.parents[1] / "ANTIGRAVITY.md").read_text(encoding="utf-8")
    assert "## 12. Session rules for Antigravity" in text
    for gone in ("planning-approval.md", "sandbox-permissions.md", "ci-healing.md"):
        assert not (RULES / gone).exists(), f"{gone} is an Antigravity rule; it belongs in ANTIGRAVITY.md section 12"
