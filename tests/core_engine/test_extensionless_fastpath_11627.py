# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

"""#11627: extensionless PDS members and packaging metadata must not pay the full
50+-language regex cascade on every file.

Pins:
  * JCL PDS members resolve via `_JCL_MEMBER_BODY` without entering `_pds_lexical_confirm`
    or `_tier_3_lexical_scan`, while C/JS `//` comments in a JCL library are rejected.
  * `_pds_lexical_confirm` fast-rejects without scanning other languages when the claimed
    language itself scores below `PROSE_BASELINE_SIGNAL`, short-circuits when a competitor
    beats it, and preserves `_tier_3_lexical_scan`'s stable tie-break order.
  * `PKG-INFO` (PyPI sdist / egg-info metadata) resolves at Tier 1 as `plaintext`.
  * Extensionless Tier-3/Tier-4 lexical fallbacks cap the scanned window to
    `_LEXICAL_FALLBACK_SAMPLE_CHARS` and deduplicate shared compiled regex objects.
"""

from __future__ import annotations

import re

import pytest

from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_lens import _LEXICAL_FALLBACK_SAMPLE_CHARS, LanguageDetector
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


@pytest.mark.parametrize(
    "text",
    [
        "//PAYJOB  JOB (ACCT),'PAY',CLASS=A\n//STEP1   EXEC PGM=PAYROLL\n",
        "//ASMLINK PROC\n//ASM     EXEC PGM=ASMA90\n//        PEND\n",
        "//STEP1.SYSIN DD DISP=SHR,DSN=HASH.ASM(THTBATCH)\n",
        "//        EXEC PGM=IEFBR14\n//        DD DSN=SYS1.MACLIB,DISP=SHR\n",
        "//        SET HLQ=PAYR\n",
    ],
)
def test_jcl_pds_member_skips_full_lexical_cascade(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    det = LanguageDetector(LANGUAGE_DEFINITIONS, LEXICAL_FAMILY_HEURISTICS)

    def _boom(*_args, **_kwargs):
        raise AssertionError("JCL PDS member should resolve via _PDS_MEMBER_EVIDENCE without lexical cascade")

    monkeypatch.setattr(det, "_pds_lexical_confirm", _boom)
    monkeypatch.setattr(det, "_tier_3_lexical_scan", _boom)

    res = det.inspect("HASH.PROCLIB/ASMLINK", content_sample=text)
    assert res["lang_id"] == "jcl"
    assert res["lock_tier"] == 1.5


@pytest.mark.parametrize(
    "text",
    [
        "// set the output directory\n// exec the helper later\nint main(void) { return 0; }\n",
        "//TODO fix this job note\n// job description for humans\n",
        "Build notes\nrun it twice.\n",
    ],
)
def test_jcl_member_body_rejects_c_style_comments(text: str) -> None:
    det = LanguageDetector(LANGUAGE_DEFINITIONS, LEXICAL_FAMILY_HEURISTICS)
    res = det.inspect("PAYR.JCL/NOTE", content_sample=text)
    assert res["lang_id"] != "jcl"


class _CountingRegex:
    """Regex proxy that records calls and scanned text lengths."""

    def __init__(self, pattern: str, *, fail_if_called: bool = False) -> None:
        self._rx = re.compile(pattern)
        self.pattern = pattern
        self.fail_if_called = fail_if_called
        self.lengths: list[int] = []

    def findall(self, text: str) -> list[str]:
        if self.fail_if_called:
            raise AssertionError(f"Sentinel regex {self.pattern!r} should not have been called")
        self.lengths.append(len(text))
        return self._rx.findall(text)


def test_pds_lexical_confirm_fast_rejects_when_claimed_lang_has_no_signal() -> None:
    sentinel = _CountingRegex(r"hello", fail_if_called=True)
    langs = {
        "claimed": {
            "extensions": [".clm"],
            "library_directory_suffixes": ["clmlib"],
            "lexical_family": "standard_block",
            "rules": {"kw": re.compile(r"\bCLAIMED_KW\b")},
        },
        "other": {
            "extensions": [".oth"],
            "lexical_family": "standard_block",
            "rules": {"kw": sentinel},
        },
    }
    det = LanguageDetector(langs, {})
    assert det._pds_lexical_confirm("just plain notes\nno keywords here\n", "claimed") is False
    assert sentinel.lengths == []


def test_pds_lexical_confirm_short_circuits_and_preserves_tie_break() -> None:
    sentinel = _CountingRegex(r"never", fail_if_called=True)
    langs = {
        "early_rival": {
            "extensions": [".er"],
            "lexical_family": "standard_block",
            "rules": {"kw": re.compile(r"\bTOKEN\b")},
        },
        "claimed": {
            "extensions": [".clm"],
            "lexical_family": "standard_block",
            "rules": {"kw": re.compile(r"\bCLAIM\b")},
        },
        "sentinel": {
            "extensions": [".sn"],
            "lexical_family": "standard_block",
            "rules": {"kw": sentinel},
        },
    }
    det = LanguageDetector(langs, {})
    # early_rival gets 5 hits (raw=50) vs claimed 2 hits * 1.25 (raw=25): early_rival wins and
    # short-circuits before sentinel is ever touched.
    text = "CLAIM CLAIM TOKEN TOKEN TOKEN TOKEN TOKEN\n"
    assert det._pds_lexical_confirm(text, "claimed") is False
    assert sentinel.lengths == []

    # Tie-break stability: when early_rival and claimed tie, early_rival appears earlier in
    # self.languages so claimed does NOT win; when late_rival appears after claimed and ties,
    # claimed DOES win.
    tie_langs = {
        "early": {"extensions": [".e"], "lexical_family": "standard_block", "rules": {"a": re.compile(r"E")}},
        "claimed": {"extensions": [".c"], "lexical_family": "standard_block", "rules": {"a": re.compile(r"C")}},
        "late": {"extensions": [".l"], "lexical_family": "standard_block", "rules": {"a": re.compile(r"L")}},
    }
    tie_det = LanguageDetector(tie_langs, {})
    # claimed gets 1.25x boost: 4 C's * 1.25 = 50; 5 E's = 50 -> exact tie with earlier key -> False
    assert tie_det._pds_lexical_confirm("CCCC EEEEE\n", "claimed") is False
    # 4 C's * 1.25 = 50; 5 L's = 50 -> exact tie with later key -> True (matches _tier_3_lexical_scan)
    assert tie_det._pds_lexical_confirm("CCCC LLLLL\n", "claimed") is True
    assert tie_det._tier_3_lexical_scan("CCCC LLLLL\n", "", claimed_lang="claimed")[0] == "claimed"


@pytest.mark.parametrize("path", ["PKG-INFO", "pytz.egg-info/PKG-INFO"])
def test_pkg_info_resolves_at_tier_1_as_plaintext(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    det = LanguageDetector(LANGUAGE_DEFINITIONS, LEXICAL_FAMILY_HEURISTICS)

    def _boom(*_args, **_kwargs):
        raise AssertionError("PKG-INFO should resolve at Tier 1 without Tier 4 discovery")

    monkeypatch.setattr(det, "_tier_4_heuristic_discovery", _boom)

    pkg_info = (
        "Metadata-Version: 2.1\nName: pytz\nVersion: 2024.1\n"
        "Home-page: http://pythonhosted.org/pytz\n" + "See http://pythonhosted.org/pytz for details.\n" * 150
    )
    res = det.inspect(path, content_sample=pkg_info)
    assert res["lang_id"] == "plaintext"
    assert res["lock_tier"] == 1


def test_lexical_fallbacks_cap_sample_and_dedup_shared_regex() -> None:
    shared_rx = _CountingRegex(r"\bTODO\b")
    unique_a = _CountingRegex(r"\bALPHA\b")
    unique_b = _CountingRegex(r"\bBETA\b")
    langs = {
        "lang_a": {
            "extensions": [".la"],
            "lexical_family": "standard_block",
            "rules": {"shared": shared_rx, "own": unique_a},
        },
        "lang_b": {
            "extensions": [".lb"],
            "lexical_family": "standard_block",
            "rules": {"shared": shared_rx, "own": unique_b},
        },
    }
    heuristics = {"lexical_families": {"standard_block": {"delimiters": ["//"]}}}
    det = LanguageDetector(langs, heuristics)
    det.thresholds["TIER_4_MIN_LINES"] = 20

    big_text = "// ALPHA TODO\n" * 10000  # ~140 KiB, well above 50 KiB cap
    assert len(big_text) > _LEXICAL_FALLBACK_SAMPLE_CHARS

    # Tier 3 extensionless scan: capped at _LEXICAL_FALLBACK_SAMPLE_CHARS, shared_rx called ONCE
    det._tier_3_lexical_scan(big_text, "")
    assert len(shared_rx.lengths) == 1
    assert shared_rx.lengths[0] == _LEXICAL_FALLBACK_SAMPLE_CHARS
    assert unique_a.lengths == [_LEXICAL_FALLBACK_SAMPLE_CHARS]
    assert unique_b.lengths == [_LEXICAL_FALLBACK_SAMPLE_CHARS]

    # Tier 4 heuristic discovery: capped at _LEXICAL_FALLBACK_SAMPLE_CHARS, shared_rx called ONCE more
    shared_rx.lengths.clear()
    unique_a.lengths.clear()
    unique_b.lengths.clear()
    det._tier_4_heuristic_discovery(big_text, big_text.count("\n"))
    assert len(shared_rx.lengths) == 1
    assert shared_rx.lengths[0] == _LEXICAL_FALLBACK_SAMPLE_CHARS
    assert unique_a.lengths == [_LEXICAL_FALLBACK_SAMPLE_CHARS]
    assert unique_b.lengths == [_LEXICAL_FALLBACK_SAMPLE_CHARS]
