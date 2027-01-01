# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

import re
from typing import Any, TypedDict

# #2549: the tail of a markup OPEN TAG, from the end of a handshake trigger
# (`<script` / `<style`) through its closing `>`. A handshake entry that
# declares it says "this opening delimiter is HOST syntax": the tag stays in
# the host document's segment and only the payload after `>` is handed to the
# embedded language. Without it html's own `func_start` rule -- whose only
# anchor IS the `<script`/`<style` tag -- could never fire end to end, because
# the splitter handed the tag itself to JavaScript/CSS before html's rules ran
# (every corpus html file recorded `func_start = 0` against 9 raw matches).
#
# The three alternatives are disjoint on their first character, so the star can
# never re-partition a prefix: linear time, no backtracking ambiguity, and an
# attribute value holding a `>` (`<script data-tpl="a>b">`) does not cut the tag
# short. An unterminated tag simply fails to match, and the caller falls back to
# the pre-#2549 split point.
MARKUP_OPEN_TAG_TAIL = r"""(?:"[^"]*"|'[^']*'|[^>"'])*>"""


class LensConfig(TypedDict):
    # LENS_CONFIG's mixed set/dict/list values were widening to
    # Collection[object] under mypy, so every .get()/.items() call on it
    # throughout language_lens.py errored (#431). HANDSHAKE_REGISTRY's
    # inner dicts stay Dict[str, Any] rather than their own TypedDict --
    # "pair" is None for two of the three current entries and a tuple for
    # the third, and nothing here needs to type-check their contents,
    # only LENS_CONFIG's own top-level shape.
    COLLISION_FREQUENCIES: set[str]
    PROSE_ANCHORS: set[str]
    DISQUALIFIERS: dict[str, str]
    HANDSHAKE_REGISTRY: list[dict[str, Any]]
    THRESHOLDS: dict[str, float]


LENS_CONFIG: LensConfig = {
    # #2505: ".map" is bms's (BMS screen maps) but is heavily contested in the
    # wild (JS source maps, linker maps), so it may never lock on extension
    # alone -- bms's internal_discriminator / the lexical scan must confirm it.
    # #2511: ".sql"/".ddl"/".dml" are claimed by BOTH sqlite and db2_sql, so they
    # may never lock at Tier 1 either -- without these entries the registration-
    # order overwrite in _calibrate_lookup_maps would silently hand all three to
    # whichever profile registered last. Routing resolves through db2_sql's
    # internal_discriminator (Tier 2), mainframe-sibling ecosystem gravity
    # (Tier 1.5) or the lexical scan (Tier 3).
    # #2503: ".asm" is claimed by BOTH assembly (x86/ARM) and hlasm (z/OS), so
    # it may never lock at Tier 1 either -- routing resolves through hlasm's
    # internal_discriminator (Tier 2: CSECT/DSECT/USING/... in operation-field
    # position), mainframe-sibling ecosystem gravity (Tier 1.5) or the lexical
    # scan (Tier 3). ".mac" and ".hlasm" are uncontested and stay Tier 1.
    # #2504: ".cmd" is claimed by BOTH batch (Windows/OS2) and rexx (z/OS,
    # OS/2), same mechanism -- rexx's internal_discriminator (a .cmd opening
    # with `/*` is REXX, the platform loaders' own dispatch rule) resolves it;
    # ".rexx" and ".exec" are uncontested and stay Tier 1.
    "COLLISION_FREQUENCIES": {
        ".inc",
        ".h",
        ".py",
        ".cshtml",
        ".c",
        ".y",
        ".m",
        ".map",
        ".fs",
        ".sql",
        ".ddl",
        ".dml",
        ".asm",
        ".cmd",
        ".mac",
        # #5624: Argonaut / Devpac assembly, proven by assembly's internal_discriminator.
        ".a",
        ".i",
        # #5624: a `.rev` is LiveCode only on content (build counters share it).
        ".rev",
        # #11125: generic suffixes Drupal also uses; PHP needs `<?php` to claim them.
        ".install",
        ".profile",
        ".module",
        ".engine",
        ".theme",
    },
    "PROSE_ANCHORS": {
        "README",
        "LICENSE",
        "LICENCE",
        "CONTRIBUTING",
        "CHANGELOG",
        "AUTHORS",
        "INSTALL",
        "NOTICE",
        "COPYING",
        "TODO",
        "FAQ",
        "NOTES",
        "CREDITS",
        "HISTORY",
        "MANIFEST",
        "FILES",
        "FILES2",
        "ACKNOWLEDGEMENTS",
        "AGREEMENT",
        "CONTRIBUTORS",
        "HACKING",
        "HACKERS",
        "AUTHOR",
        "CHANGES",
        "NEWS",
        "RELEASE_NOTES",
        "RELEASENOTES",
        "UPGRADE",
        "UPGRADING",
        "VERSION",
        "BUGS",
        "FEATURES",
        "ARCHITECTURE",
        "DESIGN",
        "GUIDE",
        "USAGE",
        "TUTORIAL",
        "DOCS",
        "CODE_OF_CONDUCT",
        "SECURITY",
        "SUPPORT",
        "COPYRIGHT",
        "PATENTS",
        "LEGAL",
        "THANKS",
        "OWNERS",
        "CODEOWNERS",
        "MAINTAINERS",
        "POSTAMBLE",
        "README_BUFRLIB",
        "PKG-INFO",
    },
    "DISQUALIFIERS": {
        "single_line_only": r"(?:^\s*using\s+namespace\b|^\s*public\s+(?:class|interface)\b|<\?php)",
        "column_sensitive": r"(?:^\s*(?:import|export)\s+\{|<html\b|<\?php|^\s*namespace\s+\w+)",
        "c_style_comment": r"(?:<\?php|^\s*IDENTIFICATION\s*DIVISION\.)",
        "recursive_c_style": r"(?:<\?php|<html\b|^\s*IDENTIFICATION\s*DIVISION\.)",
        "multi_style_dash": r"(?:^\s*public\s+class\b|<\?php|<html\b)",
        "embedded_syntax": r"^\s*IDENTIFICATION\s*DIVISION\.",
    },
    "HANDSHAKE_REGISTRY": [
        {
            "trigger": r"^[ \t]*<script\b",
            "end": r"</script>",
            "target": "javascript",
            "pair": None,
            # #2549: `<script ...>` is html, only its body is JavaScript.
            "open_delimiter": MARKUP_OPEN_TAG_TAIL,
        },
        {
            "trigger": r"^[ \t]*<style\b",
            "end": r"</style>",
            "target": "css",
            "pair": None,
            # #2549: `<style ...>` is html, only its body is CSS.
            "open_delimiter": MARKUP_OPEN_TAG_TAIL,
        },
        {
            # #1198: same drift #1183 fixed for <script>/<style> -- this
            # was still unanchored, so a bare "asm!(" substring anywhere in
            # a file (e.g. a Python string literal like 'asm!("nop")' in a
            # Rust structural-signature test fixture) falsely triggered the
            # embedded-language handshake and misrouted the rest of the
            # file to assembly's rules. Line-anchoring it like the other
            # two entries means real inline-asm usage (always its own
            # statement, optionally indented) still matches while fixture
            # data describing it as a string does not.
            "trigger": r"^[ \t]*(?:asm!\s*\(|__asm__)",
            "end": r"\)",
            "target": "assembly",
            "pair": ("(", ")"),
        },
    ],
    "THRESHOLDS": {
        "INTENSITY_FLOOR": 0.78,
        "FLOOR_TIER_4": 0.92,
        "PROSE_CONFIDENCE": 0.95,
        "MIN_OUTLIER_MARGIN": 1.15,
        "PROSE_BASELINE_SIGNAL": 3.0,
        "HANDSHAKE_LOOKAHEAD_LIMIT": 50000,
        "ECOSYSTEM_DOMINANCE_MIN": 0.70,
        "TIER_4_MIN_LINES": 100,
        "TIER_4_OUTLIER_MARGIN": 1.3,
    },
}


# ==============================================================================
# THE COMPILED HANDSHAKE REGISTRY -- one source, every partitioner (#2848)
# ==============================================================================
# Three consumers used to compile HANDSHAKE_REGISTRY themselves --
# `detector.StructuralExtractor` (`re.I | re.M`), `prism.Prism` (`re.I`) and
# `language_lens._detect_hybrids` (`re.I`) -- and the flags drifted twice on
# the same three patterns. #1183 fixed the anchor half in the detector; #2848
# found the flag half: every trigger is `^`-anchored, so WITHOUT `re.M` a
# partitioner only fires on a file whose very first byte opens the block. In
# every real file the embedded segment was never formed, and the host
# language's comment rules ran over the JavaScript/CSS/asm body -- html's
# `<!-- -->` rules over a `//` comment, so commented-out code counted as
# executable risk and `doc_loc` (derived as active lines minus coding_loc) lost
# the line to code.
#
# The registry is compiled ONCE here, beside the patterns it compiles, and
# imported. Compiled patterns are immutable and thread-safe, so every consumer
# shares these objects rather than paying for its own copies. A consumer that
# needs different flags must state why in its own code; the default is that a
# handshake means the same thing to every partitioner that reads it.
#
# `open_delimiter` is `None` for a paired-bracket handshake (#2549) and keeps
# `re.I` alone deliberately: it is `.match()`ed at an exact offset, never
# searched, so a line anchor would be meaningless to it.
COMPILED_HANDSHAKE_REGISTRY: list[dict[str, Any]] = [
    {
        "trigger": re.compile(h["trigger"], re.I | re.M),
        "end": re.compile(h["end"], re.I | re.M),
        "target": h["target"],
        "pair": h["pair"],
        "open_delimiter": (re.compile(h["open_delimiter"], re.I) if h.get("open_delimiter") else None),
    }
    for h in LENS_CONFIG["HANDSHAKE_REGISTRY"]
]
