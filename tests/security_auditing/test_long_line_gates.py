# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""The long-line pass (#8429) skips lines that provably cannot match, and finds the same hits as before.

A line of 250+ chars is re-read in 200-char pieces for every signature. Lines a signature's required-literal gate
rejects, and ASCII-only lines for a signature whose match must consume a non-ASCII character, are now skipped. A
skip is only allowed when it is a proof, so every hit below must still be found.
"""

import re

from gitgalaxy.security.security_lens import SecurityLens, _must_consume_non_ascii

PAD = "x" * 400


def test_non_ascii_proof_is_narrow():
    lens = SecurityLens()
    assert "unicode_steganography" in lens._non_ascii_only
    assert _must_consume_non_ascii(re.compile("[︀-️]{3,}"))
    assert _must_consume_non_ascii(re.compile("aéb"))
    # no proof: optional, alternated, negated, or case-folded (U+212A KELVIN SIGN folds onto ASCII k)
    assert not _must_consume_non_ascii(re.compile("[︀-️]*"))
    assert not _must_consume_non_ascii(re.compile("é|e"))
    assert not _must_consume_non_ascii(re.compile("[^a]"))
    assert not _must_consume_non_ascii(re.compile("\\u212a", re.I))


def test_long_line_hits_survive_the_gates():
    lens = SecurityLens()
    stego = PAD + "︀︁︂︃" + PAD
    secret = PAD + ' aws_access_key_id = "AKIAQ3EXAMPLEKEY7ZZZ"; ' + PAD
    plain = PAD + PAD
    result = lens.scan_content("\n".join([plain, stego, secret, plain]), language="javascript")
    assert result["counts"].get("unicode_steganography", 0) >= 1
    assert result["counts"].get("hardcoded_secrets", 0) >= 1


def test_ascii_only_long_lines_find_no_stego():
    lens = SecurityLens()
    assert lens.scan_content(PAD + "\n" + PAD, language="javascript")["counts"].get("unicode_steganography", 0) == 0
