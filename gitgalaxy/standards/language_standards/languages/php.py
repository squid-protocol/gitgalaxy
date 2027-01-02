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
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

from .._shared_patterns import (
    CALLS_OUT_PHP,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    bare_math_call,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS, SETID_CALL

# #12197: timer calls are both thread_sleeps and concurrency (ruling 2026-12-11), so both rules read this one list.
_TIMER_CALLS = (
    r"\bEventLoop::(?:delay|repeat)[ \t]*\(|\b\w{0,20}[lL]oop->(?:delay|repeat)[ \t]*\("
    r"|(?<!function )\bswoole_timer_(?:after|tick)[ \t]*\(|\bTimer::add[ \t]*\(|\bnew[ \t]+\\?Ev(?:Timer|Periodic)\b"
)

# #12190: static-analyser suppressions are comments, counted from the raw text; the string arms consume quoted text
# (one line each).
_PHP_RAW_SUPPRESSIONS = (
    r"(?P<hit>@phpstan-ignore|@psalm-suppress\b|\bphpcs:(?:ignore|disable))[^\n]*"
    r"|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?"
)

DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_PHP_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "PHP 8.5.x / Modern Laravel 11+, Symfony 7+, & PSR-12 Paradigms",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Merged standard suffixes, legacy formats, UI templates (.phtml, .ctp), and CMS "unparsable artifacts" (.module, .inc).
    "extensions": [
        ".php",
        ".phtml",
        ".php3",
        ".php4",
        ".php5",
        ".php7",
        ".php8",
        ".phps",
        ".ctp",
        ".module",
        ".inc",
        ".theme",
        ".install",
        ".profile",
        ".engine",
        ".aw",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless framework CLI entry points that are secretly pure PHP code.
    "exact_matches": ["artisan", "composer.phar", "drush", "wp-cli", "phpunit"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests, and lockfiles to resolve ambiguous files (like .inc).
    "discriminators": [
        ".php",
        "composer.json",
        "composer.lock",
        "phpunit.xml",
        "phpunit.xml.dist",
        "phpcs.xml",
        ".php_cs",
        ".php_cs.dist",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["php", "php-cli", "php-cgi", "hhvm"],
    # #4973: internal discriminator for shared extensions (.inc).
    # PHP code fundamentally operates within an HTML context, requiring execution
    # boundaries (<?php or <?=). A .inc file is PHP only on this positive evidence.
    "internal_discriminator": re.compile(r"<\?(?:php\b|=)", re.I),
    # #4973: the shared .inc extension. PHP is Tier-2 proven by the
    # `internal_discriminator` above or it is not a candidate for these extensions in
    # the Tier-3 lexical scan: a neighbourhood vote cannot confer PHP with no PHP
    # marker, and its broad rules do not outscore rival claimants (C/C++/Fortran/Assembly).
    # #11125: `.install`, `.profile`, `.module`, `.engine` and `.theme` are Drupal's PHP suffixes and generic suffixes
    # elsewhere (debian's `libfoo.install`, a shell `y.profile`), so they need the same proof.
    "extensions_needing_discriminator": [".inc", ".install", ".profile", ".module", ".engine", ".theme"],
    # #10715: `use function A\B\helper` names a declaration of namespace `A\B`, whatever file or directory
    # holds it (PSR-4 maps classes, not functions). The namespace header (group 1, empty for a global `namespace {` block) is the
    # only evidence, and only a token spelled with the separator is looked up (never a `require` path).
    "imports_may_name_declaration": True,
    "import_declaration_separator": "\\",
    # #10716: a path built from the script's own directory (`__DIR__ . '/x.php'`, `dirname(__FILE__, 2) . '/x'`,
    # `__DIR__ . DIRECTORY_SEPARATOR . 'x.php'`) names exactly one file, recorded as `__DIR__/...`. Groups: the
    # `dirname(` openers, the constant, their closers (with levels), the concatenated pieces. A variable, another
    # constant or an interpolated string does not match. Every repetition is bounded and delimiter-led: linear.
    "import_script_dir_expression": re.compile(
        r"((?:dirname[ \t]{0,8}\([ \t]{0,8}){0,8})(__DIR__|__FILE__)"
        r"((?:[ \t]{0,8}(?:,[ \t]{0,8}[1-9][ \t]{0,8})?\)){0,8})"
        r"((?:[ \t]{0,8}\.[ \t]{0,8}(?:'[^'\\$\n]{0,300}'|\"[^\"\\$\n]{0,300}\"|DIRECTORY_SEPARATOR)){1,12})",
        re.I,
    ),
    "package_header_capture": re.compile(
        r"^[ \t]*(?:<\?php[ \t]+)?namespace(?![\w\\])(?:[ \t]+([\w\\]{1,300}))?[ \t\r]*(?=[;{]|$)", re.M | re.I
    ),
    # UPGRADED: Maps to Family 6 (Polyglot)
    # Rationale: PHP fundamentally operates within an HTML context, requiring the parser
    # to explicitly hunt for <?php execution boundaries. It also supports multiple
    # comment styles (//, #, and /* */).
    "lexical_family": "standard_block",
    "calls_out_receiver_types": True,  # #11127: core/receiver_types.py, PhpIndex
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_PHP,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "foreach",
                "isset",
                "empty",
                "elseif",
                "array",
                "unset",
                "use",
                "fn",
                "die",
                "exit",
                "list",
                "declare",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Control flow. Includes modern match expression. EXCLUDES throw (Error Exits).
        # BUG FIX (#2541): the bare ternary `\?` alternation matched the `?`
        # inside PHP's own tag syntax -- `<?php`, `<?=` (short echo), and `?>`
        # -- so every PHP file recorded branch >= 1 from its open tag alone.
        # Excluded via tag-shape guards on the `?` alternations: `(?<!<)`
        # blocks a `?` directly after `<` (all open-tag forms, incl. the bare
        # `<?` short tag) and `(?!>)` blocks a `?` directly before `>` (the
        # close tag). Real ternaries (`$a ? $b : $c`, Elvis `?:`) and
        # null-coalescing `??`/`??=` are unaffected: no valid PHP operator
        # use of `?` sits immediately after `<` or immediately before `>`.
        "branch": re.compile(
            r"(?<!\$)(?<!->)(?<!::)\b(if|else|elseif|switch|case|default|foreach|for|while|do|match)\b|(?<!<)\?\?|"
            # A lone `?` is a ternary. `?->`, `?Type $x`, `): ?Type` and `const ?Type X` choose no path (#12183).
            r"(?<!<)(?<!:)(?<!:\s)(?<!\bconst )\?(?!>|->|\\?[A-Za-z_][\w\\]{0,200}\s{0,20}(?:&\s{0,5}|\.\.\.\s{0,5})?\$)"
        ),
        # #12170: the word forms, before a value, a call or an exit: `fopen(..) or die(..)`, `$a and $b`
        "short_circuit": re.compile(
            r"&&|\|\||(?<=[\w)\]'\"\s])(?<![$>:])\b(?i:and|or)\b(?=\s{1,40}(?:[$!(]|\\?[A-Za-z_]\w{0,60}(?:::\w{1,60})?\(|(?i:die|exit|throw|return"
            r"|print|echo|continue|break)\b))"
        ),
        # 2. args (Calls & Signatures With Arguments)
        # Signatures for functions and arrow functions. Bounded to prevent ReDoS.
        # #1209: parameter-list span wrapped in its own capture group (was
        # only reachable via group(0), the whole match including the
        # "function"/"fn"/name prefix) so detector.py's counter isolates
        # just "(...)" -- the whole-match fallback overcounted every
        # zero/one-arg signature by +1 the same way Python's did (#1199).
        # Name group added too, purely so existing extraction tests keep
        # passing.
        "args": re.compile(
            r"(?<!\$)(?<!->)(?<!::)\b(?:function|fn)[ \t\n]*(?:&[ \t\n]*)?(?:/\*.*?\*/[ \t\n]*){0,3}([a-zA-Z_\x80-\U0010ffff][a-zA-Z0-9_\x80-\U0010ffff]*)?[ \t\n]*(\((?:(?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|\((?:(?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|\((?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")*\))*\))*\))",
            re.M | re.I,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (encapsulation) and const/readonly (Immutability).
        "structural_boundaries": re.compile(
            r"(?<!\$)(?<!->)(?<!::)\b(namespace|use|class|interface|trait|enum|function|return|yield|declare|require|require_once|include|include_once|as|implements|extends|clone|new|goto|break|continue)\b"
        ),
        "func_start": re.compile(
            r"(?:^|(?<!->)(?<!::)[^a-zA-Z0-9_$])(?:#\[(?:[^\]\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")*\][ \t\n]*){0,10}"
            r"(?:(?:public|protected|private|static|final|abstract)[ \t\n]+){0,5}"
            r"(?<!->)(?<!::)\bfunction[ \t\n]+(?:&[ \t\n]*)?(?:/\*.*?\*/[ \t\n]*){0,3}([a-zA-Z_\x80-\U0010ffff][a-zA-Z0-9_\x80-\U0010ffff]*)[ \t\n]*(?=\()",
            re.M | re.I,
        ),
        "class_start": re.compile(
            r"^[ \t]*(?:#\[(?:[^\]\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")*\][ \t\n]*){0,10}"
            r"(?:(?:abstract|final|readonly)[ \t\n]+){0,3}(?:class|interface|trait|enum)[ \t\n]+(?:/\*.*?\*/[ \t\n]*){0,3}(?!(?:extends|implements)\b)([a-zA-Z_\x80-\U0010ffff][a-zA-Z0-9_\x80-\U0010ffff]*)(?![a-zA-Z0-9_\x80-\U0010ffff])",
            re.M | re.I,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        "safety": re.compile(
            r"\b(try|catch|finally|declare\s*\(\s*strict_types[ \t]*=\s*1\s*\)|readonly|Throwable|Exception|assert|isset|empty|is_null|instanceof)\b|\?\?|\?->|#\[Override\]"
            # #12186 (keyword depth V4): input filtering, type and value checks, error-status reads, failure handlers
            # and memory zeroing. Calls only: not a method, and not the name a `function` declares.
            r"|(?<![\w$>:])(?<!function )(?:(?:filter_var|filter_input)(?:_array)?|set_(?:error|exception)_handler"
            r"|sodium_memzero|array_key_exists|json_validate|json_last_error(?:_msg)?|preg_last_error(?:_msg)?|ctype_[a-z]{2,8}"
            r"|is_(?:nan|finite|infinite|array|string|int|integer|long|bool|float|double|numeric|object|callable|iterable"
            r"|countable|scalar|resource|a|subclass_of))(?=[ \t]{0,20}\()"
        ),
        # 7. safety_bypasses (Unsafe Constructs: error suppression, eval, loose equality)
        # Error suppression, dangerous eval, and loose equality.
        # (?<![=!]) on the == branch: without it, `===`/`!==` (strict
        # equality/inequality, explicitly SAFE per this language's own
        # `safety` rule above) both still matched via their trailing `==`
        # substring at a shifted offset -- same bug found in javascript.
        # #11125: `@` counts only where it can be the error-suppression operator (`@$x`, `@$a['k']`, `@f()`,
        # `@\f()`, `@new`). Not after a word character, `@`, a quote or `/` (emails, `'@media'`, `/@scope/`), and not
        # an `@NAME@` build placeholder.
        "safety_bypasses": re.compile(
            r"(?<![\w@'\"/])@(?![a-zA-Z_]\w{0,80}@)(?:\\?[a-zA-Z_\x80-\U0010ffff]|\$)"
            r"|\b(unserialize|extract|parse_str|phpinfo)\b|error_reporting\s*\(\s*0\s*\)|(?<![=!])==(?!=)|!=(?!=)"
            # #12190: an empty `catch`, and an error or exception handler that does nothing
            r"|\bFFI::cast[ \t]*\("
            r"|\bcatch[ \t\n]{0,40}\([^()]{0,200}\)[ \t\n]{0,40}\{[ \t\n]{0,200}\}"
            r"|\bset_(?:error|exception)_handler[ \t\n]{0,40}\([ \t\n]{0,40}(?:static[ \t]+)?"
            r"(?:fn[ \t]*\([^()]{0,120}\)(?:[ \t]*:[ \t]*\??\w{1,40})?[ \t]*=>[ \t]*(?:true|null)\b"
            r"|function[ \t]*\([^()]{0,120}\)(?:[ \t]*:[ \t]*\??\w{1,40})?[ \t\n]{0,40}\{[ \t\n]{0,40}"
            r"(?:return[ \t]+true[ \t]*;[ \t\n]{0,40})?\})"
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Shell execution and process killers. EXCLUDES prints (Phase 5).
        # #2878 contract C2: call form, and a backtick command sits at expression position (the
        # crucible's backticks were MySQL identifier quotes inside SQL strings); eval/exit/die join.
        "high_risk_execution": re.compile(
            r"\b(?:exec|shell_exec|system|passthru|proc_open|popen|pcntl_exec|eval|die|exit)\s*\(|(?<![\$"
            + ID_CONTINUE
            + r"])(?:exit|die)\s*;|(?:^|[=(,;{]|\breturn|\becho)[ \t]*`[^`\n]+`"
            r"|\bFFI::(?:cdef|load|scope)[ \t]*\(|(?<![\w>:$])(?<!function )(?:dl|posix_kill|proc_terminate|pcntl_fork|create_function)[ \t]*\(|->[ \t]*(?:flush(?:All|DB|all|db)|dropDatabase)[ \t]*\("
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?:->|::)[ \t]*(?:deleteDirectory|deleteDir|cleanDirectory)[ \t]*\(|\$wp_filesystem->(?:delete|rmdir)[ \t]*\("
            + ARGS
            + r",[ \t]*true\b"
            r"|" + SETID_CALL +
            # #12189: privilege change, a world-writable mode, a debugger trap, process libraries, a whole-schema drop.
            r"|(?<![\w>:$])(?<!function )(?:posix_(?:setuid|seteuid|setgid|setegid)|chroot|xdebug_break)[ \t]*\("
            r"|(?<![\w>:$])(?<!function )chmod[ \t]*\([^;{}\n]{0,200}?,[ \t]*0[0-7]{2}[2367]\b"
            r"|\bnew[ \t]+(?:\\?Symfony\\Component\\Process\\)?Process[ \t]*\("
            r"|\bProcess::(?:run|start|pipe|pool|concurrently|fromShellCommandline)[ \t]*\("
            r"|(?:->|::)[ \t]*(?:dropAllTables|dropAllViews|dropDatabaseIfExists)[ \t]*\(",
            re.M,
        ),
        # 9. io (I/O & Network Boundaries)
        # #8863 (io contract: data moving between the program and a system outside its runtime): a CALL of a file, stream,
        # socket, curl or database-driver function, or `new PDO` / `new mysqli`, or a static `PDO::method(` call (the keyword-rosetta plant; `PDO::ATTR_*` is a constant, not a call). Measured on the pinned crucible, the old
        # bare words counted a `header` in a comment or name, `\PDO::ATTR_*` constants, `PDO $pdo` hints and `$_GET` reads
        # (a variable read is not an operation; whether a request superglobal is io is a question on #8863), and missed
        # `unlink` / `mkdir` / `scandir` / `opendir` / `readdir` / `touch`. A method of the same name (`$f->copy()`) is not the function.
        "io": re.compile(
            r"(?<![>:$\w])(?:fopen|fread|fwrite|fputs|fgets|fgetc|fgetcsv|fputcsv|fscanf|file_get_contents|file_put_contents"
            r"|file|readfile|fpassthru|unlink|rename|copy|mkdir|rmdir|touch|tempnam|tmpfile|scandir|glob|opendir|readdir"
            r"|fsockopen|pfsockopen|stream_socket_client|stream_socket_server|stream_get_contents|curl_exec|move_uploaded_file"
            r"|readline|mysqli_connect|mysqli_query|pg_connect|pg_query"
            # #12184: the sockets, streams, zlib, FTP, mail and database-driver families.
            r"|socket_(?:create|connect|accept|read|write|recv|recvfrom|recvmsg|send|sendto|sendmsg)"
            r"|stream_(?:copy_to_stream|get_line|socket_accept|socket_recvfrom|socket_sendto)"
            r"|gzopen|gzread|gzwrite|gzgets|gzgetc|gzputs|gzfile|readgzfile|curl_multi_exec|mail|mb_send_mail"
            r"|ftp_(?:connect|ssl_connect|login|get|fget|put|fput|nb_get|nb_put|append|delete|rename|mkdir|rmdir|nlist|rawlist)"
            r"|mysqli_(?:real_connect|real_query|multi_query|execute_query|stmt_execute)"
            r"|pg_(?:pconnect|query_params|execute|send_query)|oci_(?:connect|pconnect|execute)"
            r"|parse_ini_file|simplexml_load_file|hash_file|md5_file|sha1_file)[ \t]*\("
            # #12184: `->query(` / `->exec(` only over literal SQL: the names alone are a query builder's too.
            r"|->[ \t]{0,4}(?:query|exec)[ \t]{0,4}\([ \t\n]{0,40}[\"'][ \t\n]{0,40}"
            r"(?i:SELECT|INSERT|UPDATE|DELETE|REPLACE|CREATE|ALTER|DROP|WITH|SHOW|CALL|TRUNCATE)\b"
            r"|\bnew[ \t]+\\?(?:PDO|mysqli)\b"
            r"|(?<![>:$\w])\\?PDO::\w+[ \t]*\("
        ),
        # 10. api (Public / Exported Surface)
        # Exposed surface. Explicit public markers + attribute routes.
        # BUG FIX #2730 (api contract): a bare `\bpublic\b` counted the
        # access modifier ANYWHERE in the code stream -- inside a string
        # literal, a `switch` case, a dotted name -- not only where it
        # declares something. The alternatives below anchor it to the
        # declaration it modifies, per docs/api_rule_contract.md ("a
        # declaration that makes a named function or type visible outside
        # this file"). Every quantifier is bounded (Rule 5) and the modifier
        # stepper is `{0,5}`, not `*`, so the `[ \t\n]+`-separated
        # alternation cannot nest unboundedly (the ReDoS shape swift's `open`
        # alternative was already written against).
        # PHP always follows the modifier with `function`, `const`, a `$`
        # property (optionally typed), or another modifier. Measured: 1153
        # crucible matches before, 1146 after -- the seven dropped were a
        # `$public` variable, a `'path.public'` container key and a
        # `->public` property read.
        "api": re.compile(
            r"\bpublic[ \t\n]+(?:(?:static|final|abstract|readonly)[ \t\n]+){0,4}"
            r"(?:function\b|const\b|\$["
            + ID_START
            + r"]|\??[\\A-Za-z_]["
            + ID_CONTINUE
            + r"\\|]*[ \t\n]+\$["
            + ID_START
            + r"])"
            # #9468: an attribute may be namespace-qualified (`#[\App\Route]`); the last segment is the name.
            r"|#\[(?:\\?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*\\)*(?:ApiResource|Route|Get|Post|Put|Delete|Patch)\b[^\]]{0,600}\]"
            # #10807: public by default (corollary 3): a named type has no access modifier, and a function at
            # column 0 is global. An unmarked method is not counted.
            r"|^[ \t]*(?:(?:abstract|final|readonly)[ \t\n]{1,40}){0,3}(?:class|interface|trait|enum)[ \t]{1,20}"
            r"["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]{0,200}(?=[ \t]{0,20}(?:[{:]|$)|[ \t\n]{1,40}(?:extends|implements)\b)"
            r"|^function[ \t]{1,20}&?[ \t]{0,20}[" + ID_START + r"][" + ID_CONTINUE + r"]{0,200}[ \t]{0,20}\(",
            re.M,
        ),
        # 11. flux (State Mutation)
        # Mutation of state. Variable reassignments and array mutators.
        # QUADRATIC BLOWUP FIX: the optional `(?:\w+)?` before the
        # required-but-often-absent `->`/`::` was unbounded with no
        # preceding \b anchor -- O(n^2) on a long run of word characters
        # with neither token present. Bounded to {1,100}.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # PHP has no declaration syntax for locals, so every assignment statement is a write
            # (contract corollary 1's fallback). `global $x` is the `globals` rule's token
            # (corollary 4) and `&$x` a reference declaration -- neither writes. `==`,
            # `===` and `=>` are excluded.
            # #11125: a parameter default and a property / `static` initializer ARE declarations: a
            # `$x` straight after a type or modifier word is one (`?string $x = null`,
            # `private $x = []`; `return $x = v` and friends are not), and so is a plain `=` to a
            # constant-shaped value followed by `,` or `)` (`function f($a = 1, $b = [])`).
            # the `$` leads so the scan can skip to it; the look-behinds therefore end in it
            r"\$(?:(?<![A-Za-z0-9_][ \t]\$)(?<![A-Za-z0-9_][ \t][ \t]\$)(?<![A-Za-z0-9_][ \t][ \t][ \t]\$)"
            r"|(?<=\breturn \$)|(?<=\belse \$)|(?<=\becho \$)|(?<=\bprint \$)|(?<=\byield \$)|(?<=\bor \$)|(?<=\band \$)"
            r"|(?<=<\?php \$))"
            r"[a-zA-Z_\x80-\U0010ffff][a-zA-Z0-9_\x80-\U0010ffff]*"
            # the name never backtracks: a no-break space is both a name byte and `\s`, which is quadratic
            r"(?![a-zA-Z0-9_\x80-\U0010ffff])"
            # an index may hold one more level of brackets (`$a[$b['k']] = v`)
            r"(?:\[(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){0,80}\])*\s*"
            r"(?:(?:\*\*|<<|>>|\?\?|[-+*./%&|^])=(?![=>])"
            r"|=(?![=>])(?!\s{0,40}(?:-?\d[\d_.]{0,40}|'(?:[^'\\\n]|\\.){0,200}'|\"(?:[^\"\\\n]|\\.){0,200}\"|\[[^\[\]\n]{0,200}\]"
            r"|array\([^()\n]{0,200}\)|[\\A-Za-z_][\\\w]{0,200}(?:::\w{1,100})?)\s{0,40}[,)]))"
            # a `for` initializer (`for ($i = 0, $n = count($a); ...`) is followed by `,` and still writes
            r"|(?<![>:$\w])for[ \t]*\([ \t]*\$[a-zA-Z_\x80-\U0010ffff][a-zA-Z0-9_\x80-\U0010ffff]*[ \t]*=(?![=>])"
            r"|(?:["
            + ID_CONTINUE
            + r"]{1,100})?(?:->|::)(?:\$?[a-zA-Z_\x80-\U0010ffff][a-zA-Z0-9_\x80-\U0010ffff]*|\{[^{}\n]{0,80}\})"
            r"(?:\[(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){0,80}\])*[ \t]*(?:[-+*./%&|^]|\?\?)?=(?![=>])"
            # #12170: `unset($a[$k])` takes an entry out of a live array (owner 2026-12-26; cleanup contract C5b)
            r"|(?<![>:$\w])unset[ \t\n]*\([ \t\n]*\$\w{1,80}(?:(?:->|::\$?)\w{1,80}){0,6}[ \t]*\["
            # #11125: destructuring (`list($a, $b) = v`, `[$a, $b] = v`)
            r"|(?<![>:$\w])list[ \t]*\([^()\n]{0,200}\)[ \t]*=(?![=>])"
            r"|(?:^|[;{}])[ \t]*\[[ \t]*(?:,[ \t]*)?&?\$(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){0,200}\][ \t]*=(?![=>])"
            # #11125: every core function that changes an array in place; a method or a declaration of
            # the same name (`->sort(`, `function sort(`) is not one. `unset` is `cleanup`'s (corollary 4).
            r"|(?<![>:$\w])(?<!function )(?:array_(?:push|pop|shift|unshift|splice|multisort)"
            r"|(?:[ak]r?|r|u[ak]?)?sort|nat(?:case)?sort|shuffle)[ \t]*\("
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*\$",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # BUG FIX: the `function|class|namespace|use|if|foreach`
        # keyword check only ran after `/*` (the rare block-comment
        # form) -- a commented-out declaration using `//` (PHP's
        # standard, far more common single-line comment style, e.g.
        # `// function foo() {}`) never matched at all. Applied the
        # same keyword check to both comment styles.
        # #7207: a keyword-led comment counts only with a statement's shape (`;{}`, `(...)`, an assignment, a quote /
        # `$` argument, or a bare `class|namespace|function Name`); a lone `// ;` / `// }` and a commented `$var ...`
        # expression still count.
        "dead_code": re.compile(
            r"//[ \t]*[;{}][ \t]*(?m:$)"
            r"|(?:#|//)[ \t]*\$\w+[ \t]*(?:[-+*/.%?]?=(?![=>])|->|\[|\(|;)|"
            + commented_keyword_statement(
                "function|class|namespace|use|if|foreach",
                extra=r"[ \t]+\$"
                r"|(?:(?<=class)|(?<=namespace)|(?<=function))[ \t]+[\w\\]+"
                r"(?:[ \t]+(?:extends|implements)[ \t]+[\w\\, ]+)?[ \t]*(?:\*/[ \t]*)?(?m:$)",
            )
            + "|"
            + commented_keyword_statement("echo|print|return|var_dump", block=False, extra=r"[ \t]+[\"'$]")
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: pair `/**` with its closing `*/` into one bounded
        # (0,15000 chars) non-greedy span so a PHPDoc block counts once, not
        # once per tag inside it (the #2658 shape). Bare tags stay last so a
        # tag outside any doc block still counts.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|@param|@return|@throws|@var|@deprecated|@property|@method"
        ),
        # 14. test (Testing & Assertions)
        "test": re.compile(
            # #2852 contract C3: everyday words anchor to their call form; ->test( is an ordinary method
            # call (Twig's Token.test) and $mock an ordinary variable, measured in the crucible
            # #11121: PHPUnit declarations and fixtures
            # (not private, with a body: an interface's `function tearDown($status);` declares no test)
            r"(?<!private )\bfunction\s+&?(?:test[A-Z0-9_]\w*"
            r"|setUp|tearDown|setUpBeforeClass|tearDownAfterClass)\s*\((?=[^;{]{0,400}\{)"
            r"|#\[(?:Test|Before|After|BeforeClass|AfterClass)\]"
            # #11121: PHPUnit's Assert vocabulary on the test case. A project's own `$this->assertValidState()`
            # is a runtime guard (C1), so the names are spelled out, never `assert\w*`
            r"|(?:\$this->|\b(?:self|static|Assert|TestCase)::)(?:assert(?:"
            r"(?:Not)?(?:Contains\w*|Count|Empty|Equals\w*|False|InstanceOf|Null|Same(?:Size)?|True|RegExp)"
            r"|Array(?:NotHasKey|HasKey|Subset|sAre\w+|IsEqualTo\w+|IsIdenticalTo\w+)|IsList|Finite|Infinite|Nan|That"
            r"|Is(?:Not)?(?:Array|Bool|Callable|ClosedResource|Float|Int|Iterable|Numeric|Object|Readable|Resource"
            r"|Scalar|String|Writable)|(?:Greater|Less)Than(?:OrEqual)?|(?:DoesNotMatch|Matches)RegularExpression"
            r"|Object(?:Not)?(?:Equals|HasAttribute|HasProperty)|String(?:Not)?(?:Contains|Equals|Matches|Starts|Ends)\w*"
            r"|(?:Directory|File|Json|Xml)\w*)|fail|markTestSkipped|markTestIncomplete"
            r"|expect(?:Exception(?:Message(?:Matches)?|Code|Object)?|Output(?:String|Regex)|NotToPerformAssertions"
            r"|(?:Deprecation|Error|Notice|Warning)(?:Message(?:Matches)?)?))\s*\("
            # #11121: mock builders and stubbing words. One chain is one hit, so each takes the rest of its
            # statement (bounded; it stops at `;` and at a closure's brace)
            # (a builder takes the class name: Laravel's Facade has its own argument-less `static::createMock()`)
            r"|(?:(?:\$this->|\b(?:self|static)::)(?:(?:create(?:Mock|Stub|PartialMock|ConfiguredMock|ConfiguredStub"
            r"|MockForIntersectionOfInterfaces|StubForIntersectionOfInterfaces|TestProxy)|getMockBuilder"
            r"|getMockForAbstractClass|getMockForTrait|getMockFromWsdl)(?!\s*\(\s*\))|prophesize)"
            r"|->(?:expects|willReturn\w{0,30}|willThrowException|should(?:Not)?(?:Receive|HaveReceived)"
            r"|should(?:Not)?BeCalled\w{0,30}))\s*\([^;{}]{0,400}"
            r"|\b(?:PHPUnit|TestCase|assertSame|assertEquals|assertTrue|assertFalse)\b"
            r"|\b(?:mock|spy|expects|toBe)\s*\(|(?<!->)\b(?:test|it)\s*\("
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # BUG FIX: `go\(` ends on `(` (non-word), so the shared
        # trailing \b only fired when a word char immediately followed
        # the paren -- never true for the zero-argument form (`go();`).
        "concurrency": re.compile(
            # #12170: starting, scheduling or awaiting work. A namespace name and a generator's `yield` do neither.
            r"\bnew[ \t]+\\?(?:Fiber|(?:[\w\\]{1,60}\\)?(?:Promise|Deferred))\b|\bFiber::suspend\b|\$\w{0,30}[fF]iber->(?:start|resume)[ \t]*\(|\bcurl_multi_exec[ \t]*\(|\bpcntl_fork[ \t]*\(|(?<![\w>:$])(?<!function )(?:go|async)[ \t]*\("
            r"|\b(?:Coroutine|Timer)::(?:create|run|go|after|tick)[ \t]*\(|\bLoop::(?:add(?:Periodic)?Timer|futureTick|delay|repeat|defer)[ \t]*\("
            r"|(?<!function )\bawait(?:All|Any|AnyN|First)?[ \t]*\(|\bHttp::pool[ \t]*\(|->(?:get|post|put|patch|delete|request|send)Async[ \t]*\("
            r"|\b\w{1,60}Job::dispatch\w{0,20}[ \t]*\(|(?<![\w>:$])dispatch[ \t]*\([ \t]*new\b|\b(?:Bus::dispatch|Queue::(?:push|later))\w{0,12}[ \t]*\(|"
            + _TIMER_CALLS
        ),
        # 16. ui_framework (UI / View Components)
        # BUG FIX: `view\s*\(`/`render\s*\(` both end on `(` (non-word),
        # so the shared trailing \b only fired when a word char
        # immediately followed the paren -- never true for the common
        # real call shape `view("index")`, where a quote follows.
        "ui_framework": re.compile(
            r"\b(?:renderView|extends\s+Controller|Blade::|Twig\\Environment)\b"
            # #12170: `$formatter->render($invoice)` fills in text: a `render` call counts bare or on `$this`, on a
            # receiver named like a view, or with a template name; a method's definition still counts.
            r"|\bview\s*\(|(?<!->)(?<!::)\brender\s*\("
            r"|(?i:\$this->|parent::|getView\(\)->|(?:\$|->)\w{0,40}(?:twig|view|template|tpl|page|layout|widget|block|form|blade"
            r"|component|controller|breadcrumbs|select|input|button|menu|modal)->)render\s*\(|(?:->|::)render\s*\(\s*['\"]"
            # #12170: Livewire and Blade components by their full name (Yii's plain `extends Component` is any service),
            # and the WordPress screens, boxes and widgets.
            r"|\bextends\s+\\?(?:Livewire|Illuminate\\View)\\Component\b|\bextends\s+\\?WP_Widget\b"
            r"|(?<![\w>:$])(?<!function )(?:wp_add_dashboard_widget|add_meta_box|add_menu_page|add_submenu_page|add_options_page"
            r"|add_settings_field|add_settings_section|register_widget|register_sidebar|dynamic_sidebar|register_block_type"
            r"|get_template_part)\s*\("
            # #12206: Filament's `::make`, Yii's widgets, PHP-GTK and the Symfony form builder.
            r"|\b(?:TextInput|Textarea|Select|Checkbox|CheckboxList|Toggle|ToggleButtons|Radio|DatePicker|DateTimePicker|TimePicker"
            r"|FileUpload|RichEditor|MarkdownEditor|Repeater|ColorPicker|KeyValue|TagsInput|Placeholder|TextColumn|IconColumn"
            r"|ImageColumn|BadgeColumn|ToggleColumn|SelectColumn|CheckboxColumn|ColorColumn|SelectFilter|TernaryFilter|TextEntry"
            r"|Section|Fieldset|Grid|Tabs|Wizard|Card|EditAction|DeleteAction|CreateAction|ViewAction|BulkAction|DeleteBulkAction"
            r"|BulkActionGroup)::make\s*\("
            r"|\b(?:GridView|ListView|DetailView|ActiveForm|Nav|NavBar|Breadcrumbs|Menu|Modal|Tabs|Alert|LinkPager|Pjax|DatePicker"
            r"|Dropdown|ButtonDropdown|Carousel|Accordion|Progress|Select2)::(?:widget|begin)\s*\("
            r"|\bnew[ \t]+\\?Gtk[A-Z]\w{0,60}(?=[ \t]*[(;])|\bGtk::(?:main|main_quit|init)\s*\("
            r"|->(?:pack_start|pack_end|show_all|set_markup)\s*\("
            r"|(?i:label|button|btn|entry|window|dialog)->(?:set_text|set_label|set_title)\s*\("
            r"|->add\(\s{0,40}['\"]\w{1,60}['\"]\s{0,10},\s{0,40}[\w\\]{0,120}Type::class|->createForm(?:Builder)?\s*\("
            r'|@(?:if|foreach|yield|section|extends)\b|@(?:include|livewire|component)[ \t]*\(|<\?=|echo\s+[\'"]<|\{\{[^}]*\}\}|\{%[^%]{0,2000}%\}'
        ),
        # 17. closures (Closures / Anonymous Functions)
        "closures": re.compile(r"\b(?:function\s*\([^)]*\)\s*(?:use\s*\([^)]*\)\s*)?\{|fn\s*\([^)]*\)[ \t]*=>)"),
        # 18. globals (Global / Shared State)
        # BUG FIX: the leading \b before `$_SERVER`/`$_SESSION`/
        # `$_ENV`/`$GLOBALS` requires a word char immediately before
        # the `$` -- never true in real PHP, where a superglobal is
        # always preceded by whitespace, `=`, `(`, or a line start
        # (all non-word). All 4 of PHP's most common superglobal
        # accesses never matched at all. `$` is unambiguous as a
        # start anchor on its own; no leading \b was needed.
        "globals": re.compile(r"(?:\$_SERVER|\$_SESSION|\$_ENV|\$GLOBALS)\b|\bglobal\s+\$", re.I),
        # 19. decorators (Decorators / Annotations)
        # BUG FIX (ReDoS): `[a-zA-Z0-9_:\\]+` and `[^\]]*` are two
        # adjacent unbounded quantifiers matching an overlapping
        # character set (both match plain letters/digits) -- against
        # an adversarial attribute name with no closing `]`, every
        # possible split between the two quantifiers gets tried
        # before failing. Confirmed genuine O(n^2) scaling (0.045s/
        # 0.18s/0.71s/2.85s for n=10k/20k/40k/80k, ~4x per doubling).
        # Bounded both to reasonable caps.
        # #8863: an attribute starts a line or follows `(`, `,` or `=` (a parameter, a promoted property, an arrow fn). `#[` inside a
        # string -- a regex such as '#[0-9]{2}#' or '#[dj]\\.? F#' -- follows a quote or an operand, and an attribute name never starts
        # with a digit.
        "decorators": re.compile(r"(?<![\w'\"\]#/])#\[[ \t]*[\\a-zA-Z_][a-zA-Z0-9_:\\]{0,99}[^\]\n]{0,300}\]"),
        # 20. generics (Generics / Type Parameters)
        # Simulated/Docblock generics.
        "generics": re.compile(
            r"@(?:template|implements|extends|use)\s+[a-zA-Z0-9_\\]+(?:<[^>]*>)?|\b(?:array|iterable|Collection)<[^>]*>"
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\b(array_map|array_filter|array_reduce|array_walk|array_column|array_find|array_any|array_all)\b"
            # #12170: the aggregates (ruling 2026-12-28), and a collection's method given a function (Laravel, Doctrine)
            r"|(?<![\w>:$])(?<!function )(?:array_sum|array_product|array_walk_recursive|array_find_key)[ \t]*\("
            r"|->(?:map|each|filter|reduce|flatMap|mapWithKeys|reject|transform|contains|every|some|first|partition|groupBy"
            r"|sum|keyBy)\(\s*(?:static[ \t]+)?(?:fn|function)[ \t]*&?\("
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner rulings 2026-12-28): a math, random, BCMath or GMP function in its call form (not `$logger->log(`,
        # `Foo::log(`, `function log(`), never the utilities abs, round, floor, ceil, min, max; the math constants; and two
        # dominant libraries: MathPHP (linear algebra, statistics) and Rubix Tensor (arrays).
        "scientific": re.compile(
            bare_math_call(
                r"sqrt|pow|exp|expm1|log|log10|log1p|sin|cos|tan|asin|acos|atan|atan2|sinh|cosh|tanh|asinh|acosh|atanh|hypot"
                r"|fmod|fdiv|pi|deg2rad|rad2deg|is_nan|is_infinite|is_finite|s?rand|mt_s?rand|random_int|lcg_value"
                r"|(?:mt_)?getrandmax|bc(?:add|sub|mul|div|mod|pow|powmod|sqrt|comp|scale)|gmp_[a-z_]{2,20}"
            )
            + r"|\bM_(?:PI(?:_2|_4)?|1_PI|2_PI|2_SQRTPI|SQRTPI|E|EULER|LOG2E|LOG10E|LN2|LN10|LNPI|SQRT2|SQRT3|SQRT1_2)\b"
            r"|\bRandom\\Randomizer\b|\bBcMath\\Number\b|\bMathPHP\\|\bRubix\\Tensor\\"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Magic methods, reflection, and variable variables.
        "reflection_metaprogramming": re.compile(
            r"\b(__(?:get|set|call|callStatic|invoke|destruct|clone)|call_user_func(?:_array)?)\b|\$\$[a-zA-Z_\x80-\U0010ffff]"
            r"|::(?:macro|mixin)[ \t]*\("
            r"|(?<![\w>:$])(?<!function )(?:class_alias|method_exists|property_exists|class_exists|function_exists|interface_exists|trait_exists|enum_exists|get_class(?:_methods|_vars)?|get_object_vars|get_parent_class|get_called_class|func_get_args?|class_implements|class_uses|constant)[ \t]*\("
            r"|\bnew[ \t]+\\?Reflection(?:Class|ClassConstant|Generator|Method|Property|Function|Object|Enum|NamedType|Parameter|Extension|Attribute)\b|->(?:\$\w|\{[ \t]*\$)|::\$\w{1,60}[ \t]*\(|\bnew[ \t]+\$\w"
            # #12131: adds methods to a class at run time (Laravel's Macroable)
        ),
        # 24. import (Dependency Inclusions)
        "import": re.compile(
            r"\b(?:use\s+(?:function|const[ \t]+)?["
            + ID_CONTINUE
            + r"\\]+|require|include|require_once|include_once)\b",
            re.M,
        ),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (PHP) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Originally, this regex was anchored to the start of the
            # line `^[ \t]*`. This blinded the import policy gate to PHP's dynamic execution
            # patterns. PHP applications (especially legacy frameworks) frequently
            # lazy-load files inside controllers, `if` statements, or assign the result
            # of a file inclusion directly to a variable (e.g., `$config = require 'cfg.php';`).
            #
            # THE FIX: The `^` anchor has been stripped. We now rely on the `\b` word
            # boundary to find the inclusion keywords anywhere in the file.
            #
            # [ THE ASSIGNMENT SHIELD SIMPLIFICATION ]
            # Because the regex is no longer anchored to the start of the line, we were
            # able to completely delete the bloated, ReDoS-prone assignment capture group
            # `(?:\$[a-zA-Z_]...=)?`. The engine now effortlessly ignores the `$var = `
            # portion and skips straight to the `require` boundary.
            #
            # [ THE PARENTHESIS SHIELD ]
            # PHP allows `require 'file.php'` and `require('file.php')`. The `\(?` safely
            # bridges both syntaxes while capturing the target path.
            #
            # [ THE STATEMENT ANCHOR (#3609) ]
            # The bare `\b` let any `require`/`include`/`use` word start a
            # capture that ran to the next `;`: `included`, `includes/x.php`,
            # `'require_once'` as an array key, `->include(`, English prose in a
            # string. And `include` was tried before `include_once`, so
            # `include_once ABSPATH . 'x.php'` captured `_once ABSPATH . ...`.
            # The keyword must now be a whole word in statement position: line
            # start, or after `;` `{` `}` `=` `(` `,` `@` `&` `|` `)` (`if (...)
            # require ...`), `return`, `else`, `echo`, `print` or `<?php`, or after the `:`
            # of a `case`, `default:`, `else:` or `if (..):`. A built path ends at `;`, at
            # `?>`, or, for `(require X)->run()` (Laravel's front controller), at the
            # wrapping `)` (the last alternative, group 4). The whole
            # statement stays on one line, the expression bounded and never
            # starting with a blank (no nested-whitespace backtracking). `use` imports
            # sit at statement start too; a group-use list (`A\{B, C}`) may span
            # lines, but its character class cannot reach past the `;`.
            # =====================================================================
            # the alias / group list runs to its last non-blank character (what the lazy `+?` found), linear (#3641)
            r"(?:^|(?<=[;{}]))[ \t]*use[ \t\n]+(?:function[ \t\n]+|const[ \t\n]+)?([a-zA-Z0-9_\\]+(?:[ \t\n]*(?:as[ \t\n]+|[,{])[a-zA-Z0-9_\\ \t\n{},](?:[ \t\n]*[a-zA-Z0-9_\\{},])*)?)[ \t\n]*;"
            r"|(?:^|(?<=[;{}=(,@&|)])|(?<=\breturn)|(?<=\belse)|(?<=\becho)|(?<=\bprint)|(?<=<\?php)|(?<=['\"0-9)]:)|(?<=\bdefault:)|(?<=\belse:))"
            r"[ \t]*(?:require|include)(?:_once)?\b"
            r"[ \t]*(?:\([ \t]*)?(?:['\"]([^'\"\n]+)['\"]|([^;\n \t][^;\n]{0,299}?)[ \t]{0,40}(?=\)?[ \t]{0,40}(?:;|\?>)))"
            r"|\([ \t]{0,8}(?:require|include)(?:_once)?\b[ \t]{0,8}([^;\n \t'\"(][^;\n]{0,299}?)[ \t]{0,40}(?=\)[ \t\r\n]{0,40}\??->)",
            re.M | re.I,
        ),
        # #10715: namespace-level constants (`use const A\\LIMIT`), which are neither units nor classes.
        # Unindented only: a class constant is indented and no other file imports it by namespace.
        "_declaration_capture": re.compile(r"^const[ \t]+([A-Za-z_][\w]{0,127})[ \t]*=", re.M),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `@copyright` out; C1 colon-less `Created by`/`Maintainer` matched prose
        # #3641: `(?<![ \t])` -- the lazy name never ends in a blank (the shorter name already matched), so the
        # trailing-blank tail is tried once per blank run; `(?:(?:\*/|-->)[ \t]*)?` reads the blanks once. Linear.
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+|#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S[^\n]*?)(?<![,;{(])(?<![^,;{(][ \t])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # #12170: Laravel's `view()` helper and Blade, and a Twig render: Symfony's controller helpers, an engine's, or a named `.twig` file.
        "ssr_boundaries": re.compile(
            r"\bnew[ \t]+\\?(?:\w{1,40}\\){0,6}(?:Json|Html|Redirect)?Response[ \t]*\("
            r"|(?<![\w$>:])(?<!function )view[ \t]*\([ \t]*['\"$]|\b(?:View::make|Blade::render)[ \t]*\(|->(?:renderView|renderForm)[ \t]*\("
            r"|(?:\$|->)twig->(?:render|display)[ \t]*\(|->(?:render|display)[ \t]*\([ \t]*(?:'[^'\n]{1,120}\.twig'|\"[^\"\n]{1,120}\.twig\")"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # #12196: dispatch / publish / emit calls, not the bare names `Listener` / `EventDispatcher`; dispatcher and broker
        # client construction; readiness waits (ruling 2026-12-26). `function dispatch(` declares; `listen` binds a handler (listeners).
        "events": re.compile(
            r"(?<![\w$])(?<!function )(?:dispatch|dispatchEvent|dispatchSync|dispatchNow|dispatchIf|dispatchUnless"
            r"|dispatchAfterResponse|broadcast)[ \t]*\("
            r"|(?:->|::)(?:notify|notifyNow|emit|publish|basic_publish|produce)[ \t]*\("
            r"|(?<![\w>:$])(?<!function )event[ \t]*\(|\bEvent::(?:fire|subscribe|until)[ \t]*\("
            r"|\bnew[ \t]+\\?(?:\w{1,60}\\){0,8}(?:\w{0,60}EventDispatcher|AMQPStreamConnection|AMQPConnection)\b"
            r"|\bnew[ \t]+\\?(?:RdKafka\\(?:Producer|KafkaConsumer)|Mosquitto\\Client)\b"
            r"|\b(?:stream_select|socket_select|curl_multi_select)[ \t]*\(|->(?:addReadStream|addWriteStream)[ \t]*\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        # BUG FIX: `app\(`/`make\(` both end on `(` (non-word), so the
        # shared trailing \b only fired when a word char immediately
        # followed the paren -- never true for the zero-argument form
        # (`app();`/`make();`).
        "dependency_injection": re.compile(
            r"\b(?:ContainerInterface|Container|getContainer|inject|bind|singleton)\b"
            r"|\bapp\(|\bmake\(|#\[(?:Inject|Autowire)[^\]]*\]"
        ),
        # 34. macros (Preprocessor Directives / Macros)
        "macros": None,  # #12095: php has no macro system; `Macroable` / `macro(` / `mixin(` register methods at run time (Laravel). Stated absence.
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # #11125: `FFI::new` is memory_alloc's and `FFI::scope` loads bindings: neither takes or follows an address.
        "pointers": re.compile(
            r"\bFFI::(?:cast|addr|string|memcpy|memset|memcmp)\b|\$(?:this->)?ffi->(?:cast|addr)[ \t]*\("
            # #12170: a pointer type named, `$ffi->type('struct node *')`
            r"|(?:\bFFI::|\$(?:this->)?ffi->)type[ \t]*\([ \t]*['\"][^'\"\n]{1,80}\*"
        ),
        # 36. memory_alloc
        # #12170 (ruling 2026-12-27): `new Foo` is an ordinary object, not a site. Sized requests: SplFixedArray, FFI native memory,
        # `array_fill` and `array_pad` pre-sizing.
        # #12208: a held FFI's `new`, `shm_attach`, the global-namespace `\SplFixedArray` and `SplFixedArray::fromArray`.
        "memory_alloc": re.compile(
            r"\bnew[ \t]+\\?SplFixedArray\b|\bSplFixedArray::fromArray[ \t]*\("
            r"|->[ \t]*(?:setSize|allocate)[ \t]*\(|\bFFI::new[ \t]*\(|\$(?:this->)?ffi->new[ \t]*\("
            r"|\b(?:array_fill|array_pad|shmop_open|shm_attach)[ \t]*\(",
            re.I,
        ),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # BUG FIX: `logger\(` ends on `(` (non-word), so the shared
        # trailing \b only fired when a word char immediately followed
        # the paren -- never true for the idiomatic Laravel chain form
        # `logger()->info('message')`, where `)` follows.
        # #9447/#9448: the severity must be the logging METHOD (`Log::info(`, `->info(`), not any later word on the line, and
        # `logger(` needs a leading boundary (`my_logger()`). `error_log` is itself the log call (no severity word).
        "telemetry": re.compile(
            r"\bLog::(?:info|error|warning|debug|trace|notice|critical|alert|emergency)[ \t]*\("
            r"|\berror_log\b"
            r"|(?<![\w$>:])logger\([^\n]{0,200}?->(?:info|error|warning|debug|trace|notice|critical|alert|emergency)[ \t]*\("
            r"|\b(?:LoggerInterface|Monolog\\|Psr\\Log)\b[^\n]{0,200}?->(?:info|error|warning|debug|trace|notice|critical|alert|emergency)[ \t]*\("
            # #12194: a PSR-3 logger held in a variable or property (`$this->logger->error(..)`), `syslog` (`openlog` is setup), and
            # OpenTelemetry spans (library ruling 2026-12-27: PSR-3 / Monolog, OpenTelemetry).
            r"|->[ \t]*(?:log|logger|\w{0,30}_log|\w{0,30}logger)[ \t]*->[ \t]*(?:info|error|warning|debug|trace|notice|critical|alert|emergency|log)[ \t]*\("
            # PSR-3's own shape on a plain variable: a message string and a context array (`$logger->error('x', ['id' => $id])`)
            r"|\$\w{0,30}logger[ \t]*->[ \t]*(?:info|error|warning|debug|notice|critical|alert|emergency)[ \t]*\([ \t]*(?:'[^'\n]{0,200}'|\"[^\"\n]{0,200}\")[ \t]*,[ \t]*\["
            r"|(?<![\w$>:])syslog[ \t]*\("
            r"|->[ \t]*(?:spanBuilder|startSpan)[ \t]*\(",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # #8010: die/exit end the request (panics_and_aborts), they are not prints.
        # #8863: `echo` / `print` as statements and the dump functions as CALLS. `->dump()` (a dumper object's method), a bare `dd`
        # inside a regex alternation (`dl|dd|dt`) and a `$print` variable are not console output.
        "debug_prints": re.compile(
            r"(?<![\w$>:'\"|])(?:echo|print)\b|(?<![\w$>:|])(?:var_dump|printf|vprintf|dd|dump)[ \t]*\("
            # #12170: `print_r($x, true)` / `var_export($x, true)` hand the text back and print nothing
            r"|(?<![\w$>:|])(?:print_r|var_export)[ \t]*\((?!(?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,80}\)){0,120}\)){1,200},[ \t]*(?i:true|1)[ \t]*,?[ \t]*\))"
            # (ruling 2026-12-27) a write to PHP's console streams, and the backtrace dump; `error_log` is telemetry's
            r"|(?<![\w$>:|])(?:(?:fwrite|fputs|fprintf|vfprintf)[ \t]*\([ \t]*\\?STD(?:OUT|ERR)\b|debug_print_backtrace[ \t]*\("
            r"|debug_zval_refcount[ \t]*\(|file_put_contents[ \t]*\([ \t]*['\"]php://(?:stdout|stderr|output)['\"])"
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            r"\((?:int|integer|bool|boolean|float|double|string|array|object|unset)\)\s*|\bsettype\s*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w>:$])(?<!function )(?:un)?pack[ \t]*\([ \t]*[\"'](?:[cC]|[aA])\*[\"']"
            r"|(?<![\w>:$])(?<!function )(?:mb_convert_encoding|iconv|utf8_encode|utf8_decode)[ \t]*\("
            # #12203: the conversion functions, character codes and base converters (not a method or a declaration)
            r"|(?<![\w>:$])(?<!function )(?:intval|floatval|doubleval|strval|boolval|ord|chr|bindec|octdec|hexdec|decbin"
            r"|decoct|dechex|base_convert|iterator_to_array|strtotime|date_create(?:_immutable)?_from_format)[ \t]*\("
            r"|(?<![\w>:$])(?<!function )date_create(?:_immutable)?[ \t]*\((?![ \t]*\))"  # no argument is now
            # #12203: a validating filter returns the value as a bool, int or float
            r"|(?<![\w>:$])(?<!function )filter_(?:var|input)[ \t]*\((?:[^;()]|\([^()\n]{0,80}\)){0,200}?"
            r"\bFILTER_VALIDATE_(?:BOOL(?:EAN)?|INT|FLOAT)\b"
            # #12203: backed enum and date factories
            r"|\b[A-Z]\w{0,80}::(?:from|tryFrom)[ \t]*\(|::createFromFormat[ \t]*\("
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # #12185: a fatal user error (only with E_USER_ERROR; a quoted argument may hold a `;`) and PHPUnit's fail.
        # `$this->fail($e)` is not counted: in a Laravel queued job it marks the job failed and goes on.
        "panics_and_aborts": re.compile(
            r"\b(?:throw|die|exit|abort)\b"
            r"|(?<![\w$>:])(?:trigger_error|user_error)[ \t]*\("
            r"(?:[^;'\"]|'[^'\n]{0,200}'|\"[^\"\n]{0,200}\"){0,200}?\bE_USER_ERROR\b"
            r"|\bAssert::fail[ \t]*\("
            r"|(?:\$this->|\bself::|\bstatic::)fail[ \t]*\([ \t\n]{0,40}['\"]"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #12170: call form (`$sleep` and `function sleep(` are not the call), the pcntl timed wait and alarm,
        # the event-loop timers (ReactPHP, Swoole) and Laravel's `Sleep::for`.
        "thread_sleeps": re.compile(
            r"(?<![\w$])(?<!function )(?:sleep|usleep|time_nanosleep|time_sleep_until|pcntl_sigtimedwait|pcntl_alarm)[ \t]*\("
            r"|(?:->|\bLoop::)add(?:Periodic)?Timer[ \t]*\(|\bTimer::(?:after|tick)[ \t]*\("
            r"|\bSleep::(?:for|until|sleep|usleep)[ \t]*\(|\bLoop::(?:delay|repeat)[ \t]*\("
            # #12197: Amp's `delay()`, a select with a non-zero limit, and Laravel's delayed jobs and mail
            r"|(?<![\w$>:])(?<!function )delay[ \t]*\("
            r"|(?<!function )\b(?:stream|socket)_select[ \t]*\((?:[^,()\n]{1,40},){3}[ \t]*(?:\$\w|[1-9])"
            r"|->delay[ \t]*\([ \t]*(?:now[ \t]*\(|\\?Carbon\b)|->later[ \t]*\([ \t]*now[ \t]*\(|\bQueue::later(?:On)?[ \t]*\(|"
            + _TIMER_CALLS
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #2899: `&` no longer matches HTML entities (&amp;, &#123;) inside the string
        # stream -- 12316 of php's 15137 crucible hits were entity ampersands.
        # #8863: a bitwise operator between value operands: `&` `|` `^` `<<` `>>` (and the compound `&=` `|=` `^=` `<<=` `>>=`) after an
        # operand (word, `)` or `]`) and before whitespace, or the unary complement `~` before an operand. A by-reference
        # `&$x`, a union type `int|string`, a `<<<` heredoc opener, a regex `^` / `~` and a `'<<'` string are not operators
        # (measured: 188 functions fired against 24 the parser sees, the rest were those forms). PSR-12 spaces binary operators.
        # #12200: a spaced `|` / `&` in a declared type is not an operator: `catch (A | B $e)`, `int | string $x`,
        # `): int | string {`. No expression puts a name right before `$var` or `{` (keywords such as `include` aside).
        "bitwise_ops": re.compile(
            r"(?:[\w)\]'\"])[ \t]+(?:(?:[&|](?![&|])=?)"
            r"(?![ \t\n]{0,8}(?!(?:clone|include|include_once|print|require|require_once|yield)\b)"
            r"(?:\\?[A-Za-z_][\w\\]{0,80}[ \t\n]{0,8}[|&][ \t\n]{0,8}){0,8}"
            r"\\?[A-Za-z_][\w\\]{0,80}(?:[ \t\n]{1,8}&?(?:\.\.\.)?\$|[ \t\n]{0,8}\{))"
            r"|\^=?|<<(?!<)=?|>>=?)(?=[ \t]|$)"
            r"|(?<![\w'\"~/#])~(?=[$(\\\w])",
            re.M,
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: call form; `LockInterface` as a type and a lock being created (`sem_get`) are not sites (owner ruling 2026-12-26).
            r"\b(?:flock|sem_acquire|sem_release|apcu_cas)[ \t]*\(|->[ \t]*(?:lock|unlock|trylock|tryLock|acquire|acquireRead|synchronized)[ \t]*\("
            r"|(?:[lL]ock|[mM]utex|[sS]em(?:aphore)?)\w{0,40}->[ \t]*(?:release|block)[ \t]*\(|\bCache::lock[ \t]*\([^()\n]{0,120}\)[ \t\n]*->"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # #11125: `final` on a class or method locks a hierarchy, not data (C2); `define(..)` is the runtime constant call.
        "immutability_locks": re.compile(
            r"\b(?:const|readonly)\b"
            r"|\bfinal\b(?![ \t]+(?:(?:public|protected|private|static|abstract|readonly)[ \t]+){0,4}(?:class|function)\b)"
            r"|(?<![\w$])(?<!->)(?<!::)(?<!function )define[ \t]*\("
        ),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: `finally {`, file and directory removal, and the extension close calls. `function close(` declares. `unset($a[$k])`
            # takes an entry out of a live array, which is state_mutation's (C5b, owner 2026-12-26); `unset($x)` destroys the variable.
            r"(?<!function )(?<!->)(?<!::)\b(?:fclose|pclose|proc_close|closedir|gzclose|bzclose|unlink|rmdir|imagedestroy|session_destroy|session_unset|gc_collect_cycles"
            r"|shm_detach|shm_remove|shmop_delete|sem_remove|dispose|cleanup|(?:mysql|mysqli|curl|curl_multi|curl_share|finfo|socket|stream_socket|ftp|pg|oci|odbc|sqlite|ldap|imap)_close"
            r"|\w{1,30}_free(?:_result)?|unset(?=[ \t\n]*\((?![ \t\n]*\$\w{1,80}(?:(?:->|::\$?)\w{1,80}){0,6}[ \t]*\[)))\b\s*\("
            r"|(?:->|::)[ \t]*(?:close|closeCursor|disconnect|free|free_result|dispose|cleanup)[ \t]*\(|\bfinally[ \t\r\n]*\{|\b(?:File|Storage)::delete(?:Directory)?[ \t]*\("
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # #2766: `internal` removed -- not a php keyword (matched prose/identifiers).
        "encapsulation": re.compile(r"\b(private|protected)\b"),
        # 48. listeners (Event Listeners / Observers)
        # #9468: a name that merely contains the word (`unsubscribe`, `subscribers`, `myaddEventListener`,
        # `$subscribe`) is not a listener registration.
        "listeners": re.compile(
            r"\.on\(|(?<![\w$])(?:addEventListener|subscribe)\b|@KafkaListener|@RabbitListener"
            + r"|(?<![\w>:$])(?<!function )(?:pcntl_signal|register_shutdown_function|set_(?:error|exception)_handler|add_(?:action|filter))[ \t]*\("
            r"|->on[ \t]*\([ \t]*['\"$]|->(?:addListener|addSubscriber|basic_consume)[ \t]*\(|\bEvent::listen[ \t]*\(|\$\w{0,40}(?:[eE]vents|[dD]ispatcher)->listen[ \t]*\("
            r"|->attach[ \t]*\([ \t]*(?:new[ \t]+|\$)\w{0,40}(?:[oO]bserver|[lL]istener|[sS]ubscriber)|\b[A-Z]\w{0,60}::observe[ \t]*\("
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BUG FIX: `mock\(`/`fake\(` both end on `(` (non-word), so the
        # shared trailing \b only fired when a word char immediately
        # followed the paren -- never true for the zero-argument form
        # (`mock();`).
        "test_skip": re.compile(
            r"\b(?:markTestSkipped|test\.skip|it\.skip)\b"
            # #12170: PHPUnit's requirement attributes, Pest's chain (`$rows->skip($n)` pages a collection), Codeception
            + r"|#\[Requires\w{1,40}|->skip(?:On(?:Windows|Mac|Linux|Php)|Locally|OnCi)[ \t]*\(|\$scenario->skip[ \t]*\("
            r"|\}[ \t]*\)\s{0,40}->skip[ \t]*\([ \t]*(?:\)|['\"!]|fn\b|function\b)"
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (PHP Specifics) ---
        # auth_middleware (#3004): laravel's Auth/Gate facades, the controller
        # authorize call, blade's @can directive, and PHP's native
        # password_verify. Facade-anchored so the bare words never count.
        "auth_middleware": re.compile(
            r"\bAuth::(?:check|attempt|user|login|logout|guard)\("
            r"|\bGate::(?:allows|denies|authorize|check|any)\("
            r"|->authorize\("
            r"|\bpassword_verify\("
            r"|@can\("
            # #12170: an LDAP bind, the posix privilege calls, Laravel's middleware registration, `auth()` helper and hash check, Symfony's
            # voters, and a GRANT / REVOKE statement run from code.
            r"|(?<!function )\bldap_(?:sasl_)?bind(?:_ext)?\(|(?<!function )\bposix_(?:sete?[ug]id|geteuid|initgroups)\("
            r"|(?:->|\bRoute::)middleware\([ \t]*\[?[ \t]*['\"]auth\b|\bauth\(\)[ \t]*->[ \t]*(?:check|attempt|user|login|logout|guard)\("
            r"|\bHash::check\([^,\n]{1,80},[^;\n]{0,80}?(?:[pP]assword|[hH]ash)|->(?:denyAccessUnlessGranted|isGranted)\(|#\[IsGranted\("
            r"|\b(?:exec|query|prepare|statement|unprepared)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # #12209: the core (de)serialisers, SimpleXML and DOM by call, the CSV row functions, and symfony/yaml (library ruling 2026-12-27).
        "serialization_parsing": re.compile(
            r"\b(unserialize|serialize|json_decode|json_encode|simplexml_load_(?:string|file)|DOMDocument|str_getcsv|fgetcsv|fputcsv|yaml_(?:parse|emit)(?:_file)?|igbinary_(?:un)?serialize|msgpack_(?:un)?pack)\b"
            r"|->[ \t]*(?:loadXML|loadHTML|loadHTMLFile|saveXML|asXML)[ \t]*\("
            r"|\bYaml::(?:parse|parseFile|dump)\b"
        ),
        "regex_execution": re.compile(
            r"\b(preg_match(?:_all)?|preg_replace(?:_callback(?:_array)?)?|preg_split|preg_filter|preg_grep)\b"
            # #12170: the multibyte regex functions
            r"|(?<![\w>:$])(?<!function )mb_(?:eregi?(?:_match|_replace(?:_callback)?|_search(?:_pos|_regs|_init)?)?|split)[ \t]*\("
        ),
        # BUG FIX: `time\s*\(`/`date\s*\(` both end on `(` (non-word),
        # so the shared trailing \b only fired when a word char
        # immediately followed the paren -- never true for the
        # zero-argument form (`time()`) or a quoted format string
        # (`date("Y-m-d")`).
        # #8863: also the gm / mk / micro / hr clock functions, the calendar checks and the interval / timezone / period classes.
        "time_date_logic": re.compile(
            # #12205: the invocation. A class name counts when it is constructed or called, not as a type hint or `use`.
            r"\bnew[ \t]+\\?(?:DateTime(?:Immutable|Zone)?|DateInterval|DatePeriod|Carbon(?:Immutable|Interval|Period)?)\b"
            r"|\b(?:DateTime(?:Immutable|Zone)?|DateInterval|Carbon(?:Immutable|Interval|Period)?)::\w{1,40}[ \t]*\("
            r"|(?<![>:$\w])(?:time|date|gmdate|mktime|gmmktime|microtime|hrtime|idate|getdate|localtime|checkdate|strftime|gmstrftime"
            r"|strtotime|date_create(?:_immutable)?(?:_from_format)?|date_(?:diff|add|sub|parse|parse_from_format|format|modify)"
            r"|timezone_open|date_default_timezone_(?:get|set))[ \t]*\("
            # methods only a date object has (Carbon's and DateTime's setters)
            r"|->(?:(?:add|sub)(?:Real)?(?:Year|Quarter|Month|Week|Weekday|Day|Hour|Minute|Second)s?(?:NoOverflow)?"
            r"|diffIn\w{1,30}|diffForHumans|(?:startOf|endOf)(?:Second|Minute|Hour|Day|Week|Month|Quarter|Year)"
            r"|to(?:Date|Time|DateTime|FormattedDate|Iso8601|Atom|Rfc3339)String|isoFormat|translatedFormat"
            r"|setTimezone|setDate|setISODate|setTimestamp)[ \t]*\("
            # generic names (diff, add, format, modify): only where the receiver or the argument shows a date
            r"|\$\w{0,40}(?:[Dd]ate|[Tt]ime|At\b|_at\b)\w{0,30}->(?:diff|add|sub)[ \t]*\("
            r"|->modify[ \t]*\([ \t]*['\"][ \t]*(?:[+-]|next\b|last\b|first\b|midnight|tomorrow|yesterday)"
            r"|->format[ \t]*\([ \t]*(?:['\"](?:[YymdDjNHisGAaTPcUu](?:['\"]|[-/:., ]{1,3}[YymdDjMFNHisGAaTP])|[FMlD][-/:., ]{1,3}[jdY])"
            r"|\\?(?:DateTime\w{0,20}|Carbon\w{0,20})::)"
        ),
        # #12170: call form (`$pdo->exec(` runs SQL and is no process call), the socket and stream-socket functions, System V queues and shared
        # memory, a named pipe, FFI, SOAP and a gRPC channel's credentials (the argument every generated client is constructed with).
        "ipc_rpc_bridges": re.compile(
            r"(?<![\w$>:])(?<!function )(?:shell_exec|exec|system|passthru|proc_open|popen|p?fsockopen|pcntl_exec|dl|ssh2_connect|ssh2_exec"
            r"|socket_(?:create|create_listen|create_pair|connect|send|sendto|sendmsg|write)"
            r"|stream_socket_(?:client|server|pair|sendto)|msg_(?:get_queue|send)|shm_attach|shmop_open|posix_mkfifo)[ \t]*\("
            r"|\bFFI::(?:cdef|load|scope)[ \t]*\(|\bnew[ \t]+\\?Soap(?:Client|Server)\b|\bChannelCredentials::create\w{1,20}[ \t]*\("
            # Symfony's and Laravel's process objects, ZeroMQ, Swoole (not its HTTP forms), COM, a write to a child's pipe
            r"|\bnew[ \t]+\\?(?:Symfony\\Component\\Process\\)?Process[ \t]*\(|\bProcess::(?:fromShellCommandline|run|start)[ \t]*\("
            r"|\bnew[ \t]+\\?(?:ZMQContext|ZMQSocket|swoole_server|swoole_client)\b"
            r"|\bnew[ \t]+\\?(?:Open)?Swoole\\(?:(?:Coroutine|WebSocket)\\)?(?:Server|Client)\b"
            r"|\bnew[ \t]+\\?(?:COM|DOTNET)[ \t]*\(|\bf(?:write|puts)[ \t]*\([ \t]*\$pipes\["
        ),
        # system_config_mutation (#3084): contract-level absence. web-app layer;
        # ini_set( tunes the current process only (program-own state, not
        # durable), and conf-file writes are ordinary I/O.
        "system_config_mutation": None,
    },
}
