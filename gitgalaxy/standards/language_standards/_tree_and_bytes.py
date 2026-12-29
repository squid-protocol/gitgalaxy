# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""#12170: pieces of the two owner rulings of 2026-12-29 that many languages share.

`high_risk_execution`: a recursive tree delete and setting a setuid or setgid bit are sites. A delete of one file or of an
empty directory is not, so a call that takes an option is a site only with the option (`recursive: true`).
`explicit_casts`: turning text into bytes or bytes into text is a site. `encode` / `decode` alone name other codecs too
(base64, JSON, JWT), so a rule asks for the charset, the class, or the empty argument list where that is the text form.
"""

# The arguments before the one that decides, inside the call's own parentheses (two levels nested).
ARGS = r"(?:[^()]|\((?:[^()]|\([^()]{0,80}\)){0,80}\)){0,160}?"

# An octal mode of four digits whose first sets setuid or setgid (`04755`, `0o2775`; `01777` is only sticky).
SETID_OCTAL = r"(?<![\w.])0[oO]?[2-7][0-7]{3}(?!\w)"
# The named bits; `~S_ISUID` clears one.
SETID_BITS = r"(?<![\w~!.:])(?:\w{1,20}(?:\.|::)){0,2}S_IS[UG]ID(?!\w)"
# `chmod(path, 04755)`, `os.chmod(...)`, `fs.chmodSync(...)`, `fchmodat(...)`.
SETID_CALL = r"(?<!\w)[fl]?chmod(?:at|Sync)?[ \t]*\(" + ARGS + r"(?:" + SETID_OCTAL + r"|" + SETID_BITS + r")"

# A charset written as a string, and one held in a constant or a variable that says so.
CHARSET_NAME = (
    r"[\"'`](?i:utf[-_]?(?:8|16|32)|(?:us-)?ascii|latin|iso[-_]?(?:8859|2022)|cp[-_]?\d|ibm[-_]?\d|windows-\d|gbk|gb2312|gb18030"
    r"|big5|euc|shift|sjis|koi8|mac[-_]?roman|ucs|ebcdic|(?:raw_)?unicode|mbcs|idna|punycode)[\w:/.-]{0,30}[\"'`]"
)
CHARSET = (
    r"(?:"
    + CHARSET_NAME
    + r"|[\w$.]{0,40}(?:[eE]ncoding|ENCODING|[cC]harset|CHARSET|[uU][tT][fF]_?(?:8|16|32)(?:[BL]E)?|ASCII|ISO_8859_1|(?i:latin_?1))\b)"
)

# .NET: `Directory.Delete(d, true)`, `info.Delete(recursive: true)`; the text encodings by class (`Encoding.UTF8`, a `UTF8Encoding`).
_NET_TRUE = r"(?:recursive[ \t]*:[ \t]*|recursive[ \t]*=[ \t]*)?true\b"
DOTNET_TREE_DELETE = (
    r"\bDirectory\.Delete[ \t]*\("
    + ARGS
    + r",\s*"
    + _NET_TRUE
    + r"|\.Delete[ \t]*\([ \t]*"
    + _NET_TRUE
    + r"[ \t]*\)|\bFileSystem\.DeleteDirectory[ \t]*\("
)
DOTNET_BYTES_TEXT = r"(?:Encoding\.\w{1,20}|[eE]ncoding|[uU][tT][fF]_?8\w{0,12}|ASCII|Latin1|\b_?enc)(?:\([^()\n]{0,60}\))?\s{0,40}\.Get(?:Bytes|String|Chars)[ \t]*\("
