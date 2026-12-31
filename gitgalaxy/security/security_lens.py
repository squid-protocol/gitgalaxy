# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
import bisect
import logging
import math
import re
import unicodedata
from collections import Counter, defaultdict
from typing import Any

from gitgalaxy.core.rule_prefilter import derive_literal_gate, fold_haystack
from gitgalaxy.security.credential_lexicon import COBOL_CREDENTIAL_ALTERNATION, CODE_CREDENTIAL_ALTERNATION
from gitgalaxy.security.long_lines import CHUNK, OVERLAP
from gitgalaxy.security.mainframe_secrets import MAINFRAME_SECRET_LANGUAGES, mainframe_secret_sites
from gitgalaxy.standards.language_standards.identifiers import VIRAMA

logger = logging.getLogger("security_lens")

# ------------------------------------------------------------------------------
# #4126: DISGUISED-EXECUTABLE CHECK (the in-scan producer of sec_extension_mismatch)
# ------------------------------------------------------------------------------
# A file whose extension claims an inert format (image, media, document, font,
# archive, key store) but whose first bytes are a native executable or bytecode
# container. Deliberately narrow -- the broad scan_binary() heuristics flagged
# 10.5% of the corpus pool's denied-extension files, almost all false positives
# (entropy on compressed formats, a 2-byte "MZ" anywhere in gif/png data, header
# mismatches that were git-LFS pointers, empty files or a png named .jpg):
#   * magic is tested at OFFSET 0 only, never searched for inside the data;
#   * there is no entropy test (compressed formats are high-entropy by design);
#   * only executable magic triggers, so an image under another image's extension,
#     a git-LFS pointer and an empty file can never fire -- none starts with one.
# Extensions that legitimately hold executables (.exe/.dll/.so/.dylib/.o/.a/.lib/
# .out/.class/.jar/.war/.ear/.pyc/.pyd) and the ambiguous ones (.obj is also a
# COFF object file, .iso's system area may carry boot code, .fon is an NE
# executable) are not in this set, so their executable magic is never a mismatch.
INERT_EXTENSIONS: frozenset[str] = frozenset(
    {
        # images / design files
        ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".heic", ".ico", ".tif", ".tiff",
        ".svg", ".psd", ".ai", ".eps", ".sketch", ".fig", ".xd",
        # audio / video
        ".mp3", ".mp4", ".wav", ".ogg", ".flac", ".avi", ".mkv", ".mov", ".webm", ".m4a",
        # documents
        ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf",
        # fonts
        ".ttf", ".otf", ".woff", ".woff2", ".eot",
        # 3D assets
        ".dae", ".fbx", ".gltf", ".stl",
        # archives / compressed data
        ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".cab",
        # certificates / key stores
        ".der", ".p12", ".p7b", ".pfx", ".jks", ".kdbx",
    }
)  # fmt: skip

_MACHO_MAGICS = (
    b"\xfe\xed\xfa\xce",  # 32-bit, big-endian
    b"\xce\xfa\xed\xfe",  # 32-bit, little-endian
    b"\xfe\xed\xfa\xcf",  # 64-bit, big-endian
    b"\xcf\xfa\xed\xfe",  # 64-bit, little-endian
)


def executable_magic(head: bytes) -> str:
    """Name the executable container ``head`` starts with, or "" for none.

    Only offset 0 is examined. PE is confirmed through the DOS header's e_lfanew
    pointer (a bare ``MZ`` is two bytes any binary may start with). 0xCAFEBABE is
    shared by a Mach-O fat (universal) binary and a Java class file; both are
    executable, so either way it counts -- the label follows the same split
    file(1) uses: a fat header's next word is a small architecture count, a class
    file's is its version (major >= 45).
    """
    if head.startswith(b"\x7fELF"):
        return "ELF executable"
    if head.startswith(b"MZ") and len(head) >= 0x40:
        e_lfanew = int.from_bytes(head[0x3C:0x40], "little")
        if e_lfanew >= 0x40 and e_lfanew + 4 <= len(head):
            sig = head[e_lfanew : e_lfanew + 4]
            if sig == b"PE\x00\x00":
                return "PE (Windows) executable"
            if sig[:2] in (b"NE", b"LE", b"LX"):
                return "NE/LE (DOS-era Windows/OS2) executable"
        # A plain DOS executable has no new header; accept it only when the fixed
        # header is self-consistent: the relocation table (e_lfarlc) starts after
        # the 28-byte fixed header and inside the header e_cparhdr declares, and
        # the last-page byte count (e_cblp) is a valid page offset.
        e_cblp = int.from_bytes(head[2:4], "little")
        e_cp = int.from_bytes(head[4:6], "little")
        e_cparhdr = int.from_bytes(head[8:10], "little")
        e_lfarlc = int.from_bytes(head[0x18:0x1A], "little")
        if e_cblp < 512 and e_cp > 0 and 0x1C <= e_lfarlc <= 0x200 and e_lfarlc <= e_cparhdr * 16:
            return "DOS (MZ) executable"
        return ""
    if head[:4] in _MACHO_MAGICS:
        return "Mach-O executable"
    if head.startswith(b"\xca\xfe\xba\xbe") and len(head) >= 8:
        word = int.from_bytes(head[4:8], "big")
        if 0 < word < 45:
            return "Mach-O universal (fat) binary"
        return "Java class file"
    if head.startswith(b"\x00asm"):
        return "WebAssembly module"
    return ""


def _is_tar_header(head: bytes) -> bool:
    """A tar has no magic at offset 0: `ustar` sits at 257, and a v7 archive has none, so its first 512-byte block is
    accepted when the octal checksum at 148 matches the block summed with that field read as spaces. An empty archive
    is all zeros. Needs the first 512 bytes."""
    block = head[:512]
    if len(block) < 512:
        return False
    if block[257:262] == b"ustar" or not any(block):
        return True
    try:
        stored = int(block[148:156].split(b"\0")[0].strip() or b"x", 8)
    except ValueError:
        return False
    return stored == sum(block[:148]) + 8 * 32 + sum(block[156:])


def detect_disguised_executable(head: bytes, ext: str) -> dict[str, Any]:
    """#4126: {"sec_extension_mismatch": 1, "threat_snippet": ...} when a file whose
    extension claims an inert format starts with executable magic, else {}."""
    ext = ext.lower()
    if ext not in INERT_EXTENSIONS:
        return {}
    kind = executable_magic(head)
    if not kind:
        return {}
    return {
        "sec_extension_mismatch": 1,
        "threat_snippet": f"{kind} disguised under a '{ext}' extension",
    }


# #3885: a homoglyph is a name that LOOKS Latin but is not (`requests` spelled with a Cyrillic small
# ie for its `e`), never a name that is simply written in another script (a Russian or Greek word).
# Unicode's rule (UTS #39) is the "skeleton": replace each confusable character by the Latin letter it
# imitates; a token that is not ASCII but whose skeleton is ASCII is a mixed- or whole-script
# confusable. The table below is the Cyrillic and Greek LETTERS whose UTS #39 confusables.txt
# prototype is one ASCII letter -- escaped, so the source shows what each is. Digit look-alikes
# (Cyrillic capital ze for `3`) are left out: a spoofed import name is a spoofed word. NFKC runs
# first, so mathematical alphanumerics and full-width forms reduce to ASCII on their own.
_LATIN_LOOKALIKES = str.maketrans(
    {
        # Cyrillic
        "\u0430": "a",  # small letter a
        "\u0435": "e",  # small letter ie
        "\u043e": "o",  # small letter o
        "\u0440": "p",  # small letter er
        "\u0441": "c",  # small letter es
        "\u0443": "y",  # small letter u
        "\u0445": "x",  # small letter ha
        "\u0455": "s",  # small letter dze
        "\u0456": "i",  # small letter byelorussian-ukrainian i
        "\u0458": "j",  # small letter je
        "\u0501": "d",  # small letter komi de
        "\u04bb": "h",  # small letter shha
        "\u04cf": "l",  # small letter palochka
        "\u051b": "q",  # small letter qa
        "\u051d": "w",  # small letter we
        "\u04af": "y",  # small letter straight u
        "\u0410": "A",  # capital letter a
        "\u0412": "B",  # capital letter ve
        "\u0415": "E",  # capital letter ie
        "\u041a": "K",  # capital letter ka
        "\u041c": "M",  # capital letter em
        "\u041d": "H",  # capital letter en
        "\u041e": "O",  # capital letter o
        "\u0420": "P",  # capital letter er
        "\u0421": "C",  # capital letter es
        "\u0422": "T",  # capital letter te
        "\u0425": "X",  # capital letter ha
        "\u0423": "Y",  # capital letter u
        "\u0405": "S",  # capital letter dze
        "\u0406": "I",  # capital letter byelorussian-ukrainian i
        "\u0408": "J",  # capital letter je
        "\u04ae": "Y",  # capital letter straight u
        "\u04ba": "H",  # capital letter shha
        "\u051a": "Q",  # capital letter qa
        "\u051c": "W",  # capital letter we
        "\u04c0": "I",  # letter palochka
        # Greek
        "\u03b1": "a",  # small letter alpha
        "\u03b3": "y",  # small letter gamma
        "\u03b9": "i",  # small letter iota
        "\u03bd": "v",  # small letter nu
        "\u03bf": "o",  # small letter omicron
        "\u03c1": "p",  # small letter rho
        "\u03c5": "u",  # small letter upsilon
        "\u0391": "A",  # capital letter alpha
        "\u0392": "B",  # capital letter beta
        "\u0395": "E",  # capital letter epsilon
        "\u0396": "Z",  # capital letter zeta
        "\u0397": "H",  # capital letter eta
        "\u0399": "I",  # capital letter iota
        "\u039a": "K",  # capital letter kappa
        "\u039c": "M",  # capital letter mu
        "\u039d": "N",  # capital letter nu
        "\u039f": "O",  # capital letter omicron
        "\u03a1": "P",  # capital letter rho
        "\u03a4": "T",  # capital letter tau
        "\u03a5": "Y",  # capital letter upsilon
        "\u03a7": "X",  # capital letter chi
    }
)
# Invisible Hangul fillers: a name that renders as blank space is a spoof whatever its skeleton.
_INVISIBLE_FILLERS = frozenset("\u3164\u115f\u1160\uffa0")
_WORD = re.compile(r"\w+")


def is_confusable_token(token: str) -> bool:
    """True for a token that passes for ASCII without being it (#3885): not ASCII, yet its UTS #39
    skeleton is -- `requests` with a Cyrillic `e`, `apple` spelled all in Cyrillic, a name in
    mathematical bold -- but never a Russian or Greek word, nor `calc_` followed by Greek letters."""
    if token.isascii():
        return False
    skeleton = unicodedata.normalize("NFKC", token).translate(_LATIN_LOOKALIKES)
    return skeleton.isascii()


def carries_homoglyph(line: str) -> bool:
    """A candidate line from the `homoglyphs` signature is a threat only when it really spoofs: an
    invisible filler, or a confusable token (#3885). Any other Cyrillic / Greek text on it -- a name,
    a comment -- is a culture, not an attack."""
    if not _INVISIBLE_FILLERS.isdisjoint(line):
        return True
    return any(is_confusable_token(t) for t in _WORD.findall(line) if not t.isascii())


# #4987: commented-out COMMAND shapes for the dead_code signature. Each alternative needs the syntax
# that makes the word a command or call (a flag/URL/quote after curl, a pipe into a shell, `eval(`),
# never the bare English word. A URL counts as a call argument only right after `(`, `=`, `,` or `[`;
# a quoted URL after prose (`// Ken's web site: "http://...`) is a citation (#4548, a `basicinlines.h` header).
# `eval` counts only with an argument: a code span (`` `eval` ``) or an empty `eval()` names the word in prose
# (#4548 DOOM residue: nugget-doom nano_bsp.c, chocolate-doom man/simplecpp).
_DEAD_CODE_COMMAND = (
    r"(?:\b(?:curl|wget)\b[ \t]+(?:-|[\"']?https?://|[\"'$])"
    r"|\|[ \t]*(?:sudo[ \t]+)?(?:ba|z)?sh\b"
    r"|\bbash\b[ \t]+(?:-|<\()"
    r"|(?<![\"'`])\beval\b[ \t]*(?:\((?![ \t]*\))|[\"'$`])"
    r"|\bbase64\b[ \t]+-|\|[ \t]*base64\b|\bbase64\b[ \t]*\("
    r"|\bnc\s+-e|/dev/tcp|\([ \t]*[\"']?https?://|[=,\[][ \t]*[\"']https?://)"
)


# #4987: whitespace inside a COBOL data item: blanks, or up to 3 line breaks (each optionally followed by a
# 6-digit sequence area). Every newline alternative requires the newline itself, so nothing here backtracks.
_COBOL_SEP = r"(?:[ \t]+|[ \t]*(?:\r?\n(?:\d{6})?[ \t]*){1,3})"


def _must_consume_non_ascii(regex: re.Pattern[str]) -> bool:
    """True only when every match of `regex` provably consumes a non-ASCII character, so an ASCII-only haystack has
    no match. Whitelist proof: no IGNORECASE (case folding maps U+017F / U+212A onto ASCII), and a TOP-LEVEL
    (unconditional) item that is a non-ASCII literal or a class of non-ASCII literals/ranges, alone or repeated at
    least once. Anything else, including a parse surprise, is False (the line is read as before)."""
    parser = getattr(re, "_parser", None)
    if parser is None or regex.flags & re.IGNORECASE:
        return False
    try:
        tree = parser.parse(regex.pattern, regex.flags)
    except Exception:  # any surprise means "no proof"
        return False

    def non_ascii_atom(op: Any, av: Any) -> bool:
        if str(op) == "LITERAL":
            return av > 127
        if str(op) == "IN":
            return bool(av) and all(
                (str(o) == "LITERAL" and v > 127) or (str(o) == "RANGE" and v[0] > 127) for o, v in av
            )
        return False

    for op, av in tree:
        name = str(op)
        if non_ascii_atom(op, av):
            return True
        repeated = name in {"MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"} and av[0] >= 1 and len(av[2]) == 1
        if repeated and non_ascii_atom(*av[2][0]):
            return True
    return False


# A data file full of key-shaped values must not fill the report; past this, the count says how many there are.
MAX_LISTED_SECRETS = 500


class SecurityLens:
    """
    Static Application Security Testing (SAST) Engine.

    Identifies raw structural vulnerabilities (Regex Signatures and Shannon Entropy)
    and evaluates them against dynamically injected Policy Thresholds. Data-flow taint
    tracking was removed (#3101), and this lens does not read network centrality: it
    works file-by-file, and graph metrics are applied downstream of it.
    """

    def __init__(self):

        # DEFENSIVE GUARD: ReDoS Prevention
        # Extracts string literals for entropy scanning. Bounded to 64-1024 chars
        # using a non-greedy matcher to prevent catastrophic backtracking on minified files.
        # The (?!\1) lookahead stops the run at the same quote char that opened it, so a
        # short literal (e.g. a 6-char dict key) can't get stitched together with unrelated
        # code text past it just to reach the 64-char floor (#1166).
        self.string_extractor = re.compile(r'(["\'])((?:(?!\1)[^\n]){64,1024}?)\1')

        # ---> THE AUTO-GEN SHIELD <---
        # Bypasses strict security/entropy checks on machine-generated files (Swagger, ESLint disables)
        self.auto_gen_shield = re.compile(
            r"(?:/\*\s*eslint-disable\s*\*/|@generated|DO NOT EDIT|Auto-generated by|generated by swagger|machine generated)",
            re.I,
        )

        # ---> BINARY MAGIC BYTE CONSTANTS <---
        # Used by the scan_binary method to verify file extension integrity
        self.MAGIC_BYTES = {
            ".png": b"\x89PNG\r\n\x1a\n",
            ".jpg": b"\xff\xd8\xff",
            ".jpeg": b"\xff\xd8\xff",
            ".xz": b"\xfd7zXZ\x00",
            ".gz": b"\x1f\x8b",
            ".pdf": b"%PDF-",
            ".zip": b"PK\x03\x04",
            ".ico": b"\x00\x00\x01\x00",
        }

        self.THREAT_HEADERS = [
            b"\x7fELF",  # Linux Executable
            b"MZ",  # Windows Executable
            b"#!/bin/",  # Shell Script
            b"\x00asm",  # WebAssembly
            b"\xcf\xfa\xed\xfe",  # macOS Mach-O
        ]

        # ------------------------------------------------------------------
        # RAW SENSORS (Vulnerability Signatures)
        # ------------------------------------------------------------------
        self.THREAT_SIGNATURES = {
            # 1. Obfuscation & Encoding Signatures
            # #4987: this half reads the comment-blanked code stream (a commented-out `atob(` or `\x41`
            # is not an obfuscated payload; dead_code reports commented-out logic). The invisible-
            # Unicode half is HIDDEN_TEXT_SIGNATURES and reads the RAW text on purpose.
            # #4548: a RUN of escapes (adjacent, or split across string pieces / array elements) is ONE
            # hit, and a run needs 4+ escapes (`"\x65\x76\x61\x6c"` is the shortest encoded word): a lone
            # `\xB0` / `\x1b[0m` / `\u00e9` is a character literal. Counting each `\x5B` scored an embedded
            # glyph table as 32,987 hits (doomretro v_data.c) and every degree sign as one (c_cmds.c).
            "reflection_metaprogramming": re.compile(
                r"\b(?:atob|btoa|base64_decode|base64_encode|gzuncompress|str_rot13)\b|"
                r"(?:\\x[0-9a-fA-F]{2}|\\u[0-9a-fA-F]{4})(?:[ \t\r\n\"',]{0,8}(?:\\x[0-9a-fA-F]{2}|\\u[0-9a-fA-F]{4})){3,}|"
                r'(?:\w{15,}[ \t]*=[ \t]*["\'][A-Za-z0-9+/]{40,}={0,2}["\'])',
                re.I,
            ),
            # 2. Security Control & Safety Bypasses (e.g., Disabling SSL Verification)
            "safety_bypasses": re.compile(
                r"\b(?:atob|btoa|base64_decode|gzinflate|gzuncompress|str_rot13|urldecode)[ \t]*\([ \t]*(?:atob|btoa|base64_decode|gzinflate|gzuncompress|str_rot13|urldecode)\b|"
                r"\b(?:auto_prepend_file|auto_append_file)\b|"
                r'\b(?:ini_set|ini_restore|putenv)[ \t]*\([ \t]*["\'](?:disable_functions|safe_mode|open_basedir|allow_url_fopen)["\'][ \t]*,[ \t]*["\']?(?:0|off|false|)["\']?[ \t]*\)|'
                r'\b(?:disable_functions|safe_mode|open_basedir)\b[ \t]*=[ \t]*(?:off|0|false|""|\'\')|'
                r'process[ \t]*\.[ \t]*env[ \t]*\.[ \t]*NODE_TLS_REJECT_UNAUTHORIZED[ \t]*=[ \t]*["\']?0["\']?|'
                r"\b(?:verify|strictSSL|rejectUnauthorized|CURLOPT_SSL_VERIFY(?:PEER|HOST))[ \t]*[=:,][ \t]*(?:False|0L?)\b|"
                # #4108: the same TLS-verification switch spelled by Go, python's ssl module, curl/git and env vars.
                r"\bInsecureSkipVerify[ \t]*[:=][ \t]*true\b|"
                r"\b_create_unverified_context\b|"
                r"\b(?:verify_mode|cert_reqs)[ \t]*[=:][ \t]*(?:\w+\.)*CERT_NONE\b|"
                r"\bcheck_hostname[ \t]*=[ \t]*False\b|"
                r"\b(?:verify_ssl|ssl_verify|verify_certs?)[ \t]*[=:][ \t]*(?:False|0)\b|"
                r"\bsslVerify[ \t]*[=]?[ \t]*(?:false|0)\b|"
                r"\bPYTHONHTTPSVERIFY[ \t]*=[ \t]*[\"']?0\b|"
                # #6239: Java trust-all forms: named helpers, a HostnameVerifier that returns true, an empty checkServerTrusted.
                r"\b(?:NoopHostnameVerifier|ALLOW_ALL_HOSTNAME_VERIFIER|InsecureTrustManagerFactory|TrustAllStrategy)\b|"
                r"\b(?:set(?:Default)?HostnameVerifier|HostnameVerifier)\b[^\n;]{0,100}->[ \t]*true\b|"
                r"\bboolean[ \t]+verify[ \t]*\([^)\n]{0,80}\bSSLSession\b[^)\n]{0,40}\)[ \t\r\n]{0,40}\{[ \t\r\n]{0,40}return[ \t]+true[ \t]*;|"
                r"\bcheckServerTrusted[ \t]*\([^)\n]{0,160}\)[ \t\r\n]{0,20}(?:throws[ \t]+[\w., \t]{1,60}?[ \t\r\n]{0,20})?\{[ \t\r\n]{0,40}\}|"
                # #6239: .NET accept-any certificate callbacks, PowerShell -SkipCertificateCheck, wget --no-check-certificate.
                r"\bDangerousAcceptAnyServerCertificateValidator\b|"
                r"\bServerCertificate(?:Custom)?ValidationCallback[ \t]*\+?=[^;{}]{0,100}?(?:=>[ \t]*(?:\{[ \t\r\n]{0,40}return[ \t]+)?true\b|\bdelegate\b[^;{}]{0,80}\{[ \t\r\n]{0,40}return[ \t]+true\b)|"
                # PowerShell spellings: a `{ $true }` script block, a TrustAll* CertificatePolicy, a CheckValidationResult returning true.
                r"\bServerCertificateValidationCallback[ \t]*\+?=[ \t]*\{[ \t\r\n]{0,40}(?:return[ \t]+)?\$true\b|"
                r"\bCertificatePolicy[ \t]*=[ \t]*(?:New-Object[ \t]+)?\[?[\w.]{0,40}TrustAll|"
                r"\bCheckValidationResult[ \t]*\([^)\n]{0,160}\)[ \t\r\n]{0,20}\{[ \t\r\n]{0,40}return[ \t]+\$?true\b|"
                r"(?<![\w-])-SkipCertificateCheck\b(?![ \t]*:[ \t]*\$false)|"
                r"\bwget\b[^\n|;&]{0,120}?[ \t]--no-check-certificate\b|"
                r"^[ \t]*check_certificate[ \t]*=[ \t]*(?:off|no)\b|"
                r"\bNODE_TLS_REJECT_UNAUTHORIZED\b[\"'\]]{0,2}[ \t]*[=:][ \t]*[\"']?0\b|"
                # `-k` is curl's --insecure; `-K` (config file) must stay silent, so the case flag is scoped off.
                r"\bcurl\b[^\n|;&]{0,120}?(?:[ \t]--insecure\b|(?-i:[ \t]-[A-Za-z]{0,6}k[A-Za-z]{0,6})(?=[ \t]|$))",
                re.I | re.M,
            ),
            # 3. Network & I/O Exfiltration Vectors
            "io": re.compile(
                r"\b(?:fetch|XMLHttpRequest|WebSocket|http\.request|https\.request|requests\.(?:post|put|get)|urllib\.request\.urlopen)\b\s*\(|"
                r"\b(?:curl_exec|fsockopen|pfsockopen|stream_socket_client|file_get_contents)\b\s*\(|"
                # dns.* prefix required: bare resolve(/resolve4( etc. collide with the extremely
                # common Path.resolve()/Promise.resolve() and produce noise unrelated to DNS
                # exfiltration (#1166).
                r"\b(?:dns_get_record|gethostbyname|socket\.gethostbyname|dns\.resolve(?:4|6|Cname|Txt)?)\b\s*\(|"
                r"(?:https?|ftp|tcp|udp|wss?):\/\/(?:(?:\d{1,3}\.){3}\d{1,3}|\[[0-9a-fA-F:]+\]|.*?\.(?:ngrok\.io|ngrok-free\.app|localtunnel\.me|pastebin\.com|workers\.dev|s3\.amazonaws\.com|requestbin\.net|pipedream\.net))",
                re.I | re.X,
            ),
            # 4. Dynamic Code Execution (RCE Vectors)
            "high_risk_execution": re.compile(
                r"\b(?:BPXBATCH|IKJEFT01|IRXJCL)\b|"
                r"\bEXEC\s+CICS\s+(?:START|LINK\s+PROGRAM|XCTL)\b\s*\(\s*[A-Za-z_-]+\s*\)|"
                r'\b(?:eval|Function|setTimeout|setInterval)\b\s*\(\s*(?:atob|base64_decode|gzinflate|\$|_[a-zA-Z]|["\']|`)|'
                # Requires an actual call (trailing paren), not just the bare word -- "system"
                # in particular is common English prose (e.g. "Build System") that a bare \b
                # word-boundary match would hallucinate on (#1166).
                r"\b(?:document\.write|location\.replace|create_function|passthru|shell_exec|system)\s*\(|"
                # #4548: `assert` is an RCE vector only in PHP, where assert() evaluates a STRING
                # (or a variable holding one); C/C++/Python `assert(x > 0)` is a sanity check. The
                # first argument has to be a string literal or a `$variable`.
                r"\bassert\s*\(\s*(?:[\"']|\$)|"
                r"child_process\.(?:exec|spawn|fork)|"
                r'(?:window|global|this|globalThis)\[[ \t]*(?:["\'][a-zA-Z]["\'][ \t]*\+[ \t]*){1,15}["\'][a-zA-Z]["\'][ \t]*\][ \t]*\(|'
                r"\$[a-zA-Z_\x7f-\xff][a-zA-Z0-9_\x7f-\xff]*\s*\(\s*\$_(?:POST|GET|COOKIE|REQUEST|HEADERS)|"
                # #8433: Python malware idioms, scoped to python in HIGH_RISK_EXECUTION_SCOPE. `exec(` of a decoded
                # or built string (a plain literal or a bare name is not matched), a base64 payload written to
                # a file (decode-and-drop stagers), and `marshal.loads(` (the code-object loader of obfuscated droppers).
                r"(?<![\w.])exec[ \t]*\([ \t]*(?:(?:base64\.)?b64decode|(?:zlib\.)?decompress|codecs\.decode|marshal\.loads|bytes\.fromhex|f[\"'\x60]|[\"'][^\"'\n]{0,80}[\"'][ \t]*(?:%|\+|\.format|\.join)|[A-Za-z_][\w.]{0,40}\.decode[ \t]*\()|"
                r"\.write[ \t]*\([ \t]*(?:base64\.)?b64decode[ \t]*\(|"
                r"\bmarshal\.loads[ \t]*\(|"
                # #8433 slice 2: javascript-obfuscator identifiers (`_0x` + 4-6 LOWERCASE hex, used as a call, an index or a
                # string-array / wrapper assignment; `0x1f`, `my_0x1a2b`, `_0xFFFF` and a bare mention stay silent).
                r"(?-i:(?<![\w$])_0x[0-9a-f]{4,6})(?![\w$])[ \t]*(?:[(\[]|=[ \t]*(?:\[|function\b))|"
                # #8433 slice 2: a `pull_request_target` workflow (runs with secrets on a fork's PR) that checks out or runs
                # the PR head: a `ref:` / `repository:` / `run:` line, or a script-body line, that expands github.head_ref or
                # github.event.pull_request.head.*. An env-var assignment (`BRANCH: ${{ github.head_ref }}`) is the safe form.
                r"\bpull_request_target\b(?:[^\n]*\n){0,150}?(?:(?:-[ \t]*)?(?:ref|repository|run)[ \t]*:|(?![\w.-]+[ \t]*:))[^\n]*"
                r"\$\{\{[ \t]*github\.(?:head_ref|event\.pull_request\.head\.(?:ref|sha|repo\.full_name))[ \t]*\}\}|"
                # #8433 slice 2: the whole secrets context serialised (`toJSON(secrets)`), the exfiltration idiom; one named
                # secret (`toJSON(secrets.X)`) and other contexts (`toJSON(github)`) are not it.
                r"\$\{\{[^}\n]{0,80}?\btoJSON[ \t]*\([ \t]*secrets[ \t]*\)|"
                r"getattr\s*\(\s*__import__\s*\(|importlib\.import_module\s*\(|\brequire\s*\(\s*(?!['\"])[a-zA-Z_$]|__builtins__\[|Assembly\.Load\s*\(|"
                r"\$\{\{\s*github\.event\.(?:issue|pull_request|comment|review|push\.commits).*?\}\}",
                re.I | re.X,
            ),
            # 5. Prototype Pollution & Global State Flux
            "state_mutation": re.compile(
                r"\b[A-Za-z0-9_]+[ \t]*\.[ \t]*prototype[ \t]*\.[ \t]*[A-Za-z0-9_]+[ \t]*=|"
                r"\.[ \t]*__proto__[ \t]*=[ \t]*[{a-zA-Z]|"
                # #4108 slice 7: the same pollution reached by a property write THROUGH __proto__
                # (`o.__proto__.admin = 1`, `o["__proto__"]["admin"] = 1`) or by a descriptor / merge
                # call whose target is Object.prototype itself (a `Foo.prototype` mixin is ordinary).
                r"[.\[][ \t]*[\"']?__proto__[\"']?[ \t]*\]?[ \t]*(?:\.[ \t]*[A-Za-z0-9_]+|\[[^\]\n]{1,80}\])[ \t]*=(?!=)|"
                r"\bObject[ \t]*\.[ \t]*(?:defineProperty|defineProperties|assign|setPrototypeOf)[ \t]*\([ \t]*Object[ \t]*\.[ \t]*prototype\b|"
                r"\b(?:window|global|globalThis|document)[ \t]*\.[ \t]*(?:fetch|eval|setTimeout|setInterval|Promise|console|JSON|XMLHttpRequest|WebSocket|Buffer)[ \t]*=|"
                # #4108 slice 7: process-wide loader / runtime hijack through the environment: a write
                # to LD_PRELOAD, LD_LIBRARY_PATH, DYLD_INSERT_LIBRARIES, PYTHONPATH or NODE_OPTIONS
                # (`os.environ[..] =`, `os.putenv(..)`, `process.env.X =`, Go `os.Setenv`). Other
                # variables are ordinary configuration and stay unmatched.
                r"\benviron[ \t]*\[[ \t]*[\"']?(?:LD_PRELOAD|LD_LIBRARY_PATH|DYLD_INSERT_LIBRARIES|PYTHONPATH|NODE_OPTIONS)[\"']?[ \t]*\][ \t]*=(?!=)|"
                r"\b(?:putenv|setenv)[ \t]*\([ \t]*[\"']?(?:LD_PRELOAD|LD_LIBRARY_PATH|DYLD_INSERT_LIBRARIES|PYTHONPATH|NODE_OPTIONS)\b|"
                r"\bprocess[ \t]*\.[ \t]*env[ \t]*\.[ \t]*(?:LD_PRELOAD|LD_LIBRARY_PATH|DYLD_INSERT_LIBRARIES|PYTHONPATH|NODE_OPTIONS)[ \t]*=(?!=)|"
                r"\$(?:GLOBALS|_(?:SERVER|GET|POST|COOKIE|REQUEST|ENV|SESSION))[ \t]*\[[^\]]+\][ \t]*=[ \t]*[^=]|"
                r"\bextract[ \t]*\([ \t]*\$(?:_(?:GET|POST|REQUEST|COOKIE)|GLOBALS)\b|"
                r"\b__builtins__[ \t]*\[[^\]]+\][ \t]*=|"
                r"\bsys[ \t]*\.[ \t]*modules[ \t]*\[[^\]]+\][ \t]*=",
                re.I,
            ),
            # 6. Commented-out Executable Logic (Deprecated Trails)
            # BUG FIX (confirmed via this repo's own GitHub Advanced Security self-scan, #847):
            # the bare `#` comment-marker alternative matched a script's own `#!/bin/bash`
            # shebang line -- a `#` immediately followed by `!` is never "commented-out
            # executable logic", it's the interpreter directive every real shell script
            # requires. `(?!!)` excludes only that one shape; every other real `#`-comment
            # (including a genuine commented-out `# curl ... | bash`) still matches exactly
            # as before.
            "dead_code": re.compile(
                # #4548: a bare `http` is every comment URL (`// see http://...`, the GPL notice's
                # `<http://www.gnu.org/licenses/>`), not commented-out logic. A commented-out network
                # CALL carries the URL as a quoted/parenthesised argument, so `http` only counts right
                # after an opening quote or paren.
                # #4987: the same holds for the words bash, curl, wget, eval and base64: in prose
                # ("the bash shell", "eval is slow") they are English. They count only in the shape of
                # a command or call (_DEAD_CODE_COMMAND).
                # #4548: a `//` after `:` or a quote is a URL scheme or a string literal on a code line
                # (odamex `find("http://", 0)`), not a comment opening.
                r"(?:(?<![:\"'])//|#(?!!)|--|\*>|^.{6}\*)[^\n]*?(?:" + _DEAD_CODE_COMMAND + r"|\bBPXBATCH\b)|"
                r"/\*(?:(?!\*/).){0,500}?" + _DEAD_CODE_COMMAND,
                re.I,
            ),
            # 7. Low-Level Cryptographic & Bitwise Operations
            "bitwise_ops": re.compile(
                r"\b\w+[ \t]*=[ \t]*\w+(?:[ \t]*\^[ \t]*\w+){2,20}|"
                r"(?:\w+\[[^\]\n]{1,50}\][ \t]*\^[ \t]*=?[ \t]*(?:0x[0-9a-fA-F]+|\d+|\w+)[ \t]*;[ \t]*){3,20}",
                re.I,
            ),
            # 8. Steganographic Payload Imports
            # #4108 slice 9: the loader may also be `require_relative`, `loadfile`, python's
            # `import_module` / `run_path`; a backtick string and a PHP
            # `__DIR__ . "/x.png"` path prefix are the same call; more payload containers (bmp, webp,
            # bin, mp4, ogg; archives such as .gz stay out: a gradle `include "x.tar.gz"` is a copy spec). A bundler `import logo from "./x.png"` stays unmatched.
            "shadow_imports": re.compile(
                r"\b(?:require|include|import|require_once|include_once|source|load|dofile|require_relative|loadfile"
                r"|import_module|run_path)\b\s*+(?:\(\s*+)?"
                r"(?:(?:__DIR__|dirname[ \t]*\([ \t]*__FILE__[ \t]*\))[ \t]*\.[ \t]*)?"
                r'["\'`][^"\'`]+\.(?:png|jpg|jpeg|gif|ico|pdf|zip|tar|dat|tmp|log|txt|csv|wav|mp3'
                r'|bmp|webp|bin|mp4|ogg)["\'`]',
                re.I,
            ),
            # 9. Unicode Homoglyphs & Typosquatting
            "homoglyphs": re.compile(
                r"\b(?:import|from|require|include|require_once|fetch|XMLHttpRequest)\b"
                r"[^\n]*?(?:[\u0400-\u04FF]|"
                r"[\u0370-\u03FF]|"
                r"[\U0001D400-\U0001D7FF])",
                re.I,
            ),
            # 10. Hardcoded Secrets & Credentials
            # The credential names come from a multilingual lexicon (#3832): a
            # German `passwort`, a Brazilian `senha` or a Spanish COBOL
            # `CONTRASENA` field is the same leak as an English `password`.
            "hardcoded_secrets": re.compile(
                r"\b(" + CODE_CREDENTIAL_ALTERNATION + r")\b[ \t]*(?:[:=]|=>)[ \t]*[\"'][A-Za-z0-9\-_+/=]{16,}[\"']|"
                # #4108: the name may be a compound (`DB_PASSWORD`, `aws_secret_access_key`: `\b` is no boundary
                # inside `_`), may be closed by a quote (JSON `"password": "..."`), and the value may carry the
                # punctuation of a real password. These are weaker anchors (`progress_token = "buildProgressToken"`
                # is an identifier), so the value needs a digit or punctuation. The suffix list is closed
                # (`secret_name`, `token_url` stay out).
                # #4108 slice 16: the compound may also be camelCase (`dbPassword`, `apiSecret`: a lowercase run
                # right before a capitalised name; `monkey` stays out), and a typed declaration may sit between the
                # name and the `=` (`authToken: string = "..."`, `API_KEY: &str = "..."`).
                r"(?:(?<![A-Za-z0-9])(?:[A-Za-z0-9]{1,16}[_-]){0,3}|(?<![A-Za-z0-9])(?-i:[a-z][a-z0-9]{0,15}(?=[A-Z])))("
                + CODE_CREDENTIAL_ALTERNATION
                + r")(?:[_-](?:access[_-]key|key|value|string))?[\"']?"
                r"(?:[ \t]*:[ \t]*[A-Za-z_&][A-Za-z0-9_<>\[\]&?.,]{0,30})?[ \t]*(?:[:=]|=>)[ \t]*[\"']"
                r"(?=[A-Za-z0-9\-_+/=!@#$%^&*~]*[0-9!@#$%^&*~/+=])[A-Za-z0-9\-_+/=!@#$%^&*~]{16,}[\"']|"
                r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|"
                r"\bgithub_pat_[0-9a-zA-Z_]{40,}|"
                r"\bgh[ousr]_[0-9a-zA-Z]{36}\b|"
                r"\bglpat-[0-9a-zA-Z_-]{20,}|"
                r"\bnpm_[0-9a-zA-Z]{36}\b|"
                r"\bsk-(?:ant|proj)-[0-9a-zA-Z_-]{20,}|"
                r"\bhf_[0-9a-zA-Z]{34,}\b|"
                r"hooks\.slack\.com/services/T[0-9A-Z]+/B[0-9A-Z]+/[0-9a-zA-Z]{20,}|"
                # #4548: a COBOL data item opens with a level number, 1-2 digits (`05 WS-PASSWORD ...`, `1 WS-PASSWORD ...`); without it
                # the stem `KEY` matched English prose ("keyword value 'acs'" in a changelog).
                # #4987: the name, PIC and VALUE may sit on different lines (a continuation line carries no level
                # number), optionally behind a 6-digit sequence area. The level stays on the name's line; a level-88
                # condition name is no credential, and a literal with a blank is a message (`INVALID-KEY VALUE 'Invalid key pressed'`).
                r"\b(?!88\b)\d{1,2}[ \t]+(?:[A-Za-z0-9]{1,16}-){0,4}("
                + COBOL_CREDENTIAL_ALTERNATION
                + r")[A-Za-z0-9_-]*\b"
                + _COBOL_SEP
                + r"(?:IS"
                + _COBOL_SEP
                + r")?(?:PIC"
                + _COBOL_SEP
                + r"[A-Za-z0-9\-\(\)]+"
                + _COBOL_SEP
                + r")?VALUE"
                + _COBOL_SEP
                + r"['\"][^'\"\s]+['\"]|"
                r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |PGP |ENCRYPTED )?(?:PRIVATE KEY|MESSAGE|CERTIFICATE)-----|"
                r"\b(?:sk_live|rk_live)_[0-9a-zA-Z]{24,99}\b|"
                r"\bghp_[0-9a-zA-Z]{36}\b|"
                r"\bxox[baprs]-[0-9a-zA-Z]{10,48}\b|"
                r"\bAIza[0-9A-Za-z\-_]{35}\b|"
                r"\b(?:AKIA|ABIA|ACCA|ASIA)[0-9A-Z]{16}\b|"
                r"ssh-(?:rsa|ed25519)[ \t]+[A-Za-z0-9+/]+[=]{0,2}",
                re.I,
            ),
            # 13. Raw Database Sinks
            # gitgalaxy#3019: the verb must be invoked ON a receiver. The previous
            # form was bare alternatives (`\b(?:execute|query|raw|cursor|...)\b\s*\(`),
            # which claimed 240 hits across 76 crucible files, most of them not
            # database sinks at all:
            #   - `Query(` x63 -- FastAPI's query-PARAMETER helper (and GraphQL's
            #     `Query(`). This alone drove the ~0% precision of the API-near-sink
            #     correlation (#3018): fastapi's test_annotated.py, a file with no
            #     database code whatsoever, scored 13 "confirmed SQL injections".
            #   - bare `execute(` x95 -- overwhelmingly DECLARATIONS, not calls
            #     (`fun execute(): Response`, `function execute(`, `void execute(`).
            #   - `raw(` x16, `CURSOR (` x2 (a COBOL cursor declaration, not a query).
            #   - `\s*` let the verb and its paren sit on DIFFERENT LINES, which is
            #     how one hit landed on the word "raw" inside an English prose comment.
            # A receiver anchor excludes every one of those shapes by construction: a
            # declaration has no receiver, and neither does `Query(...)`.
            #
            # `->` is not optional. Perl DBI's `$sth->execute()` / `$insert->execute(
            # $value, $sortorder)` (bugzilla) are genuine sinks, and a `\.`-only anchor
            # would silently drop every one of them -- trading a false-positive problem
            # for a worse false-negative one.
            #
            # `cursor` is deliberately absent: `conn.cursor()` creates a cursor, it does
            # not execute a query. Its execution shows up as `.execute(` on the next line.
            #
            # Measured on the language-crucible corpus: 240 hits/76 files -> 146/28.
            "db_hooks": re.compile(
                r"(?:\.|->)[ \t]*(?:execute|executemany|executescript|executeBatch|executeQuery"
                r"|executeUpdate|query|rawQuery|prepareStatement|createStatement)[ \t]*\("
                r"|\b(?:execute_sql|query_db|mysqli_query|pg_query|pg_exec|sqlite3_exec|sqlite3_prepare)[ \t]*\(",
                re.I,
            ),
            # 14. Unicode Steganography (GlassWorm-style invisible payload smuggling, #1150)
            # Variation Selectors (U+FE00-FE0F), Variation Selectors Supplement
            # (U+E0100-E01EF), and the Unicode Tags block (U+E0000-E007F) have no
            # legitimate use in source code beyond a SINGLE trailing VS16 forcing
            # emoji presentation (e.g. "❤️"). A single hit is common and
            # benign; a RUN of 3+ consecutive codepoints from these blocks has no
            # legitimate source -- it's the exact shape a byte-encoded hidden
            # payload takes (each invisible codepoint carries one encoded byte, so
            # a useful payload necessarily requires many in a row). The {3,}
            # quantifier is what keeps this signal both real and low-noise.
            #
            # #4135: the one legitimate RUN of Tags-block codepoints is an emoji
            # subdivision flag (England/Scotland/Wales): U+1F3F4 WAVING BLACK FLAG,
            # then a CLDR subdivision id spelled in TAG LATIN SMALL LETTER / TAG
            # DIGIT codepoints (U+E0061-E007A, U+E0030-E0039), then CANCEL TAG
            # U+E007F -- e.g. U+1F3F4 + "gbeng" + U+E007F. A subdivision id is a
            # 2-letter or 3-digit region plus 1-4 alphanumerics, so 3-7 tag chars.
            # The exemption is deliberately tight: the run must START right after
            # U+1F3F4, hold only 3-7 lowercase/digit tags, and END at the U+E007F
            # with no further invisible codepoint after it. Anything else -- tags
            # with no flag base, uppercase/punctuation tags, an overlong id, a
            # missing CANCEL TAG, or extra payload codepoints trailing the flag --
            # still fires on the whole run. The leading `(?<![...])` keeps every
            # match anchored at a run's start (finditer never matched mid-run
            # before either, the greedy {3,} consumed the whole run), so a skipped
            # flag cannot be re-matched from its second codepoint.
            "unicode_steganography": re.compile(
                "(?<![\\uFE00-\\uFE0F\\U000E0100-\\U000E01EF\\U000E0000-\\U000E007F])"
                "(?!(?<=\\U0001F3F4)[\\U000E0030-\\U000E0039\\U000E0061-\\U000E007A]{3,7}\\U000E007F\\uFE0F?"
                "(?![\\uFE00-\\uFE0F\\U000E0100-\\U000E01EF\\U000E0000-\\U000E007F]))"
                "[\\uFE00-\\uFE0F\\U000E0100-\\U000E01EF\\U000E0000-\\U000E007F]{3,}"
            ),
            # 15. Self-Referential File Propagation (worm/self-copy pattern, #1150)
            # A worm's defining mechanical trait is duplicating or overwriting
            # itself. Requires a self-file-reference token (__filename/__dirname/
            # import.meta.url in JS, __file__ in Python, __FILE__ in PHP/Ruby) as
            # the literal first argument to a copy/write/rename call. Deliberately
            # narrower than "self-ref token anywhere near a write call" (too
            # FP-prone against legitimate path-resolution idioms like
            # path.dirname(__filename)) and excludes bare open(__file__)/readFileSync
            # reads (common benign self-inspection, e.g. version banners) --
            # only the unambiguous "self-path handed straight into a mutating
            # call" shape qualifies.
            # A worm's defining mechanical trait: duplicating or overwriting
            # itself. The precision rule that shipped in #1150/#1169 is kept
            # exactly -- the self-reference token has to visibly, directly feed
            # a copy/write call, never merely appear nearby -- and only the
            # ways it can *reach* that call are broadened (#1172, #1174).
            #
            # #1172: `__FILE__` was already an accepted token, but no PHP or
            # Ruby copy/write function was ever paired with it, so that half of
            # the alternation was dead: `__FILE__` appears only in PHP/Ruby
            # source, which never calls `shutil.copy`. PowerShell and Shell are
            # added for the same reason they matter in the wild -- self-copy to
            # a startup folder or cron directory is the classic dropper
            # persistence step.
            #
            # #1174: two shapes that are equally worm-like slipped through the
            # literal-first-argument rule -- a single bounded path-normalization
            # wrapper (`os.path.abspath(__file__)`), and read-then-write
            # (`fs.writeFileSync(dest, fs.readFileSync(__filename))`), which is
            # a self-copy spelled as two calls.
            #
            # Every quantifier here is bounded (Engine Rule 14); `$0` is only
            # ever accepted as a literal argument to `cp`/`install`, since it is
            # otherwise ubiquitous in usage banners and logging.
            "self_propagation": re.compile(
                # 1. copy/write/rename call taking the self-reference as its
                #    first argument, optionally through ONE normalizer.
                r"\b(?:fs\.(?:copyFileSync|writeFileSync|appendFileSync|renameSync|copyFile|cpSync|cp)"
                r"|(?:File|IO)\.copy_stream|shutil\.(?:copy2?|copyfile|move)|os\.rename"
                r"|FileUtils\.(?:cp|copy|mv)|File\.write"
                r"|file_put_contents|copy|rename"
                r"|Copy-Item|Move-Item"
                r")\s*\(\s*"
                r"(?:(?:os\.path\.(?:abspath|realpath|normpath)|path\.resolve|Resolve-Path|realpath)\s*\([ \t]*){0,1}"
                r"[\"']?(?:(?:__filename|__dirname|import\.meta\.url|__file__"
                r"|\$PSCommandPath|\$MyInvocation\.MyCommand\.Path|\$0)\b"
                # #4108: the interpreter's own script path reached another way.
                r"|sys\.argv\[0\]|\$_SERVER\[[\"']SCRIPT_FILENAME[\"']\])"
                # 2. shell / powershell command form -- no parentheses at all.
                r"|\b(?:cp|install|Copy-Item|Move-Item)\b[ \t]+"
                r"(?:-{1,2}[A-Za-z-]{1,20}(?:[ \t]+[A-Za-z0-9._/=-]{1,32})?[ \t]+){0,3}"
                r"[\"']?(?:(?:\$0|\$PSCommandPath|\$MyInvocation\.MyCommand\.Path|\$BASH_SOURCE)\b"
                r"|\$\{(?:0|BASH_SOURCE(?:\[0\])?)\})"
                # 2b. paren-less ruby call (#4108): `FileUtils.cp __FILE__, dest`.
                r"|\bFileUtils\.(?:cp|copy|mv|install)[ \t]+[\"']?(?:__FILE__|\$0)\b"
                # 3. read-then-write: writing elsewhere the bytes it just read
                #    of itself. Bounded, lazy gap over a negated class.
                r"|\b(?:fs\.(?:writeFileSync|appendFileSync)|File\.write|file_put_contents"
                r"|shutil\.copyfileobj)\s*\([^)\n]{0,120}?"
                r"(?:fs\.readFileSync|File\.read|file_get_contents|open)\s*\(\s*"
                r"(?:(?:os\.path\.(?:abspath|realpath|normpath)|path\.resolve|realpath)\s*\([ \t]*){0,1}"
                r"[\"']?(?:__filename|__dirname|import\.meta\.url|__file__)\b",
                re.I,
            ),
        }

        # #4987: HIDDEN-TEXT halves of signatures, scanned on the RAW text (comments included) and added to
        # the same count: a comment is where a Trojan-Source / zero-width payload hides, and it renders
        # as nothing, so it is never "just a comment".
        self.HIDDEN_TEXT_SIGNATURES = {
            # Invisible Unicode. #3814: a ZWNJ / ZWJ right after a virama is Indic spelling
            # (`क्‍ष`, allowed in names by UAX #31 A1/A2), not hidden text -- only that is exempt.
            "reflection_metaprogramming": re.compile(
                # #4108: the Trojan-Source bidi isolates (U+2066-2069), the Arabic letter mark (U+061C) and the
                # word joiner / invisible math operators (U+2060-2064) render as nothing and were missed.
                # Interlinear marks (U+FFF9-FFFB) are handled below: only an unpaired one is hidden text.
                r"[\u200B\uFEFF\u200E\u200F\u202A-\u202E\u2060-\u2064\u2066-\u2069\u061C]"
                r"|(?<![" + VIRAMA + r"])[\u200C\u200D]"
                # #4108: the Mongolian vowel separator (U+180E) is Cf and renders as nothing; it is real spelling
                # only right after a Mongolian letter (a free variation selector U+180B-180D may sit between),
                # so anywhere else (and the 2nd of a run) is hidden text.
                r"|(?<![\u1820-\u1878\u1880-\u18aa])(?<![\u1820-\u1878\u1880-\u18aa][\u180b-\u180d])\u180e"
                # #4108: interlinear annotation marks (U+FFF9-FFFB) are invisible in most renderers. A well-formed
                # anchor / separator / terminator on one line is real annotation; a mark without its partners is not.
                r"|\ufff9(?![^\ufff9-\ufffb\n]{0,500}\ufffa[^\ufff9-\ufffb\n]{0,500}\ufffb)"
                r"|\ufffa(?![^\ufff9-\ufffb\n]{0,500}\ufffb)"
                r"|(?m:^[^\ufff9\n]*\ufffb)|(?<=[\ufff9\ufffb])\ufffb"
            ),
            # The Hangul filler renders as blank, so it spoofs a name wherever it sits.
            "homoglyphs": re.compile(
                r"\b(?:import|from|require|include|require_once|fetch|XMLHttpRequest)\b[^\n]*?\u3164"
                # #4108: two or more fillers in a row are a blank name or padding, never Korean spelling
                # (a lone U+115F / U+1160 is a legitimate conjoining-jamo placeholder).
                r"|[\u3164\u115f\u1160\uffa0]{2,}",
                re.I,
            ),
        }
        # (key, regex, raw_only): the scan order -- each main signature, then the hidden-text halves.
        self._scan_plan: list[tuple[str, re.Pattern[str], bool]] = [
            (key, regex, False) for key, regex in self.THREAT_SIGNATURES.items()
        ] + [(key, regex, True) for key, regex in self.HIDDEN_TEXT_SIGNATURES.items()]

        # ---> LITERAL PREFILTER GATES (#3173) <---
        # Each THREAT_SIGNATURE is a keyword alternation; derive a one-of required-
        # literal gate once (the AST walk costs ~100x a small-file finditer, so it is
        # amortized here, never per file). `prefer_selective=True` makes the derivation
        # keep each branch's strong keyword literal instead of a bare `(`/`=`/`.` that
        # the length floor would otherwise drop -- without it only 2/13 gate; with it
        # 10/13 do. A gate is None (run ungated) for signatures with a genuinely
        # literal-free branch (reflection_metaprogramming's zero-width class,
        # unicode_steganography's char-class run, bitwise_ops's operator chains).
        # The gate is strictly ONE-SIDED: a rejection provably means zero regex
        # matches (see tests/tools/scan_content_gate_parity.py). 12/13 signatures are
        # case-insensitive, so every derived gate folds; we fold the haystack once.
        self._signature_gates: dict[str, Any] = {
            key: derive_literal_gate(regex, prefer_selective=True) for key, regex in self.THREAT_SIGNATURES.items()
        }
        self._hidden_gates: dict[str, Any] = {
            key: derive_literal_gate(regex, prefer_selective=True) for key, regex in self.HIDDEN_TEXT_SIGNATURES.items()
        }

        # The long-line pass (#8429) re-reads every 250+ char line in pieces, so a skipped line saves far more than a
        # skipped file does: a 1-char literal is worth probing there, and an ASCII-only line can skip every signature
        # whose match must consume a non-ASCII character.
        self._long_line_gates: dict[str, Any] = {
            key: self._signature_gates.get(key) or derive_literal_gate(regex, min_literal_len=1, prefer_selective=True)
            for key, regex in self.THREAT_SIGNATURES.items()
        }
        self._non_ascii_only: set[str] = {
            key for key, regex in self.THREAT_SIGNATURES.items() if _must_consume_non_ascii(regex)
        }

    def restrict_signatures(self, keys: tuple[str, ...]) -> None:
        """Scan only the main signatures in `keys` (#5500). `scan_content` walks `_scan_plan`, built
        at construction, so assigning a narrower `THREAT_SIGNATURES` afterwards changes nothing."""
        self.THREAT_SIGNATURES = {key: self.THREAT_SIGNATURES[key] for key in keys}
        self._scan_plan = [(key, regex, False) for key, regex in self.THREAT_SIGNATURES.items()]

    def _calculate_shannon_entropy(self, data: str) -> float:
        """
        Calculates the Shannon Entropy of a string to identify base64/encrypted blobs.
        Mathematical Optimization: Refactored the standard formula `math.log2(L) - sum(c * math.log2(c)) / L`
        to execute the division operation completely outside the loop.
        """
        if not data:
            return 0.0

        length = len(data)
        frequencies = Counter(data)

        sum_c_log_c = sum(c * math.log2(c) for c in frequencies.values())
        return math.log2(length) - (sum_c_log_c / length)

    # #4548: signals that read what the program DOES. They scan the comment-blanked code stream
    # (a comment is not an execution, an import or a sink), and are skipped on prose files (a
    # changelog, a README, a MAPINFO data file) where nothing executes. The remaining signals
    # (dead_code, hardcoded_secrets, hidden unicode, entropy) deliberately read the raw text:
    # a commented-out `curl | bash` and a credential left in a comment are real findings.
    CODE_STREAM_SIGNALS = frozenset(
        {
            "high_risk_execution",
            "shadow_imports",
            "state_mutation",
            "db_hooks",
            "io",
            "bitwise_ops",
            "self_propagation",
        }
    )
    # #4987: a commented-out `verify=False` is not a bypass, `atob(` in a comment is not obfuscation, and an
    # import line in a comment imports nothing: these read the code stream too (hidden text is the
    # exception, see HIDDEN_TEXT_SIGNATURES). Prose files still scan them -- no code stream there.
    CODE_STREAM_SIGNALS = CODE_STREAM_SIGNALS | {"safety_bypasses", "reflection_metaprogramming", "homoglyphs"}
    LONG_LINE_SKIPPED = frozenset({"dead_code", "homoglyphs"})  # #8429: not re-read on lines of 250+ chars
    PROSE_SKIPPED_SIGNALS = (CODE_STREAM_SIGNALS - {"reflection_metaprogramming", "homoglyphs"}) | {"dead_code"}

    # #5463: each high_risk_execution alternative is only an execution vector in the languages that have
    # the construct. `require( expr )` is a C++ contract macro, `asio::require(e, ...)` a customization
    # point and Lua's loader; `system(` is not a function in Go. The first rule whose pattern matches the
    # START of the hit decides; a hit whose rule does not list the file's language is dropped. An unknown
    # language (None) or a hit no rule claims keeps the old behaviour.
    _JS_FAMILY = frozenset({"javascript", "typescript", "html"})
    _DYNAMIC_EVAL = _JS_FAMILY | {
        "php",
        "python",
        "embedded_python",
        "ruby",
        "perl",
        "lua",
        "powershell",
        "shell",
        "tcl",
        "scheme",
        "matlab",
        "groovy",
        "rexx",
        "livecode",
        "nix",
        "apex",
        "yaml",
    }
    _MAINFRAME = frozenset({"cobol", "jcl", "rexx", "pli", "hlasm", "bms", "easytrieve", "db2_sql", "csd", "clist"})
    HIGH_RISK_EXECUTION_SCOPE: tuple[tuple[re.Pattern[str], frozenset[str]], ...] = tuple(
        (re.compile(pat, re.I), langs)
        for pat, langs in (
            (r"(?:BPXBATCH|IKJEFT01|IRXJCL)\b", _MAINFRAME | {"shell", "yaml", "assembly"}),
            (r"EXEC\s+CICS\b", _MAINFRAME | {"c", "cpp", "assembly"}),
            (r"eval\b", _DYNAMIC_EVAL),
            (r"(?:Function|setTimeout|setInterval|document\.write|location\.replace)\b", _JS_FAMILY),
            (r"(?:create_function|passthru|shell_exec)\b", frozenset({"php"})),
            (
                r"system\b",
                frozenset(
                    {"c", "cpp", "objectivec", "php", "perl", "ruby", "python", "embedded_python", "matlab", "tcl"}
                    | {"lua", "fortran", "shell"}
                ),
            ),
            (r"assert\b", frozenset({"php"})),
            (r"child_process\b", _JS_FAMILY),
            (r"(?:window|global|this|globalThis)\[", _JS_FAMILY),
            (r"pull_request_target\b", frozenset({"yaml"})),
            (r"_0x", _JS_FAMILY),
            (r"\$\{\{", frozenset({"yaml", "markdown"})),
            (r"\$", frozenset({"php"})),
            (r"(?:getattr|importlib|__builtins__)\b", frozenset({"python", "embedded_python"})),
            (r"(?:exec\b|marshal\.loads\b|\.write\b)", frozenset({"python", "embedded_python"})),
            (r"require\b", _JS_FAMILY | {"php", "ruby", "perl"}),
            (r"Assembly\.Load\b", frozenset({"csharp", "powershell"})),
        )
    )

    @classmethod
    def _high_risk_applies(cls, hit: str, language: str | None) -> bool:
        """Whether a high_risk_execution hit `hit` is a vector in `language` (#5463)."""
        if language is None:
            return True
        for pattern, langs in cls.HIGH_RISK_EXECUTION_SCOPE:
            if pattern.match(hit):
                return language in langs
        return True

    @staticmethod
    def _armor(text: str) -> tuple[str, list[int]]:
        """The ReDoS-armored haystack: stripped lines, lines of 250+ chars emptied (not removed, so a
        match's line number stays the ORIGINAL file's), and each line's stripped-off indent (so a
        match's column does too)."""
        lines = text.splitlines()
        indents = [len(line) - len(line.lstrip()) if len(line) < 250 else 0 for line in lines]
        return "\n".join(line.strip() if len(line) < 250 else "" for line in lines), indents

    @staticmethod
    def _long_line_secret_hits(
        text: str | list[tuple[int, str]],
        regex: re.Pattern[str],
        gate: Any = None,
        folded: dict[int, str] | None = None,
    ) -> list[tuple[int, int, str]]:
        """(line, column, text) of each `regex` match on a line of 250+ chars, both 1-indexed in the ORIGINAL file.
        A line is read in overlapping pieces (`long_lines.CHUNK` / `OVERLAP`); a match seen in two pieces counts once.

        `text` is the file, or its already-cut [(line_no, line)] of 250+ chars. `gate` is the signature's
        required-literal gate (rule_prefilter.derive_literal_gate): a line it rejects cannot hold a match, so no piece of
        it can either and the line is skipped -- the same one-sided proof the main pass uses (#3173). `folded` caches
        fold_haystack(line) per line_no across signatures."""
        step = CHUNK - OVERLAP
        hits: list[tuple[int, int, str]] = []
        long_lines = (
            text
            if isinstance(text, list)
            else [(no, line) for no, line in enumerate(text.splitlines(), 1) if len(line) >= 250]
        )
        for line_no, line in long_lines:
            if gate is not None:
                literals, needs_fold = gate
                if needs_fold:
                    hay = folded.get(line_no) if folded is not None else None
                    if hay is None:
                        hay = fold_haystack(line)
                        if folded is not None:
                            folded[line_no] = hay
                else:
                    hay = line
                if not any(lit in hay for lit in literals):
                    continue
            spans: list[tuple[int, int]] = []
            for start in range(0, len(line), step):
                for m in regex.finditer(line[start : start + CHUNK]):
                    lo, hi = start + m.start(), start + m.end()
                    # the overlap shows one value to two pieces (the later one possibly without the name's head)
                    if any(lo < e and hi > b for b, e in spans):
                        continue
                    spans.append((lo, hi))
                    hits.append((line_no, lo + 1, m.group(0).strip()))
        return hits

    @staticmethod
    def _lists_match(key: str, snip: str, listed: list[str], is_auto_gen: bool) -> bool:
        """Whether a report lists this match. Every secret has to be replaced, so each one is listed where it is (#12623);
        for any other rule three different examples per file are enough, and the report gives the full count."""
        if key == "hardcoded_secrets" and not is_auto_gen:
            return len(listed) < MAX_LISTED_SECRETS
        return len(listed) < 3 and snip not in listed

    def scan_content(
        self, content: str, code_stream: str | None = None, prose: bool = False, language: str | None = None
    ) -> dict:
        """
        Executes primary regex scanning and entropy calculation. Data-flow taint tracking was removed (#3101).

        `code_stream` is the comment-blanked, line-preserving payload from prism (CODE_STREAM_SIGNALS
        read it; omitted -> they read `content`). `prose=True` marks a file with no executable
        surface (plaintext / markdown / csv): the code-behaviour signals are skipped. `language` is the file's
        language id: high_risk_execution alternatives that do not apply to it are dropped (#5463).
        """
        counts: dict[str, int] = {}
        snippets: dict[str, list[str]] = {}
        # (line, column), both 1-indexed in the ORIGINAL file, aligned one-to-one with `snippets`
        # (None where a hit has no location) -- SARIF needs the site of the snippet it prints.
        sites: dict[str, list[list[int] | None]] = {}

        safe_content, indents = self._armor(content)

        # ---> MINIFICATION & OBFUSCATION FALLBACK SCREEN <---
        # If the 250-character anti-ReDoS shield stripped out more than 90% of the file,
        # it is minified. We perform a blazing fast O(N) literal string search on the
        # raw buffer to catch blatant execution hooks without triggering regex timeouts.
        if len(safe_content) < (len(content) * 0.1):
            fast_screen = {
                "high_risk_execution": ["eval(", "setTimeout(", "child_process", "shell_exec("],
                "io": ["XMLHttpRequest", "fetch(", "http.request"],
                "safety_bypasses": ["NODE_TLS_REJECT_UNAUTHORIZED", "disable_functions"],
            }
            for key, literals in fast_screen.items():
                for lit in literals:
                    # Use a fast word-boundary regex to prevent substring hallucination
                    # e.g., prevents "fetch(" from matching inside "prefetch("
                    if key == "high_risk_execution" and not self._high_risk_applies(lit, language):
                        continue
                    if re.search(rf"\b{re.escape(lit)}", content):
                        counts[key] = counts.get(key, 0) + 1
                        snippets.setdefault(key, []).append(f"[Minified Literal Hit]: {lit}")

        is_auto_gen = bool(self.auto_gen_shield.search(content[:2000]))

        # Line positions for the four signals below, keyed the same way
        # detector.py's own threat_locations are (rule_name -> [1-indexed line
        # numbers]) -- exposed via scan_content()'s return so galaxyscope.py can
        # fold them into the shared, persisted ledger (#348).
        positions: dict[str, list[int]] = defaultdict(list)

        def _line_starts(text: str) -> list[int]:
            return [0] + [m.end() for m in re.finditer(r"\n", text)]

        line_starts = _line_starts(safe_content)
        code_hay: tuple[str, list[int], list[int]] | None = None

        # Case-folded copy of the ReDoS-armored haystack, computed once and shared by
        # every case-insensitive literal gate below (#3173). Lazily populated on the
        # first folding gate so gate-free / auto-gen files never pay for it.
        folded_safe: str | None = None

        dead_code_lines: set[int] = set()
        for key, regex, raw_only in self._scan_plan:
            if is_auto_gen and key == "homoglyphs":
                counts.setdefault(key, 0)
                snippets.setdefault(key, [])
                continue

            snippets.setdefault(key, [])
            sites.setdefault(key, [])
            # The fast-screen literal hits seeded above carry no location.
            sites[key].extend([None] * (len(snippets[key]) - len(sites[key])))

            if prose and key in self.PROSE_SKIPPED_SIGNALS:
                counts.setdefault(key, 0)
                continue

            hay, hay_indents, hay_starts = safe_content, indents, line_starts
            if key in self.CODE_STREAM_SIGNALS and not raw_only and code_stream is not None:
                if code_hay is None:
                    code_safe, code_indents = self._armor(code_stream)
                    code_hay = (code_safe, code_indents, _line_starts(code_safe))
                hay, hay_indents, hay_starts = code_hay

            # ---> LITERAL PREFILTER (#3173) <---
            # Skip the regex sweep entirely when the signature's required-literal gate
            # proves the ReDoS-armored haystack cannot match. The gate is strictly
            # one-sided (a rejection == zero matches), so the recorded counts/snippets/
            # positions are identical to running the full sweep -- we only bypass work.
            # counts.setdefault preserves any minified fast-screen hits seeded above.
            gate = (self._hidden_gates if raw_only else self._signature_gates).get(key)
            if gate is not None:
                gate_literals, gate_needs_fold = gate
                if gate_needs_fold:
                    # Cached for the raw haystack only; a code-stream haystack folds per use.
                    if hay is not safe_content:
                        gate_hay = fold_haystack(hay)
                    else:
                        if folded_safe is None:
                            folded_safe = fold_haystack(safe_content)
                        gate_hay = folded_safe
                else:
                    gate_hay = hay
                if not any(lit in gate_hay for lit in gate_literals):
                    counts.setdefault(key, 0)
                    continue

            # A single finditer pass serves both the count and the snippet/position
            # harvest -- len(findall()) equals the number of finditer matches, so
            # counting as we iterate is output-identical while halving the regex
            # work on every threat-bearing file (#3173). We still ADD to any fallback
            # screen hits rather than overwriting them, and the safe_content haystack
            # keeps the 250-char ReDoS armor intact.
            new_hits = 0
            for match in regex.finditer(hay):
                if key == "homoglyphs":
                    # #3885: the signature only finds candidates; a script is not a spoof
                    line_start = hay.rfind("\n", 0, match.start()) + 1
                    line_end = hay.find("\n", match.end())
                    if not carries_homoglyph(hay[line_start : line_end if line_end >= 0 else None]):
                        continue
                if key == "high_risk_execution" and not self._high_risk_applies(match.group(0), language):
                    continue
                line_idx = bisect.bisect_right(hay_starts, match.start()) - 1
                if key == "dead_code":
                    # #4987: one commented-out line is one finding; the `//` inside `http://` would
                    # otherwise open a second match on the same line.
                    if line_idx in dead_code_lines:
                        continue
                    dead_code_lines.add(line_idx)
                new_hits += 1
                snip = match.group(0).strip()
                if self._lists_match(key, snip, snippets[key], is_auto_gen):
                    snippets[key].append(snip)
                    # The match starts inside the stripped line; add the indent back for the column.
                    col = match.start() - hay_starts[line_idx] + hay_indents[line_idx] + 1
                    sites[key].append(None if is_auto_gen else [line_idx + 1, col])

                # Map the exact line indexes of every threat for the persisted ledger (#348, #4987)
                if not is_auto_gen:
                    positions[key].append(line_idx + 1)  # 1-indexed, matching detector.py's convention

            counts[key] = counts.get(key, 0) + new_hits

        # ---> MAINFRAME CREDENTIAL SHAPES (#8625) <---
        # A JCL `PASSWORD=` is 8 characters and unquoted, so the `hardcoded_secrets` signature above (16+ quoted
        # characters) cannot see it. Counted onto the same signal for the languages that carry these shapes.
        if language in MAINFRAME_SECRET_LANGUAGES:
            mf_sites = mainframe_secret_sites(content)
            if mf_sites:
                key = "hardcoded_secrets"
                counts[key] = counts.get(key, 0) + len(mf_sites)
                snips = snippets.setdefault(key, [])
                site_list = sites.setdefault(key, [])
                site_list.extend([None] * (len(snips) - len(site_list)))
                for line_no, col, label in mf_sites:
                    if self._lists_match(key, label, snips, is_auto_gen):
                        snips.append(label)
                        site_list.append(None if is_auto_gen else [line_no, col])
                    if not is_auto_gen:
                        positions[key].append(line_no)

        # ---> LONG-LINE SIGNATURES (#8429) <---
        # `_armor` emptied every line of 250+ chars, so a hit on one was never seen. Re-read only those lines, in
        # overlapping short pieces, for every main signature that is one-line by nature (each piece is under the
        # armor limit, so each regex stays bounded). Not re-read: dead_code (reads comment text the code stream
        # blanks) and homoglyphs (needs its whole line). See docs/known_blind_spots.md.
        # Each haystack is cut into its long lines once, and each long line folded once, for all signatures: on a
        # 19 MB one-line JSON fixture the per-signature re-split and ungated piece sweep cost 34 s of a 37 s scan.
        long_cut: dict[int, list[tuple[int, str]]] = {}
        long_folded: dict[int, dict[int, str]] = {}
        has_long_line = any(len(line) >= 250 for line in content.splitlines())
        for key, regex, raw_only in self._scan_plan if has_long_line else ():
            if key in self.LONG_LINE_SKIPPED or (prose and key in self.PROSE_SKIPPED_SIGNALS):
                continue
            if raw_only:
                # Hidden text reads the raw line whole: its lookbehinds / pairing lookaheads would misfire at a
                # piece edge, and the pattern is character classes with bounded lookarounds (linear).
                long_hits = [
                    (line_no, m.start() + 1, m.group(0))
                    for line_no, line in enumerate(content.splitlines(), 1)
                    if len(line) >= 250
                    for m in regex.finditer(line)
                ]
            else:
                src = code_stream if (code_stream is not None and key in self.CODE_STREAM_SIGNALS) else content
                if id(src) not in long_cut:
                    long_cut[id(src)] = [(no, line) for no, line in enumerate(src.splitlines(), 1) if len(line) >= 250]
                    long_folded[id(src)] = {}
                lines = long_cut[id(src)]
                if key in self._non_ascii_only:
                    lines = [(no, line) for no, line in lines if not line.isascii()]
                long_hits = self._long_line_secret_hits(
                    lines, regex, self._long_line_gates.get(key), long_folded[id(src)]
                )
            if key == "high_risk_execution":
                long_hits = [h for h in long_hits if self._high_risk_applies(h[2], language)]
            if not long_hits:
                continue
            counts[key] = counts.get(key, 0) + len(long_hits)
            snips = snippets.setdefault(key, [])
            site_list = sites.setdefault(key, [])
            site_list.extend([None] * (len(snips) - len(site_list)))
            for line_no, col, snip in long_hits:
                if self._lists_match(key, snip, snips, is_auto_gen):
                    snips.append(snip)
                    site_list.append(None if is_auto_gen else [line_no, col])
                if not is_auto_gen:
                    positions[key].append(line_no)

        # ---> 3. SHANNON ENTROPY (Obfuscation Detection) <---
        entropy_hits = 0
        entropy_snippets: list[str] = []

        if is_auto_gen:
            counts["entropy"] = 0
            snippets["entropy"] = []
        else:
            for match in self.string_extractor.finditer(safe_content):
                extracted_string = match.group(2)
                # Ensure it's dense data, not prose (checking for spaces)
                if extracted_string.count(" ") < 3:
                    entropy = self._calculate_shannon_entropy(extracted_string)
                    if entropy > 4.8:
                        entropy_hits += 1
                        positions["entropy"].append(bisect.bisect_right(line_starts, match.start()))
                        if len(entropy_snippets) < 3:
                            entropy_snippets.append(extracted_string[:60] + "...")

            # #8429: `_armor` emptied every line of 250+ chars, so a literal on one was never measured. The
            # extractor already bounds a literal at 1024 chars, so it reads the raw long line (not 200-char pieces,
            # which would cut a 300-char literal in two); a pass over a line is linear in its quote count.
            for line_no, line in enumerate(content.splitlines(), 1):
                if len(line) < 250:
                    continue
                for match in self.string_extractor.finditer(line):
                    extracted_string = match.group(2)
                    if extracted_string.count(" ") < 3 and self._calculate_shannon_entropy(extracted_string) > 4.8:
                        entropy_hits += 1
                        positions["entropy"].append(line_no)
                        if len(entropy_snippets) < 3:
                            entropy_snippets.append(extracted_string[:60] + "...")

            counts["entropy"] = entropy_hits
            snippets["entropy"] = entropy_snippets

        # Data-flow taint tracking removed (#3101): the tainted_injection signal was
        # score-dead since #1020 and measured ~0% precision / ~0% recall on the corpus.

        sites["entropy"] = [None] * len(snippets["entropy"])
        return {"counts": counts, "snippets": snippets, "positions": dict(positions), "sites": sites}

    def scan_binary(self, raw_bytes: bytes, ext: str) -> dict:
        """
        Binary Magic Byte & Entropy Analyzer.
        Validates compiled chunks against expected magic bytes and scans for
        embedded execution headers or extreme cryptographic entropy indicating packed malware.
        """
        threats: dict[str, Any] = {}

        if not raw_bytes:
            return threats

        expected_magic = self.MAGIC_BYTES.get(ext.lower())
        if expected_magic and not raw_bytes.startswith(expected_magic):
            threats["sec_extension_mismatch"] = 1
            threats["threat_snippet"] = f"Expected {expected_magic}, found mismatch"
        elif ext.lower() == ".tar" and not _is_tar_header(raw_bytes):
            threats["sec_extension_mismatch"] = 1
            threats["threat_snippet"] = "Expected a tar header (ustar magic or valid checksum), found mismatch"

        for header in self.THREAT_HEADERS:
            if header in raw_bytes:
                threats["sec_high_risk_execution"] = 1
                threats["threat_snippet"] = f"Embedded execution header found: {header}"
                break

        try:
            length = len(raw_bytes)
            if length > 256:
                frequencies = Counter(raw_bytes)
                entropy = 0.0
                for count in frequencies.values():
                    probability = count / length
                    entropy -= probability * math.log2(probability)

                if entropy > 7.95:
                    threats["sec_reflection_metaprogramming"] = 1
                    threats["threat_snippet"] = f"Extreme binary entropy detected: {entropy:.2f}"
        except Exception as e:
            logger.debug(f"Binary entropy check failed, skipping this signal: {e}")

        return threats
