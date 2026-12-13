"""gitgalaxy#8009: rule headers in acs, clist, db2_sql and ada name args, api, state_mutation, panics_and_aborts,
thread_sleeps, immutability_locks and encapsulation by their display names (they carried the rule key alone)."""

from __future__ import annotations

import pathlib
import re

from gitgalaxy.standards.analysis_lens import SIGNAL_DISPLAY_NAMES

LANGS = pathlib.Path(__file__).resolve().parents[2] / "gitgalaxy" / "standards" / "language_standards" / "languages"
EXPECTED = {
    "acs": ("args", "api", "state_mutation"),
    "clist": ("args", "state_mutation"),
    "db2_sql": (
        "args",
        "api",
        "state_mutation",
        "panics_and_aborts",
        "thread_sleeps",
        "immutability_locks",
        "encapsulation",
    ),
    "ada": (
        "args",
        "api",
        "state_mutation",
        "panics_and_aborts",
        "thread_sleeps",
        "immutability_locks",
        "encapsulation",
    ),
}


def test_relabelled_comments_use_the_display_name():
    for stem, keys in EXPECTED.items():
        text = (LANGS / f"{stem}.py").read_text(encoding="utf-8")
        for key in keys:
            name = SIGNAL_DISPLAY_NAMES[key][1].split(" (")[0]
            pattern = rf"# (?:\d+\. )?{key} \({re.escape(name)}[;)]"
            assert re.search(pattern, text), (stem, key)
