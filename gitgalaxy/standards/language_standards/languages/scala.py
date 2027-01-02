# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START

from .._shared_patterns import (
    _SCALA_NOT_BARE,
    CALLS_OUT_SCALA,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    SIZED_ARG,
    commented_keyword_statement,
)
from .java import (
    _JVM_BRIDGE_CALLS,
    _JVM_BYTES_TEXT,
    _JVM_COLLECTION,
    _JVM_LISTENER_CALLS,
    _JVM_RISK_CALLS,
    _JVM_SCIENTIFIC_LIBS,
    _JVM_SERIALIZATION,
    _JVM_SYNC_CALLS,
    _JVM_TELEMETRY,
    _JVM_TEST_SKIPS,
    _JVM_UNSAFE_CALLS,
)

# #12170: type arguments between a name and its `(` / `{` (`foldLeft[Int](`), nested one deep.
_SCALA_TYPE_ARGS = r"(?:\[(?:[^\[\]\n]|\[[^\[\]\n]{0,60}\]){1,80}\])?"

# #12190: Scalafix, Scalastyle, IDE and Sonar suppressions are comments, counted from the raw text; the other arms consume
# strings, chars and comments.
_SCALA_RAW_SUPPRESSIONS = (
    r"(?P<hit>(?://|/\*)[ \t]*+(?:scalafix[ \t]?:[ \t]?(?:off|ok)\b|scalastyle[ \t]?:[ \t]?(?:off|ignore)\b"
    r"|noinspection\b|NOSONAR\b))[^\n]*"
    r"|\"\"\"(?s:.*?)(?:\"\"\"|\Z)"
    r"|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])'|/\*(?s:.*?)(?:\*/|\Z)|//[^\n]*"
)

# `case Some(x) =>` / `case Left(e) if guard(e) =>` pattern clauses bind values rather than
# invoking calls (C3); guards after `if` keep their calls. Nested `class Foo(...)` declarations
# inside function bodies are declarations (C5), not calls.
_SCALA_CASE_PATTERN = re.compile(r"\bcase\b(?P<pat>(?:(?!\bif\b|=>)[^;{}\n]){1,240})(?=\s*=>|\s+if\b)")
_SCALA_CLASS_DECL = re.compile(r"\bclass[ \t]+(?P<pat>[^\W\d]\w*)")


# #3641: `.name {` or `.name[T] {`, which `calls_out` reads as a block-argument call unless it ends a TYPE: a
# `package a.b {` clause, a parent (`extends a.B {`, `with c.D {`, `derives`, a comma list) or a type ascription.
_SCALA_DOTTED_BRACE = re.compile(
    r"(?<=\.)(?P<pat>[^\W\d]\w*)(?=(?:\[(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){1,160}\])?[ \t]*(?P<brace>\{))"
)
_SCALA_PARENT_ARGS = re.compile(r"\([^()\n]{0,120}\)")
_SCALA_TYPE_LEAD = re.compile(r"(?:\b(?:package|extends|with|derives)\b[^={}()]*|(?<=[\w)\]]):[ \t]*)\Z")


def _scala_path_lead(text: str, end: int) -> str:
    """What precedes, on its line, the dotted path that ends at `text[:end]`, parent arguments dropped."""
    low = max(0, end - 200)
    head = text[max(low, text.rfind("\n", low, end) + 1) : end]
    cut = len(head)
    while cut and (head[cut - 1].isalnum() or head[cut - 1] in "_$."):
        cut -= 1
    return _SCALA_PARENT_ARGS.sub("", head[:cut])


def _blank_scala_type_braces(text: str) -> str:
    """`text` with the last segment of every dotted type name before a `{` blanked, at the same length."""
    out = list(text)
    for m in _SCALA_DOTTED_BRACE.finditer(text):
        start = m.start("pat")
        if _SCALA_TYPE_LEAD.search(_scala_path_lead(text, start)):
            out[start : m.end("pat")] = " " * (m.end("pat") - start)
    return "".join(out)


# #10126: `xs.` ending a line, with the member on a later one.
_SCALA_TRAILING_DOT = re.compile(r"(?<!\.)\.(?P<gap>[ \t\r]*\n\s*)(?=[^\W\d])")


def _join_scala_trailing_dots(text: str) -> str:
    """`text` with each line-ending `.` moved down to touch its member, so the dotted rules read it.

    The length and the line breaks are unchanged, and the qualifier reader skips the gap the dot leaves. A type or
    parent path and `new a.` / `B` stay split: joined, `a` would read as the constructed type.
    """
    out = list(text)
    for m in _SCALA_TRAILING_DOT.finditer(text):
        lead = _scala_path_lead(text, m.start())
        if not (_SCALA_TYPE_LEAD.search(lead) or _SCALA_AFTER_NEW.search(lead)):
            out[m.start() : m.end()] = m.group("gap") + "."
    return "".join(out)


# #10126: a receiver-less `name {` / `name[T] {` is a call only where an expression may start.
_SCALA_BARE_BRACE = re.compile(
    r"(?<![.@$`'#\w])(?P<pat>[^\W\d]\w*)(?=(?:\[(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){1,160}\])?[ \t]*(?P<brace>\{))"
)
_SCALA_OPENS = re.compile(r"(?:[{;(=]|=>|<-|(?<![.\w])(?:else|then|yield|do|try|finally|return))\Z")
# `.match` only; the possessive blanks are exact (#3641)
_SCALA_HEAD_CLOSED = re.compile(r"[ \t]*+(?:\}[ \t]*+)?(?:else[ \t]+)?(?:if|while|for)\b.*\)\Z")
_SCALA_TEMPLATE_COLON = re.compile(r"\b(?:class|object|trait|enum|given|package)\b[^=]*:\Z")  # Scala 3 body
_SCALA_UNFINISHED = re.compile(r"(?:[,:.&|+\-*/<>!^%~?#@\[]|(?<![.\w])(?:extends|with|derives|new))\Z")
_SCALA_TYPE_ALIAS = re.compile(r"\btype[ \t]+[^\W\d]")
_SCALA_AFTER_NEW = re.compile(r"(?<![.\w])new\s*\Z")
# #10126: an infix call `xs map {` / `lock synchronized {`: an operand ends the head and a space separates it from the name.
_SCALA_OPERAND_END = re.compile(
    r"(?:[)\]}\"'`]|(?<=\.)[\w$]+|(?<![.\w])(?!(?:"
    + _SCALA_NOT_BARE
    + r"|inline|opaque|open|transparent|end)\b)[\w$]+)\Z"
)


def _scala_expression_starts(text: str, start: int) -> bool:
    """Whether the name at `text[start:]` begins an expression, judged by its line or the code line above."""
    low = max(0, start - 200)
    newline = text.rfind("\n", low, start)
    head = text[max(low, newline + 1) : start].rstrip()
    if _SCALA_AFTER_NEW.search(head):
        return True  # `new Foo {`: the constructor call `calls_out` already reads
    if head:
        if _SCALA_TYPE_ALIAS.search(head):
            return False
        if _SCALA_OPENS.search(head) or _SCALA_HEAD_CLOSED.match(head):
            return True
        return text[start - 1] in " \t" and bool(_SCALA_OPERAND_END.search(head[-80:]))
    end = newline + 1
    while end and text[end - 1].isspace():
        end -= 1
    if not end:
        return True
    line_start = text.rfind("\n", 0, end) + 1
    above = text[line_start:end]
    if _SCALA_AFTER_NEW.search(above[-80:]):
        return True
    if _SCALA_OPENS.search(above[-80:]) or _SCALA_TEMPLATE_COLON.search(above[-200:]):
        return not _SCALA_TYPE_ALIAS.search(above[-200:])
    if _SCALA_HEAD_CLOSED.match(above[:200]):
        return True
    # A finished line above: a deeper-indented name still continues it (a leading infix `should {`).
    indent = len(above) - len(above.lstrip())
    return not _SCALA_UNFINISHED.search(above[-80:]) and start - newline - 1 <= indent


def _blank_scala_bare_non_calls(text: str) -> str:
    """`text` with the `{` of each receiver-less `name {` outside expression position replaced by `;`.

    The brace, never the name: blanking `match` in `log match {` would leave `log {`, a false call.
    """
    out = list(text)
    for m in _SCALA_BARE_BRACE.finditer(text):
        if not _scala_expression_starts(text, m.start("pat")):
            out[m.start("brace")] = ";"
    return "".join(out)


# #10126: a Scala 3 colon argument, `xs.foreach:` / `xs.map: x =>` with the body on the deeper lines below. A line
# ending in `:` also opens a template body or splits a type from its name, so each one is judged before it is a call.
_SCALA_LAMBDA_PARAMS = r"(?:[^\W\d]\w*|\((?:[^()\n]|\([^()\n]{0,80}\)){0,200}\))"
_SCALA_COLON_ARG = re.compile(
    r"(?<![@$`'#\w])(?P<pat>[^\W\d]\w*)(?<!_)(?:\[(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){1,160}\])?:"
    r"(?=(?P<lam>[ \t]+(?:implicit[ \t]+)?" + _SCALA_LAMBDA_PARAMS + r"[ \t]*\??=>)?[ \t\r]*$)",
    re.M,
)
_SCALA_BRACKET = re.compile(r"[()\[\]{}]")
# A template or type head with no `=` after it: `object A extends p.B:`, `given p.Ord[Int]:`, `package a.b:`.
# Searched only past the line's last bare `=`: a `.*` tail on the pattern would rescan the line from every keyword.
_SCALA_TEMPLATE_HEAD = re.compile(r"(?<![.\w])(?:package|class|object|trait|enum|given|type|extends|with|derives)\b")
_SCALA_BARE_EQUALS = re.compile(r"=(?!>)")
_SCALA_LIST_OPEN = re.compile(r"(?:,|(?<![.\w])(?:extends|with|derives))\Z")
# `.match` only, possessive is exact (#3641)
_SCALA_LIST_ITEM = re.compile(r"[ \t]*+(?:\)[ \t]*+)?,")  # `, p.C:` / `), p.C:`
_SCALA_NOT_COLON_NAMES = frozenset(_SCALA_NOT_BARE.split("|")) | {"self"}


def _open_scala_colon_args(text: str) -> str:
    """`text` with the `:` of each colon argument turned into `{`, so the block-argument rules read it.

    A receiver-less name takes the block form only: `self: Base =>` (a self type) is spelled like a lambda head.
    """
    out = list(text)
    opens: list[str] = []
    seen = 0
    for m in _SCALA_COLON_ARG.finditer(text):
        start = m.start("pat")
        for bracket in _SCALA_BRACKET.finditer(text, seen, start):
            if bracket.group() in "([{":
                opens.append(bracket.group())
            elif opens:
                opens.pop()
        seen = start
        if opens and opens[-1] != "{":
            continue  # a parameter list or a parenthesized ascription
        # At most one match per line (the `:` ends it), so reading the whole line stays linear.
        line_start = text.rfind("\n", 0, start) + 1
        head = text[line_start:start]
        if text[start - 1 : start] != ".":
            lead = head.rstrip()
            if m.group("lam") or m.group("pat") in _SCALA_NOT_COLON_NAMES or (lead and not lead.endswith(("=", "=>"))):
                continue
        decl = _SCALA_PARENT_ARGS.sub("", head)
        after = 0
        for equals in _SCALA_BARE_EQUALS.finditer(decl):
            after = equals.end()
        if _SCALA_LIST_ITEM.match(head) or _SCALA_TEMPLATE_HEAD.search(decl, after):
            continue
        end = line_start
        while end and text[end - 1].isspace():
            end -= 1
        if _SCALA_LIST_OPEN.search(text[max(0, end - 20) : end]):
            continue  # the next parent of a list: `extends A,` / `p.B:`
        eol = text.find("\n", m.end())
        if eol < 0:
            continue
        below = eol + 1
        while below < len(text) and text[below].isspace():
            below += 1
        line = text[line_start:eol]
        if below < len(text) and below - text.rfind("\n", 0, below) - 1 > len(line) - len(line.lstrip()):
            out[m.end() - 1] = "{"
    return "".join(out)


# #10126: `name` / `name[T]` with its `{` on the next line. The language takes ONE newline before an argument block
# (SLS 1.2, "Newline Characters"); a blank line ends the statement. A declaration may be written the same way.
_SCALA_NEXT_LINE_BRACE = re.compile(
    r"(?<![@$`'#\w])(?P<pat>[^\W\d]\w*)(?:\[(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){1,160}\])?"
    r"(?P<gap>[ \t\r]*\n[ \t]*)\{"
)
_SCALA_DECL_HEAD = re.compile(r"(?<![.\w])(?:def|import|export)\b")
_SCALA_LINE_OPEN = re.compile(r"(?:[,:]|(?<![.\w])(?:extends|with|derives))\Z")


def _join_scala_next_line_braces(text: str) -> str:
    """`text` with a next-line `{` pulled up to its name (swapped with the newline), unless a declaration owns it."""
    out = list(text)
    for m in _SCALA_NEXT_LINE_BRACE.finditer(text):
        start = m.start("pat")
        # At most one match per line (the name ends it), so reading the whole line stays linear.
        line_start = text.rfind("\n", 0, start) + 1
        decl = _SCALA_PARENT_ARGS.sub("", text[line_start:start])
        after = 0
        for equals in _SCALA_BARE_EQUALS.finditer(decl):
            after = equals.end()
        if (
            m.group("pat") == "_"  # `f _`: eta expansion, not a name
            or _SCALA_TEMPLATE_HEAD.search(decl, after)
            or _SCALA_DECL_HEAD.search(decl, after)
            or _SCALA_TYPE_ALIAS.search(decl)
            or _SCALA_LIST_ITEM.match(decl)
        ):
            continue
        end = line_start
        while end and text[end - 1].isspace():
            end -= 1
        if _SCALA_LINE_OPEN.search(text[max(0, end - 20) : end]):
            continue  # a parent or a return type carried over from the line above
        out[m.start("gap") : m.end()] = "{" + m.group("gap")
    return "".join(out)


def _blank_scala_patterns(text: str) -> str:
    def _blank(m: "re.Match[str]") -> str:
        raw = m.group(0)
        lo, hi = m.start("pat") - m.start(), m.end("pat") - m.start()
        return raw[:lo] + " " * (hi - lo) + raw[hi:]

    text = _SCALA_CLASS_DECL.sub(_blank, _SCALA_CASE_PATTERN.sub(_blank, text))
    text = _open_scala_colon_args(_join_scala_trailing_dots(text))
    return _blank_scala_bare_non_calls(_blank_scala_type_braces(_join_scala_next_line_braces(text)))


DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_SCALA_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "Scala 3 (Dotty / Braceless Syntax / Contextual Abstractions)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard sources, worksheet files (.sc), and pure-Scala build tool configurations (.sbt).
    "extensions": [".scala", ".sc", ".sbt", ".kojo"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Scala build definitions are typically handled by .sbt extensions rather than extensionless files.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, build files, and Play framework configurations to anchor the ecosystem.
    "discriminators": [
        ".scala",
        "build.sbt",
        "application.conf",
        "Dependencies.scala",
        "project/build.properties",
        "project/plugins.sbt",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for Scala scripting and the Ammonite REPL.
    "shebangs": ["scala", "amm", "scala-cli"],
    # UPGRADED: Maps to Family 2 (Nested C)
    # Rationale: Scala explicitly supports nested multi-line comments (/* /* */ */),
    # requiring depth-aware stripping to prevent premature termination.
    "lexical_family": "recursive_block",
    # #3600: an import path is never a string literal here, so a `"""` block (a raw
    # string / text block -- test fixtures full of example source) is blanked before
    # `_dependency_capture` runs. Lazy with a fixed terminator: linear per block.
    "import_capture_blank": r'"""[\s\S]*?"""',
    # #10717: an `import` inside a one-line string or char literal is text (`"""` blocks are blanked above). Escapes are
    # read and a literal ends at its line, so a stray quote costs at most that line.
    # #10715: `open` consumes an unclosed quote, so it is read once, not once from every later quote. It hides
    # nothing (galaxyscope._literal_text_test).
    "import_skip_literal_spans": (
        r"\"(?:[^\"\\\n]|\\.)*+\"|'(?:\\(?:u[0-9a-fA-F]{4}|[^\n])|[^'\\\n])'"
        r"|(?P<open>\"(?:[^\"\\\n]|\\.)*+)"
    ),
    # #3595: a Scala import names a declaration by PACKAGE and NAME -- one file declares
    # many classes (circe's Error.scala holds DecodingFailure), an object member is its
    # object's file, and a wildcard of a package object (`io.circe.syntax._`) is that
    # package's package.scala. See network_risk_sensor.py.
    "imports_may_name_member": True,
    "imports_may_name_declaration": True,
    "import_path_mirrors_module_path": True,
    "package_object_file": "package.scala",
    # #10715: the file's `package` clause, so an import resolves where no directory mirrors the package. Column 0 and
    # never a `package object`; a file with several clauses (chained `package a` / `package b`) records none.
    "package_header_capture": re.compile(r"^package[ \t]+(?!object\b)([\w.`]{1,300})", re.M),
    # #4128: an import names a Scala or Java declaration -- never a resource file
    # (a .json under resources/ mirrors the package path just as well).
    "import_target_langs": ("scala", "java"),
    # #4128: the quote of a backquoted name in an import path, dropped from the token.
    "import_name_quote": "`",
    # #11127: `d.save()` / `this.db.users.save()` link by the receiver's declared class (core/receiver_types.py)
    "calls_out_receiver_types": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            "panics_and_aborts": "outside_literals+imported_ending_call",  # #12185
            "args": "outside_literals",  # #9784
            # #11125: a plain `=` directly inside `(` names an argument, over any number of lines
            "state_mutation": "outside_literals+named_argument",
        },
        # Epic #3264 / ledger: `@Name(` is an annotation (C1); `f[T](...)` and `new pkg.T[A]` are calls
        "calls_out": CALLS_OUT_SCALA,
        "_calls_out_rewrite": _blank_scala_patterns,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "case",
                "val",
                "var",
                "else",
                "yield",
                "implicit",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: decisions that split flow. Includes Scala 3 if-then and match-case.
        "branch": re.compile(
            r"\b(if|else|match|case|for|while|do|yield)\b",
            re.I,
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments). Captures parameters in method signatures and lambdas.
        # RULE 11 FIX (epic #813/#825): the generic-parameter step-over was the flat
        # `\[[^\]]*\]`, truncating at the FIRST `]` and breaking any nested generic bound
        # (`def foo[T <: Comparable[T]](x: T): T = {`, a realistic bounded generic method --
        # the square-bracket variant of the same Rule-11 bug class already fixed for
        # java/typescript/python/rust/csharp/kotlin/swift).
        # IDENTIFIER-GRAMMAR FIX (epic #813/#825): the name step-over required a plain
        # `[a-zA-Z_]\w*`, so any backtick-quoted arbitrary identifier (Scala's escape hatch for
        # reserved-word/space-containing method names, e.g. `` def `must not fail`(x: Int): Int
        # = x ``, a realistic idiom for Java-interop/reserved-word names) never matched at all
        # (doc's Rule 16 shape). Added as an alternative, not a widened class, so it can't loosen
        # the plain-identifier path.
        # #1209: parameter-list span wrapped in its own capture group in
        # all three alternatives (was only reachable via group(0), the
        # whole match including the "def"/name prefix, or for arrow
        # functions the trailing "=>") so detector.py's counter isolates
        # just the real parameter text -- the whole-match fallback
        # overcounted every zero/one-arg signature by +1 the same way
        # Python's did (#1199), including the bare single-identifier
        # arrow form (`x => ...`, always exactly 1 arg). Name group added
        # to the first alternative too, purely so existing extraction
        # tests keep passing.
        "args": re.compile(
            r"\bdef\s+(`[^`\n]{1,200}`|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?\s*(\((?:[^()]|\([^()]*\))*\))|(\((?:[^()]|\([^()]*\))*\))[ \t]*=>|\b(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)[ \t]*=>"
        ),
        # 3. structural_boundaries (Structural Keywords). Structural boundaries. EXCLUDES access modifiers and val/var.
        "structural_boundaries": re.compile(
            r"\b(lazy|type|opaque|class|trait|object|enum|extension|import|export|return|extends|with|derives|new|given|using|then|try|catch|finally|throw)\b"
        ),
        # 4. func_start: Executable Logic Anchors. Anchors executable logic. EXCLUDES structural headers.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL MODIFIER SHIELD (SCALA) ]
            # Scala 3 developers frequently stack modifiers (inline, transparent)
            # and annotations across multiple lines before the `def` keyword.
            # FIX: Upgraded horizontal spaces `[ \t]+` to vertical spaces `[ \t\n]+`
            # across the attribute stepper and modifier capture, explicitly allowing
            # the engine to wrap lines without triggering ReDoS.
            # =====================================================================
            # IDENTIFIER-GRAMMAR FIX (epic #813/#825): same backtick-identifier gap as `args`
            # above (doc's Rule 16) -- added as an alternative capture group, not a widened
            # class. detector.py already resolves the fired group via `match.lastindex` for
            # exactly this kind of multi-alternative name capture (see java's `(init)|
            # (constructor)` groups), so no downstream change is needed.
            # QUALIFIED-ACCESS FIX (#1266): `private`/`protected` accept an optional
            # bracketed scope qualifier (`private[kafka]`, `private[this]`,
            # `protected[network]`) -- a mainstream Scala idiom for package-/
            # instance-private members, not a rare one (confirmed: every missing
            # function found investigating #1266's scala recall gap on a real Kafka
            # corpus file used this form). Without it, the bare `private`/`protected`
            # alternative consumed nothing (no trailing whitespace immediately
            # follows before the `[`), so the whole match failed to reach `def` at
            # all -- not a partial/wrong match, a total miss.
            r"^[ \t]*(?:@[\w.]+(?:\((?:[^()]|\([^()]*\))*\))?[ \t\n]*){0,5}"
            r"(?:(?:override|private(?:\[[\w.]+\])?|protected(?:\[[\w.]+\])?|final|implicit|inline|transparent|open|lazy)[ \t\n]+){0,3}"
            r"def[ \t\n]+(?:`([^`\n]{1,200})`|([" + ID_START + r"][" + ID_CONTINUE + r"]*))(?=[ \t\n]*[\[(:=]|$)",
            re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Defines structural entities and OO boundaries.
        # BUG FIX (#1295 polish pass): the modifier alternation was missing
        # private(?:[scope])?/protected(?:[scope])? -- func_start right above already handles
        # these correctly, class_start just never got the same list. Real recall gap, confirmed
        # via kafka's `private class LogRecoveryThreadFactory`, `private[kafka] abstract class
        # Acceptor`, `private[network] case class DelayedCloseSocket`.
        "class_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\((?:[^()]|\([^()]*\))*\))?[ \t\n]*){0,5}"
            r"(?:(?:sealed|abstract|final|case|open|opaque|transparent|private(?:\[[\w.]+\])?|protected(?:\[[\w.]+\])?)[ \t\n]+){0,3}"
            r"(?:class|trait|object|enum)\s+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?=[ \t]*[\[({]|\s+extends|\n|$)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards): monadic error handling (Option/Try) and assertions.
        # C1: constructors/types/sealed/| Null invisible. Try kept: guarded-region opener (immutability_locks dual pre-exists — doc-noted).
        # #12170: the guarded region's opener and handler, a fallback (`getOrElse`, `orElse`, `recover`), `NonFatal`, checked
        # arithmetic and an installed handler (java's arms).
        "safety": re.compile(
            r"\b(require|assert|assume)\b|\bTry\s*[({]"
            r"|(?<![.\w])(?:try|catch)(?=[ \t\r\n]{0,40}[{:]|[ \t]+[\w(\"])|\.(?:getOrElse|orElse|recover(?:With)?)[ \t]*"
            + _SCALA_TYPE_ARGS
            + r"[ \t]*[({]"
            r"|\bNonFatal[ \t]*\(|\bMath\.\w{2,12}Exact[ \t]*\(|\.[ \t]*set(?:Default)?UncaughtExceptionHandler[ \t]*[({]"
        ),
        # 7. safety_bypasses (Unsafe Constructs: null, Any, asInstanceOf, .get, .nn, refutable val, empty catch, suppressions)
        # #12190: a null comparison (== null, eq null, case null) is the guard, `isInstanceOf` is a checked type test,
        # and `.get(key)` is a lookup: only the argument-less `.get` forces a value.
        "safety_bypasses": re.compile(
            r"\bcatch\s*\{\s*case\s+[^={}\n]{1,120}=>\s*(?:\(\)\s*)?\}"
            r"|(?<![=!]=)(?<![=!]= )(?<!\beq )(?<!\bne )(?<!\bcase )\bnull\b(?![ \t]*[=!]=)"
            r"|\b(?:asInstanceOf|Any|AnyRef|unsafeNulls)\b|\.get\b(?!Class)(?![ \t]*(?:\[|\((?![ \t]*\))))"
            r"|(?<=[\w)\]])\.nn\b(?![ \t]*[\(=])(?!\.[_{*])"
            r"|\bval[ \t]+(?:Some|Right|Left|Success|Failure)[ \t]*\("
            r"|@unchecked\b|@(?:(?:scala\.)?annotation\.)?nowarn\b|@(?:\w{1,60}\.){0,8}Suppress(?:Warnings|Lint|FBWarnings)\b"
            r"|\.setAccessible\s*\(\s*true\b|\bIOUtils\.closeQuietly[ \t]*\(|\bignoring[ \t]*\([ \t]*classOf\b"
            r"|" + _JVM_UNSAFE_CALLS
        ),
        # 8. danger: High-Risk Execution. Process killers and catastrophic exit commands.
        # #2878 contract C1b: the parenthesised getRuntime() spelling and sys.process join.
        "high_risk_execution": re.compile(
            # #12170: `sys.exit` is the call, not a name passed on; java's arms, with scala's paren-less `getRuntime`
            r"\bsys\.exit[ \t]*\(|\bsys\.process\b|\bRuntime\.getRuntime\.(?:exec|halt|exit|load|loadLibrary)\b"
            r"|\bnew[ \t]+(?:java\.lang\.)?ProcessBuilder\b|\bnew[ \t]+(?:java\.net\.)?URLClassLoader\b"
            r"|\b\w{0,20}[tT]ool[bB]ox\.eval[ \t]*\(|"
            + _JVM_RISK_CALLS
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            + r"|\.deleteRecursively\b(?![ \t]*\()|\bos\.remove\.all[ \t]*\("
        ),
        # 9. io: I/O & Network Boundaries. Filesystem, Network, and Http Clients (Includes CERN triggers).
        # #9332 contract: a call or constructor that moves data to or from a file, stream or connection. A bare type or
        # package name (`java.io.File` in a signature, `ByteBuffer`, an akka `Source` stage, `SocketServerConfigs`) is not I/O.
        "io": re.compile(
            r"\b(?:Source\.from\w+|StdIn\.\w+|Files\.\w+|Http\s*\(|sttp|WSClient|HTLoad|HTGet|ENQUIRE|HttpURLConnection)"
            r"|\bnew\s+(?:java\.io\.|java\.net\.)?(?:File(?:Reader|Writer|InputStream|OutputStream)|RandomAccessFile"
            r"|Socket|ServerSocket|URL)\b"
            r"|\.(?:listFiles|openStream|openConnection)\b|\breadLine\s*\("
            # #12170: an HTTP client's send, a SQL statement sent, a database connection, a file or socket channel's transfer
            r"|(?:[hH]ttp|\b)[cC]lient\.send(?:Async)?[ \t]*\(|\.execute(?:Query|Update|Batch|LargeUpdate)[ \t]*\("
            r"|\bDriverManager\.getConnection[ \t]*\(|(?:[fF]ile|[sS]ocket)[cC]hannel\w{0,10}\.(?:map|read|write|transferTo|transferFrom)[ \t]*\("
            r"|\.(?:readAllBytes|getInputStream|getOutputStream)\b"
        ),
        # 10. api (Public / Exported Surface). Implicit public visibility and Scala 3 @main entry points.
        "api": re.compile(
            r"\b(export)\b|@(?:main|GetMapping|PostMapping|Endpoint|Path)\b|^[ \t]*(?:override\s+|inline\s+|transparent[ \t]+)?def\s+[^_]["
            + ID_CONTINUE
            + r"]+",
            re.M,
        ),
        # 11. flux: State Mutation. State mutation (var and mutable collection updates).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `var x = v` declares and `mutable`/`Atomic*` name mutable state (corollaries
            # 1 and 2). `=>` (case / lambda) and `==` are excluded; a trailing-comma line
            # is a named argument.
            r"(?:^|[;{}])[ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\([^()\n]{0,80}\))*"
            r"[ \t]*(?:\+\+|--|[-+*/%&|^]|<<|>>>?)?=(?![=>])(?![^\n(]{0,300},[ \t]*$)"
            # #11125: a plain `=` after `=>`, `else`, `then`, `do` or a closing paren (`case x => last = x`). A lowercase
            # target keeps a function type's default (`Int => Int = identity`) out.
            r"|(?:=>|\)|\b(?:else|then|do)\b)[ \t]*[a-z_]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\([^()\n]{0,80}\))*[ \t]*=(?![=>])(?![^\n(]{0,300},[ \t]*$)"
            # #11125: a compound assignment is a write wherever it stands (`=> buf += x`); a named argument is only `=`.
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--|[-+*/%&|^])=(?![=>])"
            r"|\.(?:update|append|addOne|addAll|prepend|remove|clear|put|getAndSet|compareAndSet|incrementAndGet"
            r"|decrementAndGet|set|subtractOne|enqueue|dequeue|push|pop|sortInPlace|filterInPlace|mapInPlace)\s*\("
            # #12170: a buffer's typed write and a reflective field write
            r"|\.put(?:Int|Long|Short|Char|Float|Double)[ \t]*\(|[fF]ield\w{0,10}\.set(?:Int|Long|Short|Char|Float|Double|Byte|Boolean)[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural code or logic trails.
        # #7207: a statement's shape (`;{}`, `(...)`, an assignment, `val x: Type`, `def f: Type`, a bare
        # `class|object|trait Name [extends ...]`, `println "..."`, a dotted `import a.b._`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "def|val|var|class|object|trait|if|match|println|import",
                extra=r"(?:(?<=val)|(?<=var))[ \t]+\w+[ \t]*:[ \t]*[A-Z][\w\[\], .]{0,100}[ \t]*(?m:$)"
                r"|(?<=def)[ \t]+\w+[ \t]*(?:\[[^\n\]]{0,100}\])?[ \t]*:[ \t]*[A-Z][\w\[\], .]{0,100}[ \t]*(?m:$)"
                r"|(?:(?<=class)|(?<=object)|(?<=trait))[ \t]+[A-Z]\w*(?:[ \t]+(?:extends|with)\b[^\n]{0,200})?[ \t]*(?m:$)"
                r'|(?<=println)[ \t]+"'
                r"|(?<=import)[ \t]+\w+(?:\.[\w_{}, ]+)+[ \t]*(?m:$)",
            )
        ),
        # 13. doc: Structured Documentation. Scaladoc documentation (/**) and annotations.
        # BUG FIX #2672: pair `/**` with its closing `*/` into one bounded
        # (0,15000 chars) non-greedy span so a Scaladoc block counts once,
        # not once per tag inside it (the #2658 shape). Bare tags stay last
        # so a tag outside any doc block still counts.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|@param|@return|@tparam|@throws|@see|@note"
        ),
        # 14. test: Testing & Assertions. ScalaTest, MUnit, and standard expect/verify markers.
        # BUG FIX: `test\s*\(` ends on `(` (non-word), so the shared
        # trailing \b could never fire. Never matched.
        "test": re.compile(
            r"\b(?:it\s+should|assertEquals|assertThrows|AnyFunSuite|WordSpec|munit|weaver)\b"
            r"|\btest\s*\(|\b(?:must|expect|assert)\s*[\(\{]"
            # #12170: ScalaTest's other cases, fixtures, checks and matchers, JUnit's annotation, and Mockito's doubles
            r"|(?<![\w.])(?:describe|it)[ \t]*\([ \t]*\"|\bdef[ \t]+(?:before|after)(?:Each|All|Test)\b|(?<![\w.])(?:assertResult|intercept|assertTypeError|assertDoesNotCompile|assertCompiles)[ \t]*[\[({]"
            r"|[\w)\]\"][ \t]+(?:should|must)(?:Be|NotBe|Equal|NotEqual|Not)?[ \t]+(?:be|equal|not|have|contain|include|startWith|endWith|matchPattern|===|\w+[ \t]+in\b)(?!\w)"
            r"|[\w)\]][ \t]+(?:should|must)(?:Be|NotBe|Equal|NotEqual)\b|@Test\b|\bmock\[|\bMockito\.|(?<![\w.])verify[ \t]*\("
            r"|\bAny(?:Flat|Word|FreeSpec|Feature|Prop|Free|Fun)(?:Spec|Suite)?\b|(?<![\w.])(?<!def )fail[ \t]*\([ \t]*[\"s)]"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Effect systems and Actor paradigms (ZIO, Cats Effect, Akka).
        "concurrency": re.compile(
            # #12170: the construct called or constructed (`Future { .. }`, `Promise[T]()`, `ZIO.fork`), not its type name
            # (`type Lookup = Future[Account]`); java's hand-off, scheduling and thread calls.
            r"(?<![\w$])(?:Future|Promise|Await|Actor|Behaviors?|ZIO|UIO|Task|RIO|cats\.effect\.IO|Fiber|FiberRef|Ref|Deferred|Semaphore)(?!\w)(?=[ \t]{0,4}"
            + _SCALA_TYPE_ARGS
            + r"(?:[ \t]{0,4}[({]|\.\w))"
            r"|\.[ \t]*(?:execute|submit)[ \t]*\((?![ \t]*[\")])|\.[ \t]*(?:invokeAll|invokeAny|schedule|scheduleOnce|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]*\("
            r"|\bCompletableFuture\.(?:runAsync|supplyAsync|allOf|anyOf)\b|\bThread\.(?:ofVirtual|ofPlatform|startVirtualThread)\b"
            r"|\bnew[ \t]+(?:java\.lang\.)?Thread[ \t]*[({]|(?:\bt|[tT]hread)\.(?:start|join)[ \t]*\([ \t]*\)"
        ),
        # 16. ui_framework: UI / View Components. Scala.js DOM and XML literals (Includes TBL triggers).
        "ui_framework": re.compile(
            r"\b(dom\.|Laminar|Tyrian|HtmlElement|Document|Node|SGML|HyperLink|scala\.xml|Elem|XML|WorldWideWeb|BrowserView)\b"
            # #12170: Swing: a component built, a dialog shown, a container filled
            r"|\bnew[ \t]+(?:javax\.swing\.)?J[A-Z]\w{2,20}[ \t]*(?:\(|$)|\bJOptionPane\.show\w{1,20}[ \t]*\(|\bSwingUtilities\.\w{1,20}[ \t]*[({]"
            r"|\.(?:setLayout|setContentPane)[ \t]*\(",
            re.M,
        ),
        # 17. closures: Closures / Anonymous Functions. Anonymous function fat-arrows and underscores.
        # #9332: one match per LINE that holds an anonymous-function arrow. Not counted: a `case ... =>` match arm (a line that
        # starts with `case`; `{ case x =>` after a call is a pattern-matching function literal and still counts), the arrow
        # of a function TYPE in a `def` header or a `name: A => B` parameter line, and `_` outside an argument slot.
        "closures": re.compile(
            r"(?m:^(?![ \t]*case\b)(?![ \t]*(?:(?:override|private|protected|final|implicit)[ \t]+)*(?:def\b[^=\n]*|type\b[^\n]*)=>)"
            r"(?![ \t]*\w+[ \t]*:[^=\n]*=>)[^\n]*?=>)"
            r"|(?m:^(?![ \t]*case\b)[^\n]*?(?<![\w.])_(?=\.\w|[ \t]+[-+*/%<>][ \t]|[ \t]*[,)]))"
        ),
        # 18. globals: Global / Shared State. Singletons (objects) and JVM environment bindings.
        "globals": re.compile(
            r"\b(object\s+["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|sys\.env|sys\.props|System\.getProperty|scala\.util\.Properties)\b"
        ),
        # 19. decorators: Decorators / Annotations. Method and class annotations.
        "decorators": re.compile(r"@[" + ID_START + r"][" + ID_CONTINUE + r"]*(?:\([^)]*\))?"),
        # 20. generics: Generics / Type Parameters. Type parameterization and HKT constraints.
        "generics": re.compile(r"\[\s*[+-]?[A-Z][^\]]*\]|\bF\[_\]|<:|>:|\[[ \t]*_\s*\]"),
        # 21. comprehensions: Iterators / Comprehensions. For-comprehensions and monadic chains.
        "comprehensions": re.compile(
            r"\bfor\s*(?:\{[^}]*\}|\([^)]*\))\s*yield\b|\.(?:map|flatMap|filter|withFilter|foldLeft|reduce|collect"
            # #12170: the siblings, each with optional type arguments
            r"|foreach|exists|forall|find|groupBy|groupMap|fold|foldRight|reduceLeft|reduceRight|reduceOption|scanLeft|filterNot|partition"
            r"|collectFirst|takeWhile|dropWhile)" + _SCALA_TYPE_ARGS + r"\s*[\(\{]"
        ),
        # 22. scientific: Numerical / Compute Libraries. Math library and linear algebra wrappers.
        "scientific": re.compile(
            # #12170 (rulings 2026-12-28): the math object's members but the ruled-out utilities, random numbers, the exact number
            # types java counts, and java's numeric libraries
            r"(?<![\w$])(?<!\w\.)(?:scala\.math|java\.lang\.Math|math|Math|StrictMath)"
            r"\.(?!(?:abs|absExact|round|rint|min|max|floor|ceil|Ordering|Ordered|PartialOrdering|PartiallyOrdered|Equiv)\b)[A-Za-z_]"
            r"|\b(?:breeze\.|spire\.|algebird|DenseMatrix|DenseVector)\b"
            r"|\bRandom\.\w|\bnew[ \t]+(?:scala\.util\.|java\.util\.)?Random\b|(?<![\w.])Big(?:Decimal|Int)(?:[ \t]*\(|\.\w)|"
            + _JVM_SCIENTIFIC_LIBS
        ),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Contextual abstractions and implicit resolution.
        "reflection_metaprogramming": re.compile(
            # #12170: `inline` generates code on a `def`, an `if` or a `match`, not on a `val`; an import of scala.reflect is import's
            r"\b(implicit|given|using|inline(?=[ \t]+(?:def|given|if|match|transparent)\b|[ \t]+[\w.]+[ \t]+match\b)|extension|TypeTag|ClassTag|(?<!import )scala\.reflect|Typeable|Dynamic|summon|derives)\b"
            # a quote, a splice outside a string, a runtime mirror's calls, and java's lookup and invoke calls
            r"|[=(,{>][ \t]*'\{|(?<![\w\"$])\$\{|\.[ \t]*reflect(?:Field|Method|Class|Constructor|Module)?[ \t]*\(|\bClass\.forName\b"
            r"|\.[ \t]*(?:getDeclared(?:Methods?|Fields?|Constructors?|Annotations?|Classes)|getMethods?|getFields?|getConstructors?|setAccessible|invoke|loadClass)[ \t]*\("
            r"|\bgetClass\b(?=[ \t]*(?:\(\))?\.)|\bProxy\.newProxyInstance[ \t]*\("
        ),
        # 24. import (Dependency Inclusions)
        # #2875 contract C2: one statement is one hit -- the old class included `\s`, so
        # a block of eight import lines (and the def after them) was ONE match.
        "import": re.compile(r"(?:^|[;{])[ \t]*(?:import|export)[ \t]+[\w.*]+(?:[ \t]*\{[^{}\n]*\})?", re.M),
        # #10715: top-level names that are no function or class unit: `val`, `var`, `type`, `given`, a Scala 3 `enum`
        # and a one-line `extension` method. Column 0 only (a member is indented); `private` / `protected` are not
        # importable, and a pattern (`val Foo(a) = x`) declares no `Foo`.
        "_declaration_capture": re.compile(
            r"^(?:@[\w.]{1,120}(?:\([^)\n]{0,200}\))?[ \t]+"
            r"|(?:implicit|lazy|final|inline|transparent|opaque|erased)[ \t]+){0,6}"
            r"(?:va[lr](?![ \t]+[\w$]{1,128}[ \t]*\()|type|given|enum|extension[ \t]*(?:\[[^\]\n]{0,100}\][ \t]*)?\([^()\n]{0,200}\)[ \t]+def)[ \t]+"
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]{0,127})"
            r"(?=[ \t]*(?:[:=({\[]|<:|>:|extends\b|derives\b|$))",
            re.M,
        ),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (SCALA) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Anchored to the start of the line `^[ \t]*`. Scala
            # developers frequently scope imports locally inside methods, classes,
            # or traits to prevent namespace pollution. The anchored regex missed
            # all of these local dependencies.
            #
            # THE FIX: Stripped the `^` anchor and rely on the `\b` word boundary.
            #
            # [ THE BLOCK DESTRUCTURING SHIELD ]
            # Scala relies heavily on bracketed block imports: `import java.util.{List, Map}`.
            # A trailing `{...}` block is captured as its own alternative below so its content
            # (which may span multiple lines and contain `=>` renames) is swallowed whole. The
            # downstream parser (galaxyscope.py) flattens this string and splits on commas/
            # brackets to extract the individual modules.
            #
            # BUG FIX (epic #813/#825): the previous capture, `[\w.{}\s,]+`, was a single flat
            # character class with no statement boundary at all -- since `\s` matches newlines,
            # it kept consuming across subsequent, unrelated lines (including a SECOND import
            # statement) until it happened to hit some character outside the class. Confirmed on
            # a realistic 2-import file: the first match's capture group swallowed the entire
            # second `import` line plus part of the following `case class` line, so the second
            # import was never separately detected at all. The same flat class also truncated at
            # the first `*`/`=`/`>`, so Scala 3 wildcard imports (`import scala.util.chaining.*`)
            # lost their trailing `*` and `=>`-renamed block imports (`import scala.util.{Try =>
            # STry}`) were cut off mid-block. Replaced with a properly bounded
            # segmented-dotted-path grammar: repeat `identifier.` segments, then end on either a
            # `{...}` block (unrestricted content except braces themselves, so `=>` renames and
            # multi-line layouts both work) or a bare trailing identifier/wildcard segment
            # (`[\w*]+`, covering both Scala 2 `_` and Scala 3 `*` wildcards via `\w`/`*`). This
            # is bounded per-statement by construction -- there is no `\s`/`.` left dangling
            # outside an explicit brace block for it to bleed through.
            # =====================================================================
            # #4128: a backquoted segment (`import io.circe.`export`.Exported`) is a name
            # like any other; the capture stopped before it and recorded `io.circe`.
            r"\b(?:import|export)\s+((?:(?:\w+|`[^`\n]+`)\.)*(?:\{[^{}]*\}|[" + ID_CONTINUE + r"*]+|`[^`\n]+`))",
            re.M,
        ),
        # 25. ownership: Authorship indicators.
        # BUG FIX: the Scaladoc `@author` tag was grouped with
        # `Created by`/`Maintainer`/`Copyright`, all of which require a
        # literal `:` -- but Scaladoc's actual convention (matching
        # Javadoc, and how java's own ownership rule already handles
        # it) is `@author Jane Doe`, with no colon at all. The colon
        # requirement meant the real Scaladoc tag never matched.
        # #2882 contract: C2 `Copyright:` out; a person's name is not a rule (C1)
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags and architecture specs.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]|\b(?:WorldWideWeb|HyperText\s+Proposal|NeXTSTEP)\b",
            re.I,
        ),
        # 31. ssr_boundaries: View Horizon. Play Framework and twirl template endpoints.
        # BUG FIX: `Ok\(`/`BadRequest\(` both end on `(` (non-word), so
        # the shared trailing \b could never fire. Neither of Play's
        # two most common Result constructors ever matched.
        "ssr_boundaries": re.compile(
            r"\b(?:Action|Controller|HttpRoutes|ServerEndpoint|twirl|html\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)\b|\bOk\(|\bBadRequest\("
            # #12170: a template rendered by Scalate, Scalatra's engine helpers, Scalatags' document or a server-side React tree
            r"|[eE]ngine\.layout[ \t]*\([ \t]*\"|(?<![\w.])(?:ssp|scaml|jade|mustache|layoutTemplate)[ \t]*\([ \t]*\""
            r"|\bdoctype[ \t]*\([ \t]*\"html\"|\brenderToString[ \t]*\("
        ),
        # 32. events: Pub/Sub Network. Stream processing and event bus signatures.
        "events": re.compile(
            r"\b(Source|Flow|Sink|fs2\.Stream|ZStream|EventBus|system\.eventStream|Observable)\b"
            # #12170: java's publishing calls and broker / bus constructions
            r"|\.[ \t]*(?:publishEvent|publish|convertAndSend|dispatchEvent|fire[A-Z]\w*|basicPublish|notifyObservers)[ \t]*\("
            r"|\bnew[ \t]+(?:[a-z]\w*\.){0,6}(?:KafkaProducer|KafkaConsumer|KafkaTemplate|RabbitTemplate|JmsTemplate|SubmissionPublisher|PropertyChangeSupport|MqttClient)\b"
            r"|\b(?:\w{0,40}Publisher|publisher)\.[ \t]*(?:submit|offer)[ \t]*\(|[pP]roducer\.[ \t]*send[ \t]*\("
        ),
        # 33. dependency_injection: Inversion of Control. ZLayer and ReaderT patterns.
        # BUG FIX: `@Inject` is `@`-prefixed -- the shared leading \b
        # could only fire when a word char immediately preceded the
        # `@`, never true for how annotations are actually written.
        # Never matched at all.
        "dependency_injection": re.compile(
            r"\b(?:wire\[|ZLayer|ZLayer\.from|provide|provideSome|ReaderT|Kleisli|requires)\b|@Inject"
        ),
        # 34. macros: Preprocessor Hooks. Scala 3 inline and quoted metaprogramming.
        "macros": re.compile(
            r"\b(inline\s+def|transparent\s+inline|macro|scala\.quoted|Expr|Type|Quotes)\b|\$\{.*?\}|\'\{"
        ),
        # 35. pointers: Scala Native's C interop: `Ptr[T]`, the C address types (`CString`, `CVoidPtr`, `CFuncPtrN`),
        # the conversions to and from them, and `ptr.` / `!ptr` by name. `CStructN` is a layout; `alloc` /
        # `stackalloc` are memory_alloc's (#11125). The `scalanative.unsafe` import counts, as #7863 pins it.
        "pointers": re.compile(
            r"\bPtr\[|\b(?:scala\.scalanative\.unsafe|CString|CVoidPtr|CFuncPtr\d{0,2}|toPtr|(?:from|to)C(?:Wide)?String)\b"
            r"|(?:\bptr\.|(?<![\w-])!ptr)\b"
        ),
        # 36. memory_alloc: Manual Memory Management. Heap and Native allocations.
        # BUG FIX: `zone[ \t]*\{` ends on `{` and `alloc\[[^\]]+\]` ends
        # on the closing `]` -- both non-word, so the shared trailing
        # \b could never fire for either. Neither ever matched. Also
        # bounded the previously unbounded `[^\]]+` to `{1,200}`.
        "memory_alloc": re.compile(
            # #12170: `free` is cleanup's (ruling 2026-12-29). A sized array, buffer, builder or collection (ruling 2026-12-27).
            r"\b(?:Zone|malloc|calloc|scala\.scalanative\.libc\.stdlib)\b"
            r"|zone[ \t]*\{|alloc\[[^\]]{1,200}\]"
            r"|\bnew[ \t]+Array\[(?:[^\[\]\n]|\[[^\[\]\n]{0,60}\]){1,80}\][ \t]*\((?![ \t]*0?[ \t]*\))|\bArray\.(?:ofDim|fill)\b|\.sizeHint[ \t]*\("
            r"|\bnew[ \t]+(?:[a-z]\w*\.){0,6}(?:"
            + _JVM_COLLECTION
            + r"|ArrayBuffer|ListBuffer|ArrayBuilder)"
            + _SCALA_TYPE_ARGS
            + r"[ \t]*\("
            + SIZED_ARG
            # java's calls, without its `new T[n]` arm: `new HashMap[K, V]()` is a type-argument list here
            + r"|\b(?:Byte|Char|Short|Int|Long|Float|Double)Buffer\.allocate(?:Direct)?[ \t]*\(|\bArrays\.copyOf(?:Range)?[ \t]*\("
            r"|\bArena\.(?:ofConfined|ofShared|ofAuto|global)\b|\b\w{0,30}[aA]rena\.allocate\w{0,10}[ \t]*\(|\.[ \t]*(?:ensureCapacity|allocateMemory|reallocateMemory)[ \t]*\("
        ),
        # 37. inline_asm: Bare Metal.
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics (Structured logs).
        # #12194 (ruling 2026-12-27): logger setup and annotations (`@Slf4j`) record nothing.
        "telemetry": re.compile(
            r"\b(?:logger|log|ZIO\.log|LoggerFactory|log4cats|slf4j)\.(?:info|error|warn|debug|trace)\b"
            # #12170: java's arms (any logger-named receiver, Micrometer, OpenTelemetry), and what is recorded on a span
            r"|[sS]pan\w{0,20}\.(?:setAttribute|addEvent|setStatus)[ \t]*\(|" + _JVM_TELEMETRY
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output.
        # #9332: a console call only (`println(x)`, `Console.err.print(x)`, `System.out.printf(..)`); `writer.print(x)` goes to a
        # writer, and a `def print(` declares one.
        "debug_prints": re.compile(
            r"(?<![\w.])(?<!def )(?:println|print|printf)[ \t]*\("
            r"|\b(?:Console(?:\.err|\.out)?|System\.(?:out|err))\.(?:println|print|printf)\b"
            r"|\.printStackTrace\b(?![ \t]*\([ \t]*[^ \t)])|\bpprint\.(?:pprintln|log)[ \t]*\("  # #12170
        ),
        # 40. explicit_casts (Explicit Type Casting): "Trust Me" Tax. Explicit type coercion.
        # #12170 (rulings 2026-12-27 and 2026-12-28): value to text, collection conversions, the `..Option` parses, a number
        # built from another value, `valueOf`, a date parse and a class token's `cast`
        "explicit_casts": re.compile(
            r"\basInstanceOf\[[^\]]*\]|\.(?:toInt|toLong|toFloat|toDouble|toByte|toShort)\b"
            r"|\.to(?:Int|Long|Float|Double|Byte|Short|Boolean)Option\b"
            r"|\.to(?:String|Char|Boolean|BigInt|BigDecimal|List|Seq|Vector|Set|Map|Array|Buffer|IndexedSeq|Iterator|Iterable|LazyList|SortedMap)\b(?!\w)"
            r"|(?<![\w.])Big(?:Decimal|Int)[ \t]*\(|\b[A-Z]\w*\.valueOf[ \t]*\("
            r"|\b(?:Integer|Long|Double|Float|Short|Byte|Boolean)\.parse\w{1,12}[ \t]*\("
            r"|\b(?:Instant|Duration|Period|LocalDate(?:Time)?|LocalTime|ZonedDateTime|OffsetDateTime|YearMonth)\.parse[ \t]*\("
            r"|(?:[cC]lass|[cC]lazz|\bclassOf\[[^\[\]\n]{1,80}\])\.cast[ \t]*\("
            # #12203: boxed values, wrappers of another collection or failure type, `to(List)`, and java's conversions
            r"|\.(?:(?:int|long|short|byte|float|double|boolean)Value|toCharArray|asJava|asScala|toOption|toEither|toTry|toStream"
            r"|toBinaryString|toHexString|toOctalString|toBigInteger|toInstant|toLocalDate(?:Time)?|toPath|toFile|toURI|toURL|toUri)\b"
            r"|\.to(?:Right|Left)[ \t]*\("
            r"|\.to[\(\[][ \t]*(?:List|Vector|Set|Seq|Array|Map|LazyList|Stream|IndexedSeq|Iterable|ArrayBuffer|ListBuffer|ListMap"
            r"|SortedSet|SortedMap|TreeSet|TreeMap|HashSet|HashMap|Queue)[ \t]*[\)\]]"
            # a bare `mkString` turns a collection into its text; one with a separator formats
            r'|\.mkString\b(?![ \t]*\((?![ \t]*(?:\)|"")))'
            r"|\bMath\.toIntExact[ \t]*\(|\bUUID\.fromString[ \t]*\(|\bURI\.create[ \t]*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|" + _JVM_BYTES_TEXT + r"|\.getBytes\b(?![ \t]*\()|\.utf8String\b"
        ),
        # 41. panics_and_aborts (Error Exits: throw/panic/abort/sys.error/exit) Aborting context.
        "panics_and_aborts": re.compile(
            # #12170: calls, not a name spelled `exit`; the `???` marker, a halt, and a test framework's `fail(` (ruling 2026-12-11)
            r"\bthrow\b|\bsys\.(?:error|exit)\b|\bSystem\.exit\b|(?<![\w.])(?<!def )(?:panic|abort|exit)[ \t]*\(|\b(?:process|Platform|Exit)\.exit[ \t]*\(|(?<![?\w])\?\?\?(?!\?)"
            r"|\bgetRuntime(?:\(\))?\.(?:halt|exit)[ \t]*\(|(?<![\w.])(?<!def )fail(?:\[[^\[\]\n]{0,80}\])?[ \t]*\("
            # #12185: a qualified or library `fail` / `abort`
            r"|\b(?:Assertions|Assert|this)\.fail(?:\[[^\[\]\n]{0,80}\])?[ \t]*\(|\bAssumptions\.abort[ \t]*\("
            # #12185: only in a suite file (detector `imported_ending_call`)
            r"|(?<![\w.$])(?<!def )(?<!val )fail(?=[ \t]*(?:\}|(?m:$)))|(?<![\w.])(?<!def )cancel[ \t]*\([ \t]*(?=s?\")"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) (Forced waits/sleep).
        # #9332: any receiver (`time.sleep(ms)`, `TimeUnit.X.sleep`), a blocking `Await`, a park, and the forced delays.
        "thread_sleeps": re.compile(
            r"\b(?:sleep|delay|setTimeout|setInterval|Await\.(?:result|ready)|LockSupport\.park\w*)\s*\("
            # #12170: a timed wait and a delayed or repeated schedule (java's arms)
            r"|(?<!def )\bwait[ \t]*\([ \t]*[^ \t)]|\.[ \t]*(?:await[ \t]*\([ \t]*[^ \t)]|(?:awaitNanos|awaitUntil|awaitTermination)[ \t]*\()"
            r"|\.[ \t]*(?:schedule|scheduleOnce|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]*\("
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #9332: operator position between value operands on one line. Not counted: `|` as a pattern alternative (a `case`
        # line before its `if` guard, a trailing `|` continuing one), a `stripMargin` bar at a line start, `a|b` inside text,
        # `~` as a binary parser combinator. A non-short-circuit `|` in a guard (`case x if a == 1 | b == 2 =>`) counts.
        "bitwise_ops": re.compile(
            r"[\w)\]][ \t]*(?:(?<!&)&(?!&)|\^|<<|>>>?)[ \t]*[\w(~]"
            # #12170: a compound assignment (ruling 2026-12-28); a Scala 3 union in a type position (`x: Int | String`) is none
            r"|[\w)\]][ \t]*(?:[&|^]|<<|>>>?)=(?!=)"
            r"|(?m:^(?![ \t]*case\b)(?![^\n=]*:[ \t]*[A-Z][\w.\[\]]*[ \t]+\|[ \t]+[A-Z][\w.\[\]]*[ \t]*(?:[=,)|]|$))[^\n]*?[\w)\]][ \t]+(?<!\|)\|(?!\|)[ \t]+[\w(~])"
            # `(?>...\bif\b)`: only the first guard `if` can lead to a `|` (a later one sees fewer), linear (#3641)
            r"|(?m:^[ \t]*case\b(?>[^\n]*?\bif\b)[^\n]*?[\w)\]][ \t]+(?<!\|)\|(?!\|)[ \t]+[\w(~])"
            r"|(?<![\w)\]])(?<![\w)\]][ \t])~[ \t]*[\w(]"
        ),
        # 44. sync_locks (Resource Management & Stability) Coordinated threading.
        # #12170: calls and regions, not a lock's name, type or creation (owner ruling 2026-12-26).
        "sync_locks": re.compile(
            r"\bsynchronized\b(?=[ \t]*[({])|@volatile\b|(?:[lL]atch|[cC]ond(?:ition)?|[bB]arrier)\w{0,40}\.[ \t]*await\b"
            r"|(?:[sS]em(?:aphore)?|[pP]ermits?|[mM]utex)\w{0,40}\.[ \t]*(?:release|permit|withPermit|lock)\b"
            r"|" + _JVM_SYNC_CALLS
        ),
        # 45. immutability_locks (Immutability (const/readonly/final)) Immutability.
        "immutability_locks": re.compile(
            r"\bfinal[ \t]+val\b|\bimmutable\.[" + CAPITAL + r"][" + ID_CONTINUE + r"]*"
        ),  # #2772 C1: `val` is scala's ordinary binding and `sealed` locks a hierarchy, not data; `final val` and choosing collection.immutable are the added locks
        # 46. cleanup (Resource Cleanup / Teardown) Resource release.
        "cleanup": re.compile(
            r"\b(?<!def )(?:dispose|close|cleanup|cancel|free)\b[ \t]*\(|\.(?:dispose|close|cleanup|cancel|free)\b|\b(?:bracket|finally|onException)\b"
            # #12170: `Using` closes its resource; a connection dropped, a pool shut down, a file removed (java's arms)
            r"|\bUsing(?:\.(?:resource|resources|Manager))?[ \t]*[({]|\.[ \t]*(?:disconnect|shutdown|shutdownNow)\b[ \t]*\("
            r"|\bFiles\.(?:delete|deleteIfExists)[ \t]*\(|\.[ \t]*deleteOnExit\b|\bFileUtils\.(?:deleteDirectory|deleteQuietly|forceDelete)[ \t]*\("
        ),  # #2888 C1/C3: `def close():` declares and a token in a log string is a name; call or receiver form only
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"\b(private|protected)\b|private\[[^\]]+\]"),
        # 48. listeners (Event Listeners / Observers) Waiting for state broadcasts.
        # BUG FIX: `on\(` ends on `(` (non-word), so the shared
        # trailing \b could never fire -- never true for the common
        # real call shape `on('event', ...)`, where a quote follows.
        "listeners": re.compile(
            r"\bon\(|\b(?:addEventListener|subscribe|watch|useEffect|listen)\b"
            r"|\.[ \t]*(?!addEventListener)add\w{1,40}Listener[ \t]*[({]"
            + _JVM_LISTENER_CALLS  # #12170: java's registrations and hooks
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(
            # #12170: the marker's own form: ScalaTest `ignore("..")` / `"..." ignore {`, `pending` as a body, `cancel("..")`, specs2
            # `skipped`, JUnit's annotations; `stream.skip(n)` and a value named `pending` are none.
            r"(?<![\w.])(?<!def )ignore(?=[ \t]*[({]|[ \t]+(?:should|in|must)\b)|\b(?:xit|xdescribe)\b|(?<![\w.])(?<!def )skip(?:ped)?[ \t]*\("
            r"|(?<=\")\.ignore\b|(?:^|[({]|\bin\b)[ \t]*(?:pending|skipped)[ \t]*(?=$|[)}])|(?<![\w.])cancel[ \t]*\([ \t]*(?:s?\"|\))"
            r"|@(?:Ignore|Disabled)\b|\bassume(?:True|False|That|NotNull|NoException)[ \t]*\(" + _JVM_TEST_SKIPS,
            re.M,
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Scala Specifics) ---
        # auth_middleware (#3004): Play/Silhouette's secured action (anchored to
        # use, never a bare mention), Spring's annotation on scala services, and
        # the credential check.
        "auth_middleware": re.compile(
            r"\bSecuredAction[ \t]*[({.]"
            r"|@PreAuthorize\("
            r"|\bcheckPassword\("
        ),
        "serialization_parsing": re.compile(
            r"\b(io\.circe|decode\[|asJson|Json\.parse|Json\.toJson|upickle\.default)\b"
            r"|\.writeStart(?:Document|Element)[ \t]*\(|" + _JVM_SERIALIZATION  # #12170: java's calls
        ),
        "regex_execution": re.compile(
            # #12170: the closing quote and `.r` (a triple-quoted regex too); java's regex-taking String methods (`split(',')` takes a char)
            r'"\.r\b|\bRegex\s*\(|\.(?:findAllIn|findFirstIn|replaceAllIn|replaceFirstIn|findFirstMatchIn|findAllMatchIn)\b'
            r"|\bPattern\.(?:compile|matches|quote)\b|\.matcher\s*\("
            r"|\.(?:replaceAll|replaceFirst)[ \t]*\(|\.(?:split|matches)[ \t]*\((?![ \t]*['\w])"
        ),
        # BUG FIX: `Duration\s*\(` ends on `(` (non-word), so the
        # shared trailing \b only fired for the non-empty-argument form
        # (`Duration(5, SECONDS)`, where a digit follows the paren),
        # not the empty-argument form (`Duration()`).
        # #9332: the java.time / scala.concurrent.duration surface and the clock reads, by call; `5.seconds` literals.
        "time_date_logic": re.compile(
            r"\b(?:FiniteDuration|System\.currentTimeMillis|System\.nanoTime|SimpleDateFormat)\b|\bDuration\s*\("
            r"|\b(?:Instant|Duration|Deadline|LocalDate|LocalDateTime|LocalTime|ZonedDateTime|OffsetDateTime|Period|Clock"
            r"|ChronoUnit|DateTimeFormatter|Calendar|TimeZone|ZoneId)\.\w"
            r"|\.(?:toNanos|toMillis|toSeconds|toMinutes)\b|\bnew\s+Date\b"
            # #12170: java's arithmetic calls, and a date-named receiver formatted
            r"|\.[ \t]*(?:(?:plus|minus)(?:Nanos|Millis|Seconds|Minutes|Hours|Days|Weeks|Months|Years)|truncatedTo)[ \t]*\("
            r"|(?:At|[tT]ime|(?<![uU]p)[dD]ate|\b[nN]ow)\.format[ \t]*\("
            r"|\b\d+\.(?:nanos?|micros?|millis?|nanoseconds|microseconds|milliseconds|seconds?|minutes?|hours?|days?)\b"
        ),
        # BUG FIX: `Process\s*\(` ends on `(` -- same bug. Never
        # matched the common `Process("cmd")` form (a quote follows).
        "ipc_rpc_bridges": re.compile(
            r"\b(?:ActorSystem|ActorRef|sys\.process\._|Future\.apply)\b|\bProcess\s*\("
            # #12170: a child process and its stdin pipe, sockets, RMI, the foreign-function linker and gRPC
            r"|\bnew[ \t]+(?:java\.lang\.)?ProcessBuilder\b|[pP]roc(?:ess)?\.getOutputStream\b|\bnew[ \t]+(?:java\.net\.)?(?:Server|Datagram)?Socket\b"
            r"|[sS]ocket\.(?:send|receive)[ \t]*\(|(?:Server)?[sS]ocketChannel\.(?:open|write|read|connect|bind)\b"
            r"|\bLocateRegistry\.\w{1,30}[ \t]*\(|\bNaming\.(?:lookup|bind|rebind)[ \t]*\(|\.(?:downcallHandle|upcallStub)[ \t]*\("
            r"|\b(?:Netty)?(?:ManagedChannelBuilder|ServerBuilder|ChannelBuilder)\.for\w{1,12}[ \t]*\("
            # #12204: JNA and JNI, Scala Native's extern, ScalaPB stubs, and `scala.sys.process` run operators on a command.
            r"|\bNative\.load(?:Library)?(?:\[[^\]\n]{1,80}\])?[ \t]*\(|\bSystem\.load(?:Library)?[ \t]*\("
            r"|@native\b|@extern\b|Grpc\.(?:blockingStub|stub)[ \t]*\("
            r"|(?<=\")\.(?:!{1,2}(?![=\w])|(?:lazyLines|lineStream)\b)|\b(?:Seq|List)\([^()\n]{0,200}\)\.!{1,2}(?![=\w])"
            r"|" + _JVM_BRIDGE_CALLS
        ),
        # system_config_mutation (#3084): contract-level absence. JVM app layer;
        # same reasoning as java -- no host-config primitive of its own.
        "system_config_mutation": None,
    },
}
