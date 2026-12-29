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
from .._shared_patterns import CALLS_OUT_UNSUPPORTED, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

# #12170: a mapping key at a line start, behind any `- ` list markers, and Ansible's collection prefix on a module name.
_KEY = r"^[ \t]*(?:-[ \t]+){0,4}"
_ANSIBLE = r"(?:(?:ansible\.(?:builtin|legacy|posix|windows)|community\.[a-z_]{1,30})\.)"
# Where a step's shell command starts: a line of a block scalar, a list item, or the value of a command key.
_LINE = (
    r"(?<!\\\n)"
    + _KEY
    + r"(?:(?:run|script|before_script|after_script|cmd|command|"
    + _ANSIBLE
    + r"?(?:shell|command|raw))[ \t]*:[ \t]*)?[\"']?"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "YAML CI/CD (GitHub Actions / GitLab CI)",
        "status": "production",
    },
    "extensions": [".yml", ".yaml", ".yamllint"],
    "exact_matches": [
        ".prettierrc",
        ".stylelintrc",
        "clang-format",
        ".clang-format",
    ],
    "discriminators": [
        "docker-compose.yml",
        ".gitlab-ci.yml",
        "kubernetes.yaml",
        "openapi.yaml",
        ".github/workflows",
    ],
    "shebangs": [],
    # #2866 contract (corollary 4): the units `func_start` extracts are
    # pipeline STEPS (`run:`/`script:` blocks, named from an adjacent `name:`
    # key, #2767), and no workflow syntax reaches a step by that name -- a
    # job's steps run in document order, unconditionally. `needs:` references
    # a JOB (`class_start`'s unit), and `steps.<id>.outputs` reads a finished
    # step's outputs through its `id:` attribute without ever causing one to
    # run; neither is an invocation of the extracted unit by its extracted
    # name. TOP-LEVEL property, not a rule (the #2806 language_lens
    # pre-compiler trap).
    "invocation_model": "positional",
    "lexical_family": "line_exclusive",
    # #12170: a lint or policy-scanner suppression is a comment, so it is counted on the raw text.
    "raw_directive_rules": {
        "safety_bypasses": re.compile(
            r"(?m)(?:^|(?<=[ \t]))(?P<hit>#[ \t]*(?:yamllint[ \t]+disable|noqa\b|" + sh.SUPPRESSIONS + r"))"
        ),
    },
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_UNSUPPORTED,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # #12170: Ansible's task keywords decide and repeat too: `when:`, `loop:`, `with_items:`, `until:`.
        "branch": re.compile(
            r"\b(?:if|else|elif|case|for|while)\b"
            r"|"
            + _KEY
            + r"(?:when|until|loop|with_(?:items|dict|list|nested|sequence|together|subelements|indexed_items|flattened"
            r"|first_found|fileglob|file|lines|random_choice))[ \t]*:(?=[ \t]|$)",
            re.I | re.M,
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # BUG FIX (#2753): the rule was narrower than the language on two axes.
        #  1. `with:` is the CALL-SITE argument block (it binds to `uses:`); the
        #     parameter surface a YAML file DECLARES -- the thing every other
        #     language's `args` reads off a `def`/`function`/`sub` line -- is
        #     `inputs:`: `on: workflow_dispatch:`/`workflow_call:` inputs (the
        #     latter being the signature of the reusable-workflow API #2743 added
        #     to the `api` trigger set) and action.yml's top-level `inputs:`.
        #     Neither matched, so a composite action declaring 24 inputs read 0.
        #  2. It counted BLOCKS, not parameters: the old regex consumed the header
        #     through its FIRST key as one match, so a `with:` carrying five inputs
        #     read `args` 1 while every other language records one hit per
        #     parameter.
        # Both are fixed by inverting the shape. A YAML key line means "parameter"
        # or "ordinary config key" purely by what it is nested UNDER (`fetch-depth:
        # 0` is an argument beneath `with:` and a plain setting anywhere else), and
        # that is the enclosing FORM, which no flat pattern can see -- so the rule
        # matches every indented mapping key and the registry-declared
        # `yaml_parameter_block` scope filter (#2674's mechanism, see
        # `_scope_filters` below and detector.py's `_apply_scope_filter`) keeps only
        # the ones whose immediate parent is a parameter block. The epic #813/#843
        # fix this replaces -- tolerating a trailing comment on the block header
        # (`with: # inputs for this action`) -- is preserved inside that filter,
        # which strips a comment before deciding whether a header carries a value.
        "args": re.compile(r"^[ \t]+(?:-[ \t]+)*([a-zA-Z0-9_.-]{1,64}):(?=[ \t]|$)", re.M),
        # #2753: the `args` rule above deliberately matches every indented mapping
        # key; `yaml_parameter_block` is what makes it an argument counter. It walks
        # the file's indentation, skipping block-scalar bodies (a `run: |` shell
        # heredoc that itself contains `with:`/`key: value` lines is text, not
        # structure), and keeps only the keys whose IMMEDIATE parent is a valueless
        # `with:` / `inputs:` / `args:` header -- direct children only, because under
        # `inputs:` the direct children are the parameter NAMES and their own
        # `description:`/`required:`/`default:` keys are that parameter's attributes,
        # not further parameters. See `_yaml_parameter_child_offsets` in detector.py.
        "_scope_filters": {"args": "yaml_parameter_block"},
        "structural_boundaries": re.compile(r"^[ \t]*(?:env|needs|runs-on|steps|strategy|matrix):", re.M | re.I),
        # Executable Logic Anchors: Explicit execution blocks
        # BUG FIX #2767: this rule had no capture group, so `_extract_name` fell
        # back to the matched keyword and EVERY extracted step in every scanned
        # workflow was named `run` -- thirteen identically-named slices in the
        # rosetta shells alone. That kills three things at once: the orphan
        # census (`raw_state_unreferenced` 0.00 against a 2.50 median), the
        # duplicate census (only #1498's body_hash guard stopped thirteen false
        # duplicates), and per-step identity everywhere downstream, where every
        # CI step in `function_data` was a row called `run`.
        #
        # Both major dialects name the step one line above the `run:`, so the
        # name is captured from the adjacent `name:` key when there is one, with
        # a bounded 10-line step-over for the intervening `id:`/`if:`/`env:`/
        # `working-directory:` keys that real steps carry -- the same shape, and
        # the same bound, as the `class_start` rule below.
        #
        # The keyword alternation is capture group 1 and EXCLUDES its own colon:
        # `_closed_literal_capture` only recognises a bare literal alternation
        # (`_ALTERNATION_ONLY` has no `:`), so `(run:|...)` would yield the empty
        # set and quietly drop yaml out of #2728's keyword-bucket exclusion.
        # With the colon outside, an unnamed step still names itself `run` and
        # is now censused consistently with dockerfile's `RUN` -- by derivation
        # from this rule, rather than by accident of the `len(name) > 3` guard
        # that #2768 just removed.
        # ReDoS fix: the intervening-line step-over below is bounded to 10 lines,
        # but the previous form paired a greedy `{0,10}` over an inner alternation
        # whose blank/comment branch (`[ \t]*(?:#.*)?`) can match many ways with a
        # lazy `([^\n]+?)` name and optional trailing comment. On the indentation-
        # safe stream (which blanks string/comment bodies into whitespace-only
        # lines) a `name:` with no `run:`/`script:` within 10 lines made the engine
        # explore that ambiguity exponentially -- a single 14KB CI YAML took 40s+.
        # Now each step-over iteration consumes exactly one whole line via two
        # mutually-exclusive, non-empty-ambiguous branches and the repeat is lazy,
        # so it is linear. Match set is identical on well-formed YAML (verified by
        # parity across 394 real ansible/esphome files' safe-streams).
        # #3641: `(?:-[ \t]*)?` reads the blanks around `-` once; the name runs to the first blank run that opens a
        # `#` comment (what the lazy `*?` found); a blank run is kept whole by its lookahead, so the line is read once.
        "func_start": re.compile(
            r"^[ \t]*(?:-[ \t]*)?(?:(run|script|before_script|after_script):[ \t]*[|>]*"
            r"|name:[ \t]*+((?:[^\n \t]|[ \t]+(?=[^\n \t#]|\n|\Z))*)(?:[ \t]+#[^\n]*)?\n"
            r"(?:[ \t]+[a-zA-Z0-9_-]+:[^\n]*\n|[ \t]*(?:#[^\n]*)?\n){0,10}?"
            r"[ \t]*(?:run|script|before_script|after_script):[ \t]*[|>]*)",
            re.M | re.I,
        ),
        # MISSING-DECLARATION-SHAPE FIX (epic #813/#843): the reusable-workflow-call/
        # container-job detection required `uses:`/`image:` to be the LITERAL FIRST line
        # after the job name -- but real jobs of this shape routinely have other keys
        # (`needs:`, `if:`, `permissions:`, etc.) before `uses:`/`image:`, e.g.
        # `call-workflow:\n  needs: [build]\n  uses: ./reusable.yml`. Added a bounded
        # (max 10, to stay safely linear -- real jobs never have anywhere near that many
        # top-level keys before uses:/image:) step-over for intervening key:value lines.
        # ReDoS fix: same bounded step-over shape as func_start above and the same
        # catastrophic backtracking on the indentation-safe stream when `uses:`/
        # `image:` never arrives within 10 lines. Rewritten identically -- one
        # whole line per iteration via mutually-exclusive branches, lazy repeat.
        # Match set unchanged on well-formed YAML (parity across 393 real files).
        "class_start": re.compile(
            r"^[ \t]*(?:jobs:|workflow_call:"
            r"|[a-zA-Z0-9_-]+:[ \t]*(?:#[^\n]*)?\n(?:[ \t]+[a-zA-Z0-9_-]+:[^\n]*\n|[ \t]*(?:#[^\n]*)?\n){0,10}?[ \t]+(?:uses|image):)",
            re.M | re.I,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # #12170: a failure handler (`rescue:`, `if: failure()`), a runtime assertion or check (Ansible `assert`, `failed_when`,
        # `validate: cmd %s`), the `| default(x)` fallback, a container watchdog (as dockerfile's HEALTHCHECK) and the
        # Kubernetes hardening switches. `failed_when: false` swallows the error: safety_bypasses'.
        "safety": re.compile(
            r"^[ \t]*continue-on-error:[ \t]*false|^[ \t]*permissions:[ \t]*\n(?:[ \t]+(?:contents|id-token|actions|security-events):[ \t]*read)|"
            + _KEY
            + r"(?:rescue[ \t]*:[ \t]*$|if[ \t]*:(?![^\n]{0,200}\bsuccess\(\))[^\n]{0,200}?\bfailure\(\)|"
            + _ANSIBLE
            + r"?assert[ \t]*:[ \t]*(?:$|that=)|failed_when[ \t]*:(?![ \t]*[\"']?(?:false|no)\b)"
            r"|validate[ \t]*:[^\n]{1,200}?%s|[\"']?(?:[\w.-]{1,80}[ \t]*:[ \t])?[^\n]{0,300}?\|[ \t]*default\("
            r"|(?:livenessProbe|readinessProbe|startupProbe|healthcheck)[ \t]*:[ \t]*$(?!\n[ \t]+disable[ \t]*:)"
            r"|(?:readOnlyRootFilesystem|runAsNonRoot)[ \t]*:[ \t]*true\b|allowPrivilegeEscalation[ \t]*:[ \t]*false\b)|(?-i:"
            + r"|".join((sh.STRICT_MODE, sh.CHECKS, sh.FALLBACK, sh.at_command(_LINE, sh.TRAP_SAFETY)))
            + r")",
            re.M | re.I,
        ),
        # Catches the classic curl-to-bash supply chain dropper inside a run block
        # #12170: an ignored task error, a certificate check turned off, a container opened up (as dockerfile's `--privileged`),
        # and a policy scanner's skip annotation.
        "safety_bypasses": re.compile(
            r"^[ \t]*continue-on-error:[ \t]*true|chmod[ \t]+(?:-R[ \t]+)?0?777|"
            + _KEY
            + r"(?:ignore_errors[ \t]*:[ \t]*[\"']?(?:true|yes)\b|failed_when[ \t]*:[ \t]*[\"']?(?:false|no)\b"
            r"|(?:validate_certs|verify_ssl|ssl_verify|gpgcheck)[ \t]*:[ \t]*[\"']?(?:false|no)\b"
            r"|(?:insecureSkipTLSVerify|insecureSkipVerify|insecure_skip_verify|insecure-skip-tls-verify|disable_gpg_check|privileged"
            r"|allowPrivilegeEscalation|hostNetwork|hostPID)[ \t]*:[ \t]*[\"']?(?:true|yes)\b"
            r"|[\"']?checkov\.io/skip\d{0,4}[\"']?[ \t]*:)|(?-i:" + sh.UNCHECKED + r")",
            re.M | re.I,
        ),
        # Owner ruling 2026-12-29 (#12170), over #2878 C4: a recursive delete of any target, the same form in shell/makefile/dockerfile
        # (on a path it is cleanup's too, below).
        "high_risk_execution": re.compile(
            r"\beval\b|\bexec\b|(?-i:"
            # #12170: C1 (b): the Ansible modules that run a command, by full name (a bare `command:` is also a container's
            # key), a bare `shell:` whose value is a command line (`shell: bash` picks an interpreter); `sh -c` in both forms.
            + _KEY
            + r"(?:"
            + _ANSIBLE
            + r"(?:shell|command|raw|script|expect|win_shell|win_command|psexec)[ \t]*:"
            r"|shell[ \t]*:[ \t]+(?![^\n]{0,100}\{0\})(?:[|>][-+]?[ \t]*$|[\"']?[^\s#|>]{1,200}[ \t]+[^\s#])"
            r"|(?:command|entrypoint)[ \t]*:[ \t]*\[[ \t]*[\"'](?:/[\w.-]{1,40}){0,5}/?(?:ba|da)?sh[\"'][ \t]*,[ \t]*[\"']-[a-z]{0,5}c[\"'])|"
            + sh.at_command(_LINE, r"|".join((sh.SUDO, sh.RUNS_TEXT, sh.PRIVILEGED)))
            + r")"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|"
            + sh.TREE_DELETE
            + r"|"
            + sh.SETID
            + r"|^[ \t]*(?:-[ \t]+)?mode[ \t]*:[ \t]*[\"']?(?:0?[2-7][0-7]{3}\b|(?:[ugoa]{0,3}[-+=][rwxXst]{0,6},){0,3}[uga]{0,3}[+=][rwxXt]{0,5}s)",
            re.M | re.I,
        ),
        # #12170: the Ansible modules that move files, HTTP bodies or rows (a bare `copy:` / `template:` only over a `src:` /
        # `dest:` / `url:` / `content:` child: Kubernetes has a `template:` too), and a step's file commands as shell.py.
        "io": re.compile(
            r"\b(?:wget|curl|apt-get|apk|yum)\b|"
            + _KEY
            + r"(?:"
            + _ANSIBLE
            + r"(?:uri|get_url|copy|template|slurp|fetch|unarchive|synchronize|assemble|find|stat|lineinfile|blockinfile|replace"
            r"|git|tempfile|win_copy|win_template|win_get_url|(?:postgresql|mysql|mongodb)_\w{1,30})[ \t]*:"
            r"|(?:get_url|slurp|unarchive|synchronize|lineinfile|blockinfile)[ \t]*:"
            r"|(?:uri|copy|template|fetch|assemble)[ \t]*:[ \t]*(?:\n[ \t]+(?:src|dest|url|content)[ \t]*:|(?:src|dest|url)=)"
            r"|"
            + _ANSIBLE
            + r"?file[ \t]*:[ \t]*(?:\n[^\n]{1,200}){0,6}?(?:\n[ \t]+state[ \t]*:[ \t]*|[ \t]state=)[\"']?(?:directory|touch|link|hard)\b)|(?-i:"
            + r"|".join((sh.FETCHES, sh.at_command(_LINE, sh.FILE_IO + r"|" + sh.ECHO_TO_FILE)))
            + r")",
            re.M | re.I,
        ),
        # Webhook/Workflow triggers
        "api": re.compile(
            # BUG FIX #2730 (api contract): `workflow_call` -- the trigger that
            # makes a workflow callable BY ANOTHER REPOSITORY, i.e. the only
            # one of these that is literally a published interface -- was
            # missing from the trigger set.
            r"^[ \t]*on:[ \t]*(?:#.*)?\n(?:[ \t]*(?:#.*)?\n){0,10}[ \t]+(?:push|pull_request|workflow_dispatch|workflow_call|issues):",
            re.M | re.I,
        ),
        # #12170: Ansible's `set_fact` is its assignment statement.
        "state_mutation": re.compile(
            _KEY + _ANSIBLE + r"?set_fact[ \t]*:|"
            r"^[ \t]*env:[ \t]*(?:#.*)?\n(?:[ \t]*(?:#.*)?\n){0,10}[ \t]+[a-zA-Z0-9_-]+:[ \t]*.*|export[ \t]+[a-zA-Z0-9_]+[ \t]*=",
            re.M | re.I,
        ),
        "dead_code": re.compile(
            r"^[ \t]*#[ \t]*(?:(?:-[ \t]*)?run:|uses:|jobs:|steps:|script:)",  # blanks read once (#3641)
            re.M | re.I,
        ),
        "doc": re.compile(r"^[ \t]*name:[ \t]+.*|^[ \t]*description:[ \t]+.*", re.M | re.I),
        # #12170: the other runners named as the command (`npx jest`, `vendor/bin/phpunit`).
        "test": re.compile(sh.TEST_SCRIPTS + r"|" + sh.at_command(_LINE, sh.TEST_RUNNERS), re.M),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # #12170: an Ansible task sent to the background (`async: 1800`) and the module that awaits it; a step's `cmd &`, `make -j`.
        "concurrency": re.compile(
            r"^[ \t]*strategy:[ \t]*\n[ \t]+matrix:|^[ \t]*concurrency:|"
            + _KEY
            + r"(?:async[ \t]*:[ \t]*[\"']?[1-9{]|"
            + _ANSIBLE
            + r"?async_status[ \t]*:)|(?<=[\w\"')}])[ \t]&[ \t]*$|(?-i:"
            + r"|".join((sh.PARALLEL, sh.at_command(_LINE, r"(?:wait|nohup)" + sh.END)))
            + r")",
            re.M | re.I,
        ),
        "ui_framework": None,
        "closures": None,
        "globals": re.compile(
            r"\$\{\{[ \t]*(?:github|env|runner|secrets)\.[a-zA-Z0-9_]+[ \t]*\}\}|\$[A-Z_]+",
            re.M,
        ),
        "decorators": None,
        "generics": None,
        "comprehensions": None,
        "scientific": None,
        # Catching complex GitHub Expression injection logic
        # #12170: an Ansible variable looked up by a computed name (`lookup('vars', ..)`, `varnames`), as shell's `${!x}`.
        "reflection_metaprogramming": re.compile(
            r"\$\{\{[ \t]*fromJson\(|to[A-Z][a-zA-Z]{0,40}\("
            r"|"
            + _KEY
            + r"[\"']?[^\n]{0,300}?\b(?:lookup|query|q)\([ \t]*\\?[\"'](?:ansible\.builtin\.)?(?:vars|varnames)\\?[\"']",
            re.M,
        ),
        # The Gravity Links: External dependencies
        "import": re.compile(
            r"^[ \t]*(?:-?[ \t]*uses:|image:)[ \t]*(?:(?:#.*)?\n(?:[ \t]*(?:#.*)?\n){0,10}[ \t]*)?(?:[\'\"]?[a-zA-Z0-9_./@:-]+[\'\"]?)",
            re.M | re.I,
        ),
        # BUG FIX (epic #813/#843): the bare capture class required the value to start
        # immediately with an identifier character, so a quoted `uses:`/`image:` value
        # (`uses: "actions/checkout@v4"`, a real -- if less common -- authoring style, e.g.
        # for YAML-lint rules that require consistent scalar quoting) never matched at all,
        # since the leading quote character isn't in the class. Added quoted alternatives
        # (permitting the same identifier charset inside real quotes) alongside the original
        # bare form.
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:-?[ \t]*uses:|image:)[ \t]*(?:(?:#.*)?\n(?:[ \t]*(?:#.*)?\n){0,10}[ \t]*)?"
            r"(?:'([a-zA-Z0-9_./@:-]+)'|\"([a-zA-Z0-9_./@:-]+)\"|([a-zA-Z0-9_./@:-]+))",
            re.M | re.I,
        ),
        # BUG FIX (#2646): the two ecosystems this language definition explicitly
        # targets each carry a standard, single-key ownership field that no existing
        # rule captured -- action.yml's top-level `author:` (sibling of `name:`/
        # `description:`, which `doc` already matches) and OpenAPI's `info.contact:`
        # block (bounded step-over to a nested `name:`/`email:` key, same shape as
        # `api`/`args`/`class_start`'s bounded lookahead over intervening lines, capped
        # at 10 to stay linear). Precedent: jcl's `Author:|Created by:|Maintainer:` and
        # dockerfile's `MAINTAINER|LABEL maintainer=` ownership rules already treat this
        # as real morphology for comparable languages.
        # NOTE: the nested `name:`/`email:` key under a `contact:` block also
        # legitimately satisfies `doc`'s generic `^[ \t]*name:[ \t]+.*` line-match --
        # that's an intentional, expected double-classification (the field really is
        # both a generic "name:" line AND part of an ownership/contact block), not a
        # bug introduced here; `author:` itself has no such overlap since `doc` has no
        # `author:` alternative.
        # #2882 contract: C3 both alternatives capture the value
        # #3641: `(?<![ \t])` -- the lazy name never ends in a blank (the shorter name already matched), so the
        # trailing-blank tail is tried once per blank run; `(?:(?:\*/|-->)[ \t]*)?` reads the blanks once. Linear.
        "ownership": re.compile(
            r"^[ \t]*author:[ \t]+(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$"
            r"|^[ \t]*contact:[ \t]*(?:#.*)?\n(?:[ \t]*(?:#.*)?\n){0,10}[ \t]+(?:name|email):[ \t]*(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.M | re.I,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "hardcoded_secrets": re.compile(
            r"\b(?:password|secret|token|api[_-]?key|client[_-]?secret|private[_-]?key)[ \t]*:[ \t]*[\"'][A-Za-z0-9\-_+/=]{16,}[\"']",
            re.I,
        ),
        # 29. spec_exposure (Spec / Audit Traceability)
        # #2732 asked for the generic bracket-tag rule python/go/java/js share,
        # verbatim, on the reasoning that "spec_exposure never sees the code
        # stream, so YAML's [a, b] flow-sequence syntax cannot FP against it."
        # That premise is wrong, and measuring it is what produced this shape:
        # coding_analysis applies EVERY non-underscore rule to the code stream,
        # and comment_analysis then adds a second pass over the comments -- it
        # supplements the code-stream pass, it does not replace it. Dropped in
        # verbatim, the generic rule scores spec_exposure=1 on a workflow with
        # no comments at all, off `needs: [audit, lint]` alone.
        # YAML is the language where that actually bites: a bracket holding bare
        # unquoted words is ordinary syntax here (flow sequences), not a tag, so
        # the absence was never as arbitrary as it looked. Anchored instead to
        # the comment marker, exactly as this file's own `dead_code` rule is --
        # prism strips `#` comments out of the code stream, so the anchor makes
        # the rule structurally comment-only and the flow-sequence FP impossible.
        # The `\b` after the alternation is a second measured fix: bare `spec`
        # has no boundary in the generic rule, so it matches "specified" and
        # "species" -- 2 of the 3 code-stream hits across 41,815 pool .yml/.yaml
        # files were exactly that (`[specified\n per-machine]` in meson's docs,
        # `[species]` in an elasticsearch test fixture).
        # ReDoS: the prefix class excludes `[` and the body class excludes `]`,
        # so each bounded run has exactly one landing site -- nothing to
        # backtrack over.
        "spec_exposure": re.compile(
            r"^[ \t]*#[^\n\[]{0,200}\[(?:[ \t]*SPEC[ \t]*-[ \t]*\d{1,10}|spec|audit)\b[^\]\n]{0,300}\]",
            re.M | re.I,
        ),
        "ssr_boundaries": None,
        "events": re.compile(
            r"^[ \t]*repository_dispatch:|^[ \t]*schedule:|^[ \t]*(?:-[ \t]*)?cron:",  # blanks read once (#3641)
            re.M | re.I,
        ),
        # Secrets injection
        "dependency_injection": re.compile(r"\$\{\{[ \t]*secrets\.[a-zA-Z0-9_]+[ \t]*\}\}", re.M),
        "macros": None,
        "pointers": None,
        "memory_alloc": None,
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(r"::(?:debug|warning|error)(?:[ \t]|::)", re.M),
        # #12170: an `echo` piped on or written to a file (`>> $GITHUB_OUTPUT`) is no print (contract, #9338); Ansible's `debug`
        # module over its `msg:` / `var:` is one, and `printenv` dumps the environment.
        "debug_prints": re.compile(
            sh.at_command(_LINE, sh.PRINTS, capture=False)
            + r"|"
            + _KEY
            + _ANSIBLE
            + r"?debug[ \t]*:[ \t]*(?:(?:\n[^\n]{1,200}){0,2}?\n[ \t]+(?:msg|var)[ \t]*:|(?:msg|var)=)"
            + r"|"
            + _KEY
            + r"(?:command|entrypoint)[ \t]*:[ \t]*\[[ \t]*[\"'](?:/[\w.-]{1,40}){0,5}/?(?:echo|printf|printenv)[\"']",
            re.M,
        ),
        "explicit_casts": None,
        # GitHub action specific bailout outputs
        "panics_and_aborts": re.compile(
            # #12170: Ansible's `fail` module ends the play for the host.
            r"\b(?:exit[ \t]+[1-9]|kill[ \t]+-[0-9]+)\b|^[ \t]*::error::|"
            + _KEY
            + r"(?:"
            + _ANSIBLE
            + r"fail[ \t]*:|fail[ \t]*:[ \t]*(?:\n[ \t]+msg[ \t]*:|msg=))",
            re.M | re.I,
        ),
        # #12170: Ansible's `pause` for a time and `wait_for` (a timed wait).
        "thread_sleeps": re.compile(
            r"\bsleep[ \t]+[0-9]+\b|"
            + _KEY
            + _ANSIBLE
            + r"?(?:pause[ \t]*:[ \t]*(?:(?:\n[^\n]{1,200}){0,2}?\n[ \t]+)?(?:seconds|minutes)[ \t]*[:=]|wait_for(?:_connection)?[ \t]*:)",
            re.I | re.M,
        ),
        "bitwise_ops": None,
        "sync_locks": None,
        # Strict SHA-1 pinning for immutable security
        "immutability_locks": re.compile(r"@[a-f0-9]{40}\b", re.I),
        # BUG FIX (#2647): ordinary shell-level resource teardown embedded in `run:`/
        # `script:` content -- `rm -rf <non-root-path>`, `docker rm`/`stop`/`down`
        # (hyphenated `docker-compose` and modern space-separated `docker compose`
        # both), bare `kill <pid>` -- matched no existing rule. `high_risk_execution`'s
        # `rm -rf` was root-only until 2026-12-29 (#12170: both count a path); `panics_and_aborts`'s `kill` stays
        # deliberately numbered-signal-only (`kill -9 ...`) -- this rule is the
        # non-root/non-numbered-signal complement, not a re-claim of either.
        # BOUNDARY FIX vs. the issue's illustrative regex: its root-path exclusion
        # (`(?!/(?:[ \t]|$))`) only excluded a bare trailing `/`, so a digit-suffixed
        # root delete (`rm -rf /2`) would have matched BOTH this rule and
        # `high_risk_execution` (which explicitly claims `/` unless followed by a
        # letter -- see that rule's own regression test for the `/2` case). Widened
        # the exclusion to `(?!/(?:[^A-Za-z]|$))` -- the exact complement of
        # `high_risk_execution`'s letter-based split -- so a `/`-rooted path is cleanup's
        # only when a letter follows (`/tmp`, `/var`, a real named directory); every
        # `/`-rooted form `high_risk_execution` claims (bare `/`, `/2`, `/!`, ...) stays
        # excluded here. Also added the `docker compose down` (space, no hyphen) form
        # the issue names in prose but the illustrative regex didn't actually cover.
        # No overlap with `after_script:` either: that keyword is intentionally left to
        # `func_start`'s executable-logic anchor (already covered by existing test
        # coverage) -- this rule keys off the shell verb itself, not the block keyword,
        # so a teardown verb inside an `after_script:` block legitimately double-counts
        # with `func_start` the same way any `run:`/`script:` shell content already
        # double-counts with `branch`/`io`/`high_risk_execution` per this language's own
        # documented philosophy (shell embedded in run:/script: counts like code).
        # #12170: `rm -f`, and the removals shell.py's kin share; Ansible's `state: absent` / `unmounted` removes what the task
        # names, and a block's `always:` opens a guaranteed teardown.
        "cleanup": re.compile(
            r"\brm[ \t]+-r[ \t]+(?![\"']?/(?:[^A-Za-z]|$))\S"
            r"|\bkill[ \t]+(?!-[0-9])\S{1,64}\b|"
            + _KEY
            + r"(?:state[ \t]*:[ \t]*[\"']?(?:absent|unmounted)\b|[^\n]{1,200}?[ \t]state=absent\b|always[ \t]*:[ \t]*$)|(?-i:"
            + r"|".join(
                (
                    sh.RM_FORCED,
                    sh.DOCKER_TEARDOWNS,
                    sh.PACKAGE_CLEANUPS,
                    sh.at_command(_LINE, sh.REMOVES + r"|" + sh.TRAP_EXIT),
                )
            )
            + r")",
            re.M | re.I,
        ),
        "encapsulation": None,
        # #12170: an Ansible handler's `listen: topic` (nginx-like `listen: 8080` is an address), a container's `preStop` hook and
        # an installed trap (ruling 2026-12-26: a shutdown hook is a site).
        "listeners": re.compile(
            r"^[ \t]*webhook:|"
            + _KEY
            + r"(?:listen[ \t]*:[ \t]*[\"']?(?!localhost\b)[A-Za-z_][\w -]{0,100}[\"']?[ \t]*$|preStop[ \t]*:[ \t]*$)|(?-i:"
            + sh.at_command(_LINE, sh.TRAP_LISTENER)
            + r")",
            re.M | re.I,
        ),
        "test_skip": re.compile(r"\|\|[ \t]*true\b|--passWithNoTests\b|\bskipTests\b|--no-audit\b", re.I),
    },
}
