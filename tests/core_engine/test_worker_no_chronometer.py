# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""A parse worker must not build a Chronometer.

Chronometer's constructor walks the repository's git history. History metrics are read only from the
parent process's Chronometer, so a per-worker copy was pure cost -- and since the activity pass (#8585)
removed that walk's time budget, every scan repeated a full-history walk once per worker (~2.5x slower
corpus scans). This pins the worker boot to zero Chronometer constructions.
"""

import logging
from unittest.mock import patch

import gitgalaxy.galaxyscope as gs


@patch("gitgalaxy.galaxyscope.ApertureFilter")
@patch("gitgalaxy.galaxyscope.Prism")
@patch("gitgalaxy.galaxyscope.LanguageDetector")
@patch("gitgalaxy.galaxyscope.SecurityLens")
@patch("gitgalaxy.galaxyscope.Chronometer")
def test_init_worker_builds_no_chronometer(MockChronometer, *_mocks):
    config = {
        "LANGUAGE_DEFINITIONS": {"python": {"extensions": [".py"], "rules": {}}},
        "LEXICAL_HEURISTICS": {},
        "APERTURE_CONFIG": {},
        "PRIORITY_WHITELIST": [],
    }
    gs._init_worker(
        root_str=".",
        config=config,
        ext_tally={".py": 1},
        log_level=logging.INFO,
        git_tracked={"src/main.py"},
        census={"main"},
    )
    MockChronometer.assert_not_called()
    assert "chronometer" not in gs._worker_state
