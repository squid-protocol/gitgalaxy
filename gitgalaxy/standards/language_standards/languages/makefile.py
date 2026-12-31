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

from .. import _embedded_shell as sh
from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

# #12170: where a recipe's shell command starts -- a tab-initial line that continues no line, behind Make's `@ - +` modifiers.
_RECIPE = r"(?<!\\\n)^\t(?:[ \t]*[@+-]){0,3}[ \t]*|(?<=;)(?:[ \t]*[@+-]){1,3}[ \t]*"
_LINE = _RECIPE + r"|\$[({]shell[ \t]+"

# #2851: the pieces of the `dead_code` target alternatives (see the rule for the reasoning).
# One Make prerequisite token: bare name / path / pattern chars, or a `$(...)` / `${...}` ref.
_MK_TOK = r"(?:[A-Za-z0-9_./%+@~*-]|\$[({][^ \t\n)}]*[)}])+"
# A prerequisite list: whitespace-separated tokens, `|` (order-only), an optional `;` recipe.
_MK_PREREQS = r"[ \t]*(?:(?:" + _MK_TOK + r"|\|)(?:[ \t]+(?:" + _MK_TOK + r"|\|))*)?[ \t]*(?:;[^\n]*)?"
# The lifecycle names the `api` rule already treats as public targets, plus the GNU
# standard-target set (make.info "Standard Targets for Users"), minus the ones that are
# also common prose labels (info, ps, html, pdf, dvi).
_MK_LIFECYCLE_TARGET = (
    r"(?:all|install(?:-(?:strip|html|dvi|pdf|ps))?|uninstall|installcheck|installdirs"
    r"|build|clean|distclean|mostlyclean|maintainer-clean|test|check|run|dist)(?![A-Za-z0-9_./%+@~-])"
)
# A file / pattern / variable target name: carries `.`, `/` or `%`, or starts with a `$(...)`
# ref; never a leading `-` (an option table) and never a trailing `.` (`e.g.`).
_MK_FILE_TARGET = r"(?!-)(?=[./%+@~-]*[A-Za-z0-9$])(?:[A-Za-z0-9_+@~-]*[./%][A-Za-z0-9_./%+@~-]*|\$[({][^ \t\n)}]*[)}][A-Za-z0-9_./%+@~-]*)(?<!\.)"
# Any target name a commented recipe can vouch for: lowercase-initial, digit, or a file form.
_MK_PLAIN_TARGET = r"(?:[a-z0-9_./%+@~][A-Za-z0-9_./%+@~-]*|\$[({][^ \t\n)}]*[)}][A-Za-z0-9_./%+@~-]*)(?<!\.)"


def _mk_ref(opener: str, closer: str) -> str:
    """A balanced `$(...)` / `${...}` reference on one line, up to two brackets deep inside."""
    plain = rf"[^{opener}{closer}\n]"
    return rf"\$\{opener}(?:{plain}|\{opener}(?:{plain}|\{opener}{plain}*\{closer})*\{closer})*\{closer}"


# The pieces of `func_start`. One target name: literal characters and variable references in any mix
# (`lib.a`, `$(BUILD)/%.o`, `$(addprefix $(B)/, $(SRC:.c=.o))`).
_MK_TARGET = r"(?:[a-zA-Z0-9_./%+@~*-]|" + _mk_ref("(", ")") + r"|" + _mk_ref("{", "}") + r"|\$[A-Za-z_])+"
# White space inside one logical line, which a backslash-newline continues.
_MK_GAP = r"(?:[ \t]|\\\n)"
# What follows the colon of a target-specific variable: `private CFLAGS +=`.
_MK_TARGET_VARIABLE = (
    _MK_GAP + r"*(?:(?:private|override|export)" + _MK_GAP + r"+)*[a-zA-Z0-9_.-]+[ \t]*(?:[+?!]|:{1,3})?="
)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "GNU Make 4.4+",
        "last_updated": "2026-02-28",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard make extensions, definitions, and includes.
    "extensions": [".mk", ".mak", ".make", ".def"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: The universally recognized, extensionless build configurations that are executed as pure code.
    "exact_matches": [
        "Makefile",
        "makefile",
        "GNUmakefile",
        "Kbuild",
        "Makeconf",
        "Makevars",
    ],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Sibling configurations acting as disambiguation anchors to resolve ambiguous .mk includes.
    "discriminators": ["Makefile", "makefile", "configure.ac", "CMakeLists.txt"],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for executable make scripts.
    "shebangs": ["make", "gmake"],
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # Rationale: Make natively uses '#' exclusively for line-level comments.
    "lexical_family": "line_exclusive",
    # #2904: a makefile's callable units are invoked EXTERNALLY -- a human typing
    # `make all`, CI, a Dockerfile -- never by an in-repo caller or import, so a
    # `.PHONY:` target is a curated declaration of the file's external interface,
    # not dead weight. This opts makefile into the tier-3 Contextual Baseline Fix
    # (galaxyscope.py): its declared entry-point orphans are credited as api
    # surface instead of `risk_tech_debt`, while the census keeps reading the
    # orphan honestly. Narrow and safe because `_visibility_export_list`
    # (`.PHONY:`) names exactly the external interface, unlike a JS/TS `export`
    # that decorates every symbol. Closed set asserted by
    # tests/core_engine/test_export_visibility_contract_2904.py.
    "export_visibility": "external_entry_points",
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": re.compile(r"\$\(call\s+([A-Za-z_][\w-]*)"),
        # --------------------------------------------------------------------------
        # 1. GEOMETRY & SHAPE (Geometry & Shape)
        # --------------------------------------------------------------------------
        # Captures Make conditionals and typical inline shell conditional branches.
        "branch": re.compile(
            r"^[ \t]*(?:ifeq|ifneq|ifdef|ifndef|else)\b(?![ \t]*:)|(?:^[ \t]{0,64}(?:@|-|\+){0,8}[ \t]{0,64}|[;|&(][ \t]*)\b(?:if|elif|for|while|case)\b",
            re.M,
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # Make dynamically accesses arguments within $(call macro, args...) or positional $1, $2 inside recipes.
        # BUG FIX (epic #813/#844): had no awareness of Make's own `$$`
        # escaping convention (a doubled `$` means "a literal `$`,
        # unescaped, for whatever consumes this text next"). Recipe lines
        # commonly write `$$1`/`$$(1)` specifically to pass a literal
        # `$1` through to the SHELL (the shell's own first positional
        # parameter, or any other shell variable) -- unrelated to Make's
        # own macro-call mechanism entirely, since Make's own `$`
        # expansion already happened one layer up. The old pattern had no
        # way to tell these apart from a real Make-level reference. Fixed
        # with a negative lookbehind so a `$` immediately preceded by
        # another `$` can never start a match.
        "args": re.compile(r"(?<!\$)\$(?:\([0-9]+\)|\{[0-9]+\}|[0-9]\b|[({]call[ \t]+[a-zA-Z0-9_.-]+)"),
        # Smooth structural boundaries: variable assignments (:=, =, ?=) and native structural controls like vpath.
        # Explicitly excludes the append operator `+=` which belongs in flux.
        "structural_boundaries": re.compile(
            r"^[ \t]*(?:[a-zA-Z0-9_.-]|\+(?!=))+[ \t]*(?::|\?|::)?=(?![ \t]*=)|^[ \t]*(?:vpath|undefine|endif)\b",
            re.M,
        ),
        # 4. func_start (Executable Logic Anchors)
        # Strict capture group and positive lookahead applied for both Obj-C methods and C-functions.
        # BUG FIX (epic #813/#844), two findings:
        # 1. The trailing lookahead only checked for a bare `:`/`::`, with
        #    no exclusion for an immediately-following `=` -- so
        #    `MY_VAR := value` and `MY_VAR ::= value` (GNU Make's two
        #    immediate-expansion assignment operators, arguably THE most
        #    common modern Make idiom) were both misidentified as real
        #    target declarations. Fixed with a negative lookahead so
        #    neither colon form can be immediately followed by `=`.
        # 2. A multi-target rule (`a b c: deps`, a real and common Make
        #    idiom for sharing one recipe across several targets) wasn't
        #    detected AT ALL -- the identifier class stopped at the first
        #    space, then the colon lookahead failed against the next
        #    target name instead of a colon, and there's no second `^`
        #    anchor point later on the same line to retry from. Fixed by
        #    allowing additional space-separated co-target tokens (same
        #    char class) between the captured first name and the colon
        #    lookahead -- but this alone reopened a NEW false-positive
        #    vector: a recipe line with multiple words where a later word
        #    contains a colon not followed by `=` (a URL's `://`, a bare
        #    time value `10:30`) would misparse as "co-target tokens then
        #    a real target-defining colon". Recipe lines are ALWAYS
        #    tab-indented in Make's own lexical rules (a leading tab means
        #    "recipe", unconditionally, absent a custom .RECIPEPREFIX) --
        #    so the leading-whitespace class was narrowed from `[ \t]*` to
        #    `[ ]*` (spaces only), which structurally excludes every
        #    recipe line from ever reaching the target-declaration path at
        #    all, closing the new vector without limiting the multi-target
        #    fix itself.
        #
        # 3. A target named through a variable (`$(TARGET): $(OBJ)`, `$(BUILD)/%.o: %.c`) is a rule like any other: see
        #    `_MK_TARGET`. Four look-alikes stay out: a macro template's positional name (`$(1): $(2)`), a target-specific
        #    variable (`x.o: CFLAGS += -Os`, which has no recipe), a directive with a path list (`vpath %.c a:b`), and
        #    the continuation line of a logical line that began above.
        "func_start": re.compile(
            r"^(?<!\\\n)(?![^\n:]*\$[({]?[0-9])[ ]*"
            r"(?!\.(?:PHONY|POSIX|SECONDARY|PRECIOUS|DELETE_ON_ERROR|KEEP_STATE|NOTPARALLEL|WAIT|SILENT|EXPORT_ALL_VARIABLES|IGNORE|SUFFIXES|DEFAULT|INTERMEDIATE|NOTINTERMEDIATE|LOW_RESOLUTION_TIME|ONESHELL|SECONDEXPANSION|PATH|MAIN|ORDER|OBJDIR|NOPATH)\b)"
            r"(?!(?:-?include|sinclude|vpath|export|unexport|override|private|define|undefine|ifn?eq|ifn?def|else)[ \t]+[^ \t:])"
            r"(" + _MK_TARGET + r")(?:" + _MK_GAP + r"+" + _MK_TARGET + r")*"
            r"(?=" + _MK_GAP + r"*&?(?:::(?![:=])|:(?![:=]))(?!" + _MK_TARGET_VARIABLE + r"))",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # Defines OO boundaries. Strict capture group and positive lookahead applied.
        "class_start": None,
        # --------------------------------------------------------------------------
        # 2. STRUCTURAL INTEGRITY & TECH DEBT (Structural Integrity & Tech Debt)
        # --------------------------------------------------------------------------
        # safety (Defensive Checks: .POSIX-style special targets, command -v, $(if/or/and)): executing internal logic checks, asserting tool paths, or using safety system states.
        # #12170: strict mode set for every recipe (`.SHELLFLAGS`, `MAKEFLAGS`) or in one; the `$${X:-y}` fallback, a checksum
        # check and an installed trap, as shell.py. `?=` stays out: it defines a variable (state_mutation contract).
        "safety": re.compile(
            r"^[ \t]*\.(?:POSIX|SECONDARY|PRECIOUS|DELETE_ON_ERROR|KEEP_STATE)\b|\$\((?:if|or|and)[ \t]+"
            r"|^[ ]*\.SHELLFLAGS[ \t]*:{0,2}=[^\n]{0,80}?(?:[ \t=]-[a-z]{0,5}[eu]|pipefail|errexit|nounset)"
            r"|^[ ]*MAKEFLAGS[ \t]*[:+?]{0,2}=[^\n]{0,200}?--warn-undefined-variables|"
            + r"|".join((sh.STRICT_MODE, sh.CHECKS, r"\$" + sh.FALLBACK, sh.at_command(_LINE, sh.TRAP_SAFETY))),
            re.M,
        ),
        # Bypassing safety: Prefixing recipes with `-` to swallow errors, or forcefully exiting true via shell logic.
        # NOTE: real recipes commonly separate the `-` modifier from the command with
        # whitespace (e.g. "\t- rm -f build/"); GNU Make strips the modifier and any
        # following whitespace before invoking the shell, so both "-rm" and "- rm" are
        # valid, equally common ignore-errors forms.
        # #12170: `.IGNORE:` is the `-` prefix for whole targets; a download piped to a shell and certificate checks turned off, as shell.py.
        "safety_bypasses": re.compile(
            r"^\t[ \t]*-[ \t]*[a-zA-Z0-9_./$]|\|\|[ \t]*(?:true|exit[ \t]+0)\b|^[ ]*\.IGNORE[ \t]*:|^[ ]*(?:-include|sinclude)[ \t]|"
            + sh.UNCHECKED,
            re.M,
        ),
        # Heavily destructive sequence patterns or overriding permissions. (Eval is categorized under reflection_metaprogramming).
        # Owner ruling 2026-12-29 (#12170), over #2878 C4: a recursive delete of any target (on a path it is cleanup's too);
        # any kill except the -0 probe / -l listing (C1a).
        "high_risk_execution": re.compile(
            r"\bsudo[ \t]+|\bkill[ \t]+(?!-[0l]\b)"
            # #12170: C1 (b) `$(shell ...)` runs a program, as a backtick command does; recipe `eval` / `exec` as dockerfile;
            # text handed to an interpreter; (c) `load` of a shared object; (e) `chmod 777`, `chown root`; (d) `mkfs`, `dd`.
            r"|\$[({]shell[ \t]+|^[ ]*-?load[ \t]+[^\s#]{1,200}\.(?:so|dll|dylib)\b|"
            + sh.at_command(
                _LINE,
                r"|".join(
                    (
                        r"(?:eval|exec)[ \t]+[\w\"'$./-]",
                        r"chmod[ \t]+(?:-R[ \t]+)?0?777\b",
                        sh.RUNS_TEXT,
                        sh.PRIVILEGED,
                        sh.EXIT,
                    )
                ),
            )
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            + r"|"
            + sh.TREE_DELETE
            + r"|"
            + sh.SETID,
            re.M,
        ),
        # Interacting directly with outputs, networks, or the disk filesystem.
        "io": re.compile(
            # #12170: file and network commands and redirects as shell.py: `2>&1` and `>&2` name no file. `install` copies.
            r"\$\((?:file|wildcard)[ \t]+|"
            + r"|".join(
                (
                    sh.FETCHES,
                    sh.at_command(_LINE, sh.FILE_IO + r"|install[ \t]+[-\w\"'$./]"),
                    sh.REDIRECT,
                )
            ),
            re.M,
        ),
        # Exposed architecture limits (Exporting variables globally or explicit lifecycle public endpoints).
        "api": re.compile(
            r"^[ \t]*(?:\.PHONY|export\b|(?:all|install|build|clean|test|run)[ \t]*::?)",
            re.M,
        ),
        # #2872: the ORPHAN-CENSUS EXEMPTION, plural form -- see #2823's note in
        # scheme.py and haskell.py. A `.PHONY:` line names every target it lists
        # as phony; naming a target in that declaration is a visibility
        # DECLARATION, not a use, so the census must not let it clear the orphan
        # flag the api plant is meant to leave standing (keyword-rosetta#53). The
        # list form because a single `.PHONY:` prerequisite list names an
        # arbitrary number of targets in one clause. Group 1 is the region after
        # the colon; `_export_declaration_offsets` tokenizes it with
        # `_EXPORT_LIST_NAME` and records the start offset of each name, which
        # `_is_orphan` then discounts. A trailing `#` comment on the line falls
        # inside the region, but only name-start offsets are used and a comment
        # word's offset never coincides with a target's definition, so it costs
        # nothing. Leading `_` keeps it out of `coding_analysis`'s rule loop and
        # the counts schema, the same way `_scope_filters` does.
        "_visibility_export_list": re.compile(r"^[ \t]*\.PHONY[ \t]*:[ \t]*(.*)$", re.M),
        # Mutating variable state by appending (+=) or shell assignment (!=). .
        # #12170: the same append behind `override` / `export` / `private` or a target (`debug: CFLAGS += -g`).
        "state_mutation": re.compile(
            r"^[ \t]*(?:(?:[\w.%/-]{1,80}[ \t]*:[ \t]*)?(?:(?:override|export|private)[ \t]+){1,3}|[\w.%/-]{1,80}[ \t]*:[ \t]*)?"
            r"(?:[a-zA-Z0-9_.-]|\+(?!=))+[ \t]*(?:\+|!)=",
            re.M,
        ),
        # Commented-out targets, assignments, or conditional / include directives.
        # BUG FIX #2851: the target alternative was `<identifier>[ \t]*::?` -- a bare shape
        # that every `Label: text` prose comment satisfies (`# TODO:`, `# NOTE:`, `# Author:`,
        # and `# SPDX-License-Identifier:` on every kernel Makefile: 82% of the rule's hits on
        # a 3,002-file real-world pool were that one line). The sibling comment-stream rules
        # (shell, python, yaml) all anchor on a closed keyword set; Make's target syntax has
        # no keyword, so a commented target now needs evidence a prose label cannot supply:
        #   (a) its name is one of the lifecycle targets the `api` rule already names (plus
        #       the GNU standard-target set), e.g. `# all: $(PRG).elf`, `# clean:`;
        #   (b) its name is a file / pattern / variable form (`# %.o: %.c`, `# lib.a: $(OBJS)`,
        #       `# $(TARGET): $(OBJS)`, `# .PHONY: x`) -- not a leading `-` (an option table
        #       like `#  -Wall...: warning level`) and not a trailing `.` (`# e.g.:`);
        #   (c) the next comment line is a commented recipe (`#\t...`), the shape a rule takes
        #       when it is commented out whole: `# install-html: html` / `#\t./install.sh`.
        # In every form the prerequisite list must read as Make prerequisites (bare tokens,
        # variable refs, `|`, an optional `;` recipe) -- a `,`, a `:` (URLs) or a trailing
        # sentence period ends the claim -- and a multi-target rule carries at most three
        # co-targets (`# build parallelizes well and finishes roughly at once:` is a sentence).
        # Form (c) wants a single name, lowercase or file-form (`# vmlinuz is:` + a tab-indented
        # listing is prose; a tab-continued `# NOTE:\t...` paragraph is prose), on a line that
        # is space-indented after the `#` (a tab-indented `#\tavrdude: ...` is a pasted log).
        # A commented assignment cannot start with `-` (`# -mcmodel=medium breaks modules`),
        # and `include` (also `-include` / `sinclude`, the forms the `import` rule reads) needs
        # a path-like argument (`# include the stub's deps` is prose).
        # Known narrowness, deliberate: a commented recipe line on its own (`#\t$(CC) ...`) is
        # not counted -- `#\t` also opens tab-aligned prose paragraphs and pasted tool output.
        "dead_code": re.compile(
            r"^[ \t]*#(?:"
            # -- target forms (a) and (b): name + optional co-targets + `:`/`::` + prerequisites to end of line
            r"[ ]*(?:" + _MK_LIFECYCLE_TARGET + r"|" + _MK_FILE_TARGET + r")(?:[ \t]+" + _MK_TOK + r"){0,3}"
            r"[ \t]*(?:::(?!=)|:(?!:?=))" + _MK_PREREQS + r"$"
            # -- target form (c): any lowercase / file-form name whose next comment line is a commented recipe
            r"|[ ]*" + _MK_PLAIN_TARGET + r"[ \t]*(?:::(?!=)|:(?!:?=))" + _MK_PREREQS + r"\n[ \t]*#[ ]*\t"
            # -- a commented assignment (`# CFLAGS := -O2`) or conditional / include directive
            r"|[ \t]*(?!-)(?:[a-zA-Z0-9_.-]|\+(?!=))+[ \t]*(?::|\?|::)?="
            r"|[ \t]*\b(?:ifeq|ifneq|ifdef|ifndef)\b"
            r"|[ \t]*-?\bs?include[ \t]+[^ \t\n]*[./$]"
            r")",
            re.M,
        ),
        # Structured self-documenting makefile comments typically utilizing a double hash block.
        "doc": re.compile(r"^[ \t]*##[ \t]+[^ \t\n]+", re.M),
        # Testing endpoints natively executing verifications or launching language-specific test suites.
        # #12170: the other runners named as the command (`npx jest`, `vendor/bin/phpunit`).
        "test": re.compile(sh.TEST_SCRIPTS + r"|" + sh.at_command(_LINE, sh.TEST_RUNNERS), re.M),
        # --------------------------------------------------------------------------
        # 3. DOMAIN & ARCHITECTURE (Architectural Style and Abstractions)
        # --------------------------------------------------------------------------
        # Setting explicitly threaded job pipelines, detaching processes to background, or asserting waits.
        "concurrency": re.compile(
            # #12170: `wait` as a command, not in a target's name (`wait-db:`); `a & b` mid-line; `make -C x -j4`, `xargs -0 -P 4`.
            r"|".join((sh.BACKGROUND, sh.PARALLEL, sh.at_command(_LINE, r"(?:wait|parallel|nohup)" + sh.END))),
            re.M,
        ),
        "ui_framework": None,
        "closures": None,
        # Core global state built-in environments spanning the build system.
        "globals": re.compile(r"\$\((?:MAKE|MAKEFLAGS|MAKECMDGOALS|CURDIR|SHELL|PATH|USER|HOME|PWD|\.VARIABLES)\)"),
        "decorators": None,
        "generics": None,
        # High-density text manipulating algorithms native to GNU Make iterating through variable spaces.
        "comprehensions": re.compile(
            r"\$\((?:foreach|filter|filter-out|patsubst|subst|addprefix|addsuffix|words|firstword|lastword|sort|findstring|join)[ \t]+"
        ),
        # Launching explicit calculation boundaries outside the Make environment natively.
        "scientific": re.compile(r"\b(?:bc|expr|awk)\b|\$\(shell[ \t]+expr[ \t]+"),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Extremely dense meta-programming
        # manipulations drastically raising cognitive load during debugging.
        # #12170: `$(shell ...)` runs a program and yields data, not code (#2722, shell.py), so it is not here; a computed
        # variable name (`$(HOST_$(ENV))`) is, as shell's `${!x}`.
        "reflection_metaprogramming": re.compile(
            r"\$\((?:eval|call|value|origin|flavor)[ \t]+|\.SECONDEXPANSION:"
            r"|(?<!\$)\$[({][\w.-]{0,80}\$[({][\w.@%*-]{1,80}[)}][\w.-]{0,80}[)}]"
        ),
        # Linking isolated segments of the graph execution via modular file resolution.
        # #2875 contract C5 (statement position): a tab-initial line is a recipe command in
        # Make's own lexical rules, never a directive -- the fix #844 applied to func_start
        # and _dependency_capture below and deliberately left this rule out of.
        "import": re.compile(r"^[ ]*-?(?:include|sinclude)[ \t]+[^ \t\n]+", re.M),
        # BUG FIX (epic #813/#844): the leading `[ \t]*` allowed a TAB, but
        # a tab-initial line is ALWAYS a recipe command in Make's own
        # lexical rules (never a directive, absent a custom
        # .RECIPEPREFIX) -- same root cause and fix as func_start's fix
        # above. A recipe line whose command happens to be literally
        # named "include"/"sinclude" (e.g. `\tinclude /etc/motd`) was
        # misidentified as a real include directive. Narrowed to `[ ]*`
        # (spaces only), matching func_start's fix. `import` (a sibling,
        # non-gauntlet-scoped rule with the same pattern) deliberately
        # left unfixed, out of the four-gauntlet scope for this issue --
        # same precedent as #843's identical call for yaml.
        "_dependency_capture": re.compile(r"^[ ]*-?(?:include|sinclude)[ \t\n]+([^\s#]+)", re.M),
        # Metadata anchoring authorship and structural domain owners.
        # #2882 contract: C1 the keyed family on `#`; `AUTHOR := x` is a variable (the separator is not `:=`)
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?!(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|(?<=[,;{(])[ \t][ \t]*+(?:\*/|-->)?[ \t]*+$)[ \t]*+[^ \t\n])*+(?:(?<=[,;{(])[ \t])?)(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|@author:?[ \t]+(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$",
            re.I | re.M,
        ),
        # --------------------------------------------------------------------------
        # 4. SPECIALIZED EXTRACTIONS (Sub-Equations and Low-Level/System)
        # --------------------------------------------------------------------------
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:spec-[0-9]+|audit|spec)\]", re.I),
        "ssr_boundaries": None,
        "events": None,
        "dependency_injection": None,
        # Expanding structural blocks dynamically into recipes prior to runtime evaluation.
        "macros": re.compile(r"^[ \t]*define[ \t]+[a-zA-Z0-9_.-]+", re.M),
        "pointers": None,
        "memory_alloc": None,
        "inline_asm": None,
        # --------------------------------------------------------------------------
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # --------------------------------------------------------------------------
        # #12170: `$(info ...)` prints to the console, so the 2026-12-27 rulings make it debug_prints' alone (telemetry counts only a
        # call that records through a logging facility). What a recipe has of those is syslog's `logger`, as shell.py.
        "telemetry": re.compile(sh.at_command(_LINE, r"logger[ \t]+[-\w\"'$]"), re.M),
        # Standard output commands echoing transient debris to the shell execution log.
        # NOTE: bounded to one level of nested $(...) (e.g. "$(info Building $(call name))")
        # instead of a flat [^)\n]* class, which truncated at the first inner ")" and
        # under-captured the real $(info ...) span on realistic nested-call messages.
        # NOTE: also matches echo/printf immediately after a `;` (the common one-liner
        # recipe form "target: deps; echo hi"), not just at true line start -- recipes are
        # frequently written on the same physical line as the target when short.
        # #3641: the blank run and the argument loop are possessive (the loop is deterministic): linear, same matches
        # #12170: an `echo` piped on or written to a file is no print (contract, #9338); `printenv` dumps the environment.
        "debug_prints": re.compile(
            sh.at_command(_RECIPE, sh.PRINTS, capture=False)
            + r"|\$\((?:info|warning)[ \t]++(?:[^()\n]|\([^()\n]*\))*+\)",
            re.M,
        ),
        "explicit_casts": None,
        # System detonators specifically intended to abort the build flow if preconditions are failed natively or via shell.
        # #3641: the blank run and the argument loop are possessive (the loop is deterministic): linear, same matches
        "panics_and_aborts": re.compile(
            # #12170: `false` as the command that fails the recipe, not a value (`ABORT_ON_LINT := false`)
            r"\$\(error[ \t]++(?:[^()\n]|\([^()\n]*\))*+\)|" + sh.at_command(_LINE, r"false" + sh.END),
            re.M,
        ),
        # Temporal duct tape strictly applying forced pausing.
        "thread_sleeps": re.compile(r"\bsleep[ \t]+[0-9]+"),
        "bitwise_ops": None,  # Kept null as Bash pipe IPC limits logic math precision.
        # Explicit locks halting temporal thread races. .
        "sync_locks": re.compile(r"^[ \t]*\.(?:NOTPARALLEL|WAIT)[ \t]*::?|\bflock[ \t]+", re.M),
        # Enforcing strict immutability bounds on state configuration. .
        "immutability_locks": re.compile(r"^[ \t]*override[ \t]+[a-zA-Z0-9_.-]+", re.M),
        # Janitor routines ripping apart build artifacts and cleanly tearing down output paths. .
        # #3641: the flag letters are checked for an `f` by a lookahead, then read once possessively: linear, same
        # matches
        # #12170: `$(RM)` is Make's own `rm -f`; the root itself is high_risk_execution's (C5); the other removals as shell commands.
        "cleanup": re.compile(
            r"|".join(
                (
                    sh.RM_FORCED,
                    r"\$[({]RM[)}](?=[ \t]+[^\s;&|])",
                    sh.PACKAGE_CLEANUPS,
                    sh.DOCKER_TEARDOWNS,
                    sh.at_command(_LINE, sh.REMOVES + r"|" + sh.TRAP_EXIT),
                )
            ),
            re.M,
        ),  # #2888 C1: a clean: target header names the routine (func_start\'s unit); its recipe carries the sites
        # The Vault explicitly hiding scope logic away from external API leakage boundaries. .
        # #2766: `.SILENT:` dropped -- it suppresses command echo (output quieting),
        # not name visibility. `unexport` (hides a variable from child makes) and the
        # target-specific `private` modifier are makefile's genuine non-public
        # markers. See #2872 for the wider m4/makefile visibility questions.
        "encapsulation": re.compile(
            r"^[ \t]*(?:unexport[ \t]+[a-zA-Z0-9_.-]+|[a-zA-Z0-9_.-]+[ \t]*:[ \t]*private[ \t]+)",
            re.M,
        ),
        # Subscribing the file system to continuous native observation hooks.
        # #12170: an installed signal handler is a site (ruling 2026-12-26).
        "listeners": re.compile(r"\b(?:inotifywait|watch)[ \t]+|" + sh.at_command(_LINE, sh.TRAP_LISTENER), re.M),
        # Safety theater actively bypassing execution verifications during a test endpoint invocation.
        "test_skip": re.compile(
            r"\b(?:SKIP(?:_TESTS?)?|XFAIL)[ \t]*=[ \t]*[1TtYy]|\bpytest[ \t]+-k[ \t]+not\b|--skip",
            re.I,
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Makefile Specifics) ---
        # auth_middleware (#3004): contract-level absence. A build DSL: identity
        # and privilege belong to the invoking shell (whose recipes shell.py's
        # contract covers), not the dependency graph.
        "auth_middleware": None,
        # NOTE: `^\s*` (matching `\n` under re.M) is a confirmed real O(n^2) ReDoS on a
        # long run of blank lines with no closing keyword -- each blank-line `^` position
        # re-scans forward through the rest of the run before failing. Swapped for the
        # engine's mandated `^[ \t]*` form (Rule 5), which cannot cross a newline and is
        # therefore bounded to the current line.
        "serialization_parsing": re.compile(r"(?m)^[ \t]*(?:@|-)?(?:tar|unzip|gunzip|jq|sed|awk)\b"),
        "regex_execution": re.compile(r"(?m)\$\((?:filter|filter-out|patsubst)\b|^[ \t]*(?:@|-)?(?:grep|egrep|sed)\b"),
        "time_date_logic": re.compile(r"(?m)\$\(shell[ \t]+date\b|^[ \t]*(?:@|-)?(?:sleep|date)\b"),
        "ipc_rpc_bridges": re.compile(
            r"(?m)\$\(shell\b|^[ \t]*(?:@|-)?(?:curl|wget|ssh|scp|docker|kubectl)\b|"
            + sh.at_command(_LINE, sh.IPC_CLIENTS)
        ),
        # system_config_mutation (#3084): contract-level absence. recipe lines
        # are shell's morphology -- a config-mutating command there is the shell
        # rule's question (deferred there, see #3084).
        "system_config_mutation": None,
    },
}
