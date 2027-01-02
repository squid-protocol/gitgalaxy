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
    CALLS_OUT_RUBY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    SIZED_ARG,
    commented_keyword_statement,
    ruby_open_writers,
)
from .._tree_and_bytes import CHARSET_NAME

# #12197: timer calls are both thread_sleeps and concurrency (ruling 2026-12-11), so both rules read this one list.
_TIMER_CALLS = r"\b(?:EventMachine|EM)::(?:Periodic)?Timer\.new\b|\b(?:EventMachine|EM)\.add_(?:periodic_)?timer\b"

# #3641: the Ruby static loads. `require` and friends, bare or on `Kernel.` (any other receiver
# is a different method), not a local being assigned.
_RB_KEYWORD_GUARD = r"(?:(?<!\.)|(?<=\bKernel\.))\b"
# `autoload :Const, <path>` (or `'Const'`): Module#autoload, so any receiver. The path is the SECOND argument.
_RB_AUTOLOAD_NAME = r"(?::[A-Za-z_]\w{0,255}|['\"][A-Za-z_]\w{0,255}['\"])"
_RB_LOAD_CALL = (
    r"(?:\bautoload\b[ \t\n(]*" + _RB_AUTOLOAD_NAME + r"[ \t\n]*,[ \t\n]*"
    r"|" + _RB_KEYWORD_GUARD + r"(?:require|require_relative|load|autoload(?![ \t(]{0,8}['\"]\w{1,256}['\"][ \t]*,))\b"
    r"(?![ \t]*=(?![=~>]))[ \t\n(]*)"
)
# A path built from the loading file's own directory around ONE literal. Every prefix ends before that literal,
# so one group holds it (`module_path_capture_group`: recorded as `./x` / `../x`). The lookaheads require the
# rest of the expression: `+` would make the literal only part of the path.
_RB_OWN_DIR = r"(?:__dir__|File\.dirname\([ \t]*__FILE__[ \t]*\))"
_RB_PART = r"[^'\"\n#]{1,300}['\"]"
_RB_DIR_PREFIX = (
    r"(?:(?:::)?File\.expand_path[ \t]*\([ \t\n]*['\"](?="
    + _RB_PART
    + r"[ \t]*,[ \t\n]*"
    + _RB_OWN_DIR
    + r"[ \t\n]*\))"
    # against `__FILE__` itself the first `../` only steps from the file to its directory
    r"|(?:::)?File\.expand_path[ \t]*\([ \t\n]*['\"]\.\./(?=" + _RB_PART + r"[ \t]*,[ \t\n]*__FILE__[ \t\n]*\))"
    r"|" + _RB_OWN_DIR + r"[ \t]*\+[ \t]*['\"]/(?=" + _RB_PART + r"(?![ \t]*(?:\+|<<)))"
    r"|\"#\{[ \t]*" + _RB_OWN_DIR + r"[ \t]*\}/(?=" + _RB_PART + r"(?![ \t]*(?:\+|<<))))"
)
# #10123: a written path is read only when it IS the path. `#{`, `#$` or `#@` computes it at run time (a plain `#`
# stays), and a `+` / `<<` / `%` after the closing quote makes the literal only a part of it.
_RB_LITERAL_PATH = r"((?:[^'\"#]++|#(?![{$@]))++)"
_RB_NOT_JOINED = r"(?![ \t]*+(?:\+|<<|%))"
# #10123: `File.join` of the own directory and one or more literals, also inside a one-argument `File.expand_path`.
# One group holds the whole literal list (`module_path_segments_group`: joined, `..` resolved). The lookahead
# requires the list to be the rest of the join: a variable segment or `+` would make it only part of the path.
_RB_SEGMENT = r"['\"][^'\"\n#]{1,300}['\"]"
_RB_JOIN_PATH = (
    r"(?:(?:::)?File\.expand_path(?:[ \t]*+\([ \t\n]*+|[ \t]++))?"
    r"(?:::)?File\.join(?:[ \t]*+\([ \t\n]*+|[ \t]++)"
    # against `__FILE__` itself a first `".."` segment only steps from the file to its directory
    r"(?:__FILE__[ \t]*+,[ \t\n]*+['\"]\.\./?['\"]|" + _RB_OWN_DIR + r")[ \t]*+,[ \t\n]*+"
    r"(" + _RB_SEGMENT + r"(?:[ \t]*+,[ \t\n]*+" + _RB_SEGMENT + r"){0,15})"
    r"(?=[ \t\n]*+\)(?:[ \t]*+\))?+(?![ \t]*+(?:\+|<<))|[ \t]*+(?:$|;|#|\b(?:if|unless)\b))"
)
# #10123: the modules `include` / `extend` / `prepend` name, as a constant or a comma list of constants. The lookahead
# refuses an expression that only starts with one (`include Foo.build`). `prepend` is also a String and Array method,
# so it counts only as a statement of its own, bare or on a constant; `send(:include, M)` names its module second.
_RB_CONSTANT = r"(?:::)?[A-Z][" + ID_CONTINUE + r"]{0,255}+(?:::[A-Z][" + ID_CONTINUE + r"]{0,255}+){0,15}+"
_RB_MIXIN_CAPTURE = (
    r"(?:(?:\b(?:include|extend)\b|(?:^|;)[ \t]*(?:" + _RB_CONSTANT + r"\.)?prepend\b)[ \t\n(]{1,64}+"
    r"|\b(?:send|public_send|__send__)(?:[ \t]*+\([ \t]*+|[ \t]++):(?:include|extend|prepend)[ \t]*+,[ \t\n]{0,64}+)"
    r"(" + _RB_CONSTANT + r"(?:[ \t]*+,\s{0,200}+" + _RB_CONSTANT + r"){0,31}+)"
    r"(?![.\[:" + ID_CONTINUE + r"])"
)

# #12190: `rubocop` and Sorbet suppressions are comments, counted from the raw text; the other arms consume strings
# (one line each) and comments.
_RUBY_RAW_SUPPRESSIONS = (
    r"(?P<hit>#[ \t]*+(?:rubocop:(?:disable|todo)\b|typed:[ \t]*+(?:ignore|false)\b))[^\n]*"
    r"|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?|#[^\n]*"
)

DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_RUBY_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "Ruby 4.0 Paradigms (Ruby 3.4+ / Ractors / Sorbet / Pattern Matching)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard suffixes, rack configs (.ru), gem specs, and various templating/DSL extensions.
    "extensions": [
        ".rb",
        ".rbw",
        ".rake",
        ".rbi",
        ".gemspec",
        ".rbx",
        ".builder",
        ".ru",
        ".podspec",
        ".jbuilder",
        ".rabl",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless infrastructure-as-code and dependency configurations that are secretly pure Ruby.
    "exact_matches": [
        "Gemfile",
        "Rakefile",
        "Vagrantfile",
        "Guardfile",
        "Capfile",
        "Thorfile",
        "Berksfile",
        "Cheffile",
        "Podfile",
        "Fastfile",
        "Appraisals",
    ],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, lockfiles, and environment pins to lock in context.
    "discriminators": [
        ".rb",
        "Gemfile.lock",
        ".ruby-version",
        ".ruby-gemset",
        "config.ru",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["ruby", "macruby", "jruby", "rbx"],
    # UPGRADED: Maps to Family 4 (Hybrid Hash)
    # Rationale: Uses '#' for single-line comments, but multi-line literature
    # utilizes the `=begin ... =end` block syntax, requiring hybrid parsing rules.
    "lexical_family": "line_exclusive",
    # #3553: `require_relative 'x'` names a file beside the requiring one, so the network
    # resolver tries dirname(importer)/x.rb before a name search. The capture does not keep
    # require vs require_relative apart; a bare `require 'x'` only resolves this way when an
    # x.rb sits beside the requirer.
    "imports_resolve_from_importer_dir": True,
    # #3641: group 1 of `_dependency_capture` is a path from the loading file's own directory
    # (`File.join(__dir__, "x")`), recorded as `./x`. A `./` or `../` token is never a gem.
    "module_path_capture_group": 1,
    # #10123: group 5 is the literal list of a `File.join` from that directory (`"..", "lib", "x"`)
    "module_path_segments_group": 5,
    "local_import_prefixes": ("./", "../"),
    # #10123: a captured constant (`include Util::Helpers`) names util/helpers.rb, when that file declares it.
    "imports_name_modules_by_constant": True,
    "calls_out_receiver_types": True,  # #10123: `g = Foo.new; g.hello`
    "module_level_unit": True,
    # #10123: a `require` / `include` inside literal text is no import. Read from the raw source: the comment
    # strip can cut a `#` inside a literal and leave it unclosed
    "imports_skip_literal_text": "ruby",
    "import_capture_raw": True,
    "rules": {
        # #10123: these families are exempt from the default string mask; a `def` or `class` written in a heredoc,
        # a string or a `%` literal declares nothing
        "_scope_filters": {
            "func_start": "outside_literals",
            "class_start": "outside_literals",
            "args": "outside_literals",
            # #12198 (owner ruling 2026-12-28): `def assert_x` and its calls are the file's own helper
            "test": "outside_literals+own_test_helper",
        },
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_RUBY,  # #3377: paren-less and `?`/`!` calls
        "_calls_out_rewrite": ruby_open_writers,  # #10123: `a.x = v` calls `x=`
        "_calls_out_ignore": frozenset(
            {
                "elsif",
                "module_function",
                "attr_accessor",
                "attr_reader",
                "attr_writer",
                "raise",
                "yield",
            }
        ),
        # 1. branch (Control Flow / Branching)
        # Decisions and logical jumps. EXCLUDES raise/throw (Error Exits).
        "branch": re.compile(r"\b(if|unless|elsif|else|case|when|in|for|while|until)\b|(?<![" + ID_CONTINUE + r"])\?"),
        # #12170: the word forms (the contract names them): not a method (`x.or(y)`), a symbol or a hash key
        "short_circuit": re.compile(r"&&|\|\||(?<=[\w)\]}\"'?!/][ \t])(?:and|or)\b(?=\s)(?!\s+[=,])"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks of methods, lambdas, and blocks. Bounded to prevent ReDoS.
        # #1209: parameter-list span wrapped in its own capture group in
        # all four branches (was only reachable via group(0), the whole
        # match including the "def"/"do"/"->" prefix) so detector.py's
        # counter isolates just the real parameter text -- the
        # whole-match fallback overcounted every zero/one-arg signature
        # by +1 the same way Python's did (#1199). Name group added to
        # the first branch too, purely so existing extraction tests keep
        # passing.
        "args": re.compile(
            r"\bdef\s+(?:(?:[^\W\d]["
            + ID_CONTINUE
            + r"]*(?:::[^\W\d]["
            + ID_CONTINUE
            + r"]*)*\.|self\.)[ \t\n]*)?([^\W\d]["
            + ID_CONTINUE
            + r"]*[=!?]?|\[\]=?|<<|>>|<=>|===?|!=|=~|!~|<=?|>=?|[+\-*/%&|^~`!])\s*(\((?:(?:(?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|\((?:(?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|\((?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")*\))*\))*)\))|"
            r"\A(?!\s*\bdef\b)[\s\S]*?(?:\bdo\s*\|([^|]*)\||\{\s*\|([^|]*)\|)|"
            r"->\s*(\((?:(?:(?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|\((?:(?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|\((?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")*\))*\))*)\))",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (encapsulation) and const (Immutability).
        "structural_boundaries": re.compile(
            r"\b(class|module|def|yield|return|super|alias|undef|require|require_relative|include|extend|prepend|attr_reader|attr_writer|attr_accessor|Data\.define|begin|retry)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # ONLY executable logic blocks. EXCLUDES class/module definitions.
        "func_start": re.compile(
            # =====================================================================
            # [ THE VERTICAL CLASS-METHOD SHIELD (RUBY) ]
            # Ruby allows 'def', 'self.', the function name, and the argument list
            # to be separated by vertical newlines.
            # FIX: Replaced `\s+` with `[ \t\n]+` and explicitly allowed `[ \t\n]*`
            # after `self.` so the parser doesn't break when tracking singleton methods.
            # Upgraded the trailing lookahead to safely handle newlines before `(`.
            # Upgraded name parsing to support operator overloads, unicode, and explicit namespace contexts.
            # =====================================================================
            # `define_method[ \t\n]*(?:\([ \t\n]*)?`: one blank run unless a `(` splits it, linear (#3641)
            r"^[ \t]*(?:def[ \t\n]+(?:(?:[^\W\d]["
            + ID_CONTINUE
            + r"]*(?:::[^\W\d]["
            + ID_CONTINUE
            + r']*)*\.|self\.)[ \t\n]*)?|define(?:_singleton)?_method[ \t\n]*(?:\([ \t\n]*)?[:\'"]?)([^\W\d]['
            + ID_CONTINUE
            + r']*[=!?]?|\[\]=?|<<|>>|<=>|===?|!=|=~|!~|<=?|>=?|[+\-*/%&|^~`!])(?=[ \t\n]*[)(]|[\'"]?[ \t\n]*(?:\{|do)|[ \t\n]|$)',
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        "class_start": re.compile(
            r"^[ \t]*(?:class|module)\s+(?:::)?([^\W\d]["
            + ID_CONTINUE
            + r"]*(?:::[^\W\d]["
            + ID_CONTINUE
            + r"]*)*|<<\s*self|<<\s*@["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:\s*<\s*(?:::)?([^\W\d]["
            + ID_CONTINUE
            + r"]*(?:::[^\W\d]["
            + ID_CONTINUE
            + r"]*)*))?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        "safety": re.compile(
            r"\&\.|\b(rescue|ensure|fetch|frozen_string_literal|freeze|catch|throw|safe_load|T\.let|T\.cast|T\.bind)\b"
            # #12186 (keyword depth V4): handled absence, non-raising conversion, range and non-finite checks, validation.
            r"|\.dig(?=[ \t]{0,20}\()|\bdefined\?(?![ \t]{0,20}\(?[ \t]{0,20}@)|\.(?:nan|finite|infinite|valid|invalid)\?|\.validate!"
            r"|\.clamp(?=[ \t]{0,20}\(|[ \t]{1,20}[\w\-])|\.try!?(?=[ \t]{0,20}\(|[ \t]{1,20}:)"
            r"|(?<![\w.:])(?:Integer|Float|Rational|Complex)[ \t]{0,20}\("
            r"(?:[^()\n]|\([^()\n]{0,60}\)){0,120}?\bexception:[ \t]{0,20}false\b"
            r"|(?<![\w.:])(?<!def )validates?(?:_\w{1,40})?(?![\w?!])(?=[ \t]{0,20}\(?[ \t]{0,20}:\w)"
        ),
        # 7. safety_bypasses (Unsafe Constructs: eval/send dynamic dispatch and Sorbet escape hatches)
        # Dynamic logic bypasses and Sorbet escape hatches.
        "safety_bypasses": re.compile(
            r"\b(eval|class_eval|instance_eval|module_eval|send|__send__|public_send|binding|instance_variable_set|unsafe_load|T\.unsafe|T\.untyped|T\.must|T\.must_because|OpenSSL::SSL::VERIFY_NONE)\b"
            # #12190: a swallowed error (`x rescue nil`, or a `rescue` whose body is empty or only `nil`)
            r"|\brescue[ \t]+nil\b"
            r"|(?<![^\n])[ \t]*+rescue\b[^\n]{0,120}\n(?:[ \t]*\n){0,4}(?:[ \t]*nil[ \t]*\n)?[ \t]*end\b"
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process killers and shell execution. EXCLUDES puts (Phase 5).
        # #2878 contract C2: a backtick command is one line and not the `$\`` prematch variable
        # (one spanned three lines in the crucible); Process.kill and %x() join (C1a/C1b).
        "high_risk_execution": re.compile(
            # #12189: not an assignment or a hash label (`user.system = 1`, `system: true`).
            r"\b(abort|exit|system|exec|spawn|fork|Process\.kill)\b(?![ \t]*=(?![=~])|:(?!:))|(?<!\$)`[^`\n]+`|IO\.popen|%x[\[({]"
            r"|\bOpen3\.\w+|\bPTY\.spawn\b|(?:(?<![\w.:])|\bKernel\.)syscall\b(?=[ \t]*[(\d])|\bFiddle(?:\.dlopen\b|::Handle\.new\b|::dlopen\b)|\.(?:drop_database|flushall|flushdb)\b"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?:(?<![:\w@$])(?<!def )|(?<=::))(?:rm_rf|rm_r|rmtree|remove_entry_secure)\b(?![ \t]*[=:,)\]?])|\bFileUtils(?:\.|::)remove_(?:dir|entry)\b"
            r"|(?<![:\w@$])(?<!def )chmod(?:_R)?\b[ \t]{0,8}\(?[ \t]{0,8}(?:0o?[2-7][0-7]{3}\b|0o?[0-7]{2}[2367]\b|[\"'](?:[ugoa]{0,4}[-+=][rwxXst]{0,6},){0,3}[uga]{0,4}[+=][rwxXt]{0,5}s)"
            # #12189: a debugger trap, a forced thread stop, daemonizing, a privilege change, and `load` of a source file.
            r"|\bbinding\.(?:pry|irb|break)\b|(?<![^\n])[ \t]*(?:debugger|byebug)(?=[ \t]*(?:$|;|if\b|unless\b))"
            r"|(?<![\w])(?:\w{0,30}[tT]hread|Thread\.current)\.(?:kill|terminate|exit)\b"
            r"|\bProcess\.(?:daemon\b|e?[ug]id[ \t]*=(?![=~]))|\bProcess::(?:Sys|UID|GID)\.(?:set\w{0,10}|change_privilege|eid[ \t]*=(?!=))"
            r"|(?:(?<![\w.:@$])(?<!def )|\bKernel\.)load\b(?=[ \t]{0,8}\(?[ \t]{0,8}(?:[\"'][^\"'\n]{1,200}\.rb[\"']|File\.(?:join|expand_path)\b))",
            re.M,
        ),
        # 9. io (I/O & Network Boundaries)
        # #9331 (family validity, cause: the rule counts another construct): the bare words `find|where|create|update|destroy`
        # (any Enumerable#find, Hash#update, model `create`) and the bare class names `File` / `Dir` (File::SEPARATOR,
        # File.join / basename / expand_path path-string work, File.exist? metadata) are not data movement. Count the operative
        # calls: File/Dir/IO/FileUtils/Tempfile data calls, socket and HTTP classes, `URI.open`, a Kernel `open` / `gets`
        # call, and `.read` / `.write` / `.open` / `.mkpath` / `.rmtree` on any receiver (Pathname, IO, File).
        "io": re.compile(
            r"\bFile\.(?:read|write|open|binread|binwrite|readlines|foreach|delete|unlink|rename|new|copy_stream|symlink|chmod|truncate)\b"
            r"|\bDir\.(?:glob|entries|children|each_child|mkdir|rmdir|foreach|\[)"
            r"|\b(?:IO|FileUtils|Tempfile)\.[a-z_]"
            r"|\bNet::HTTP\b|\bURI\.open\b|\b(?:TCP|UDP|UNIX)?Socket\b|\bTCPServer\b"
            r"|\.(?:read|write|readlines|binread|binwrite|open|mkpath|rmtree|readpartial)\b"
            # #12184: IO's and Socket's other transfer methods (`Ractor.recv` moves nothing outside), pg's queries,
            # the net clients, the common HTTP libraries and CSV's file calls.
            r"|\.(?:gets|getc|readchar|readbyte|sysread|syswrite|sysopen|read_nonblock|write_nonblock|recvfrom|recvmsg"
            r"|recv_nonblock|recvfrom_nonblock|accept_nonblock|connect_nonblock|exec_params|exec_prepared|async_exec"
            r"|async_exec_params)\b"
            r"|(?<!\bRactor)\.recv\b"
            r"|\bPG\.connect\b|\bNet::(?:FTP|SMTP|POP3|IMAP)\b"
            r"|\b(?:HTTParty|Faraday|RestClient|Typhoeus|Excon)\.(?:get|post|put|patch|delete|head|request)\b"
            r"|\bCSV\.(?:foreach|read|readlines|table)\b"
            r"|(?<![\w.:@$])(?<!def )(?:open|gets|readlines|readline)\b(?=\(|[ \t]+[\w\"'])"
        ),
        # 10. api (Public / Exported Surface)
        # Implicit public defaults (undercased defs) + explicit module functions.
        # BUG FIX #2730 (api contract): a top-level `def` in Ruby becomes a
        # PRIVATE method on Object, so the declaration alone publishes
        # nothing; the idiom that publishes one by name is `public :name`
        # (and `public_class_method :name` for singleton methods). Neither
        # was reachable -- `module_function` was the only per-method export
        # form the rule could see.
        "api": re.compile(
            r'\b(module_function)\b|^[ \t]*(?:get|post|put|patch|delete|resources?)\s+[:\'"]|'
            r'^[ \t]*public(?:_class_method)?[ \t]+[:&\'"]|'
            # #10807: a class or module constant is visible everywhere (corollary 3). `class << self` has no name.
            r"^[ \t]*(?:class|module)[ \t]+(?:::)?[A-Z]\w{0,200}(?:::[A-Z]\w{0,200}){0,10}(?=[ \t]*(?:[<;#]|$))",
            re.M,
        ),
        # #2774: the ORPHAN-CENSUS EXEMPTION -- see the matching note in
        # shell.py. This rule captures the exported NAME (not the visibility
        # modifier the `api` rule matches), and `_is_orphan` discounts only that
        # capture's own span, so naming a function in an export statement stops
        # counting as a use. Leading `_` keeps it out of `coding_analysis`'s
        # rule loop and the counts schema, the same way `_scope_filters` does.
        "_visibility_export": re.compile(
            r"^[ \t]*(?:module_function|public(?:_class_method)?|private|protected)[ \t]+:(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[?!=]?)",
            re.M,
        ),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES const (Immutability).
        # BUG FIX: the 6 bang-method alternatives (`merge!`, `update!`,
        # `gsub!`, `map!`, `select!`, `reject!`) all end on `!`
        # (non-word), so the shared trailing \b could never fire --
        # whatever follows a Ruby bang-method call (`;`, `)`, a
        # newline, another `.method`) is never a word character. None
        # of Ruby's canonical in-place-mutation methods ever matched.
        "state_mutation": re.compile(
            # #2765 contract: an instance/class-variable write, an in-place mutator on a
            # receiver (`.push(` -- a bare `def delete` is a declaration, corollary 1),
            # a bang method, or `<<` append (`class << self` opens a singleton class and
            # `<<~EOS` a heredoc: neither writes).
            # #2817: a plain local re-assignment (`x = v`, `obj.attr = v`, `x[i] = v`)
            # now counts too. Anchored like lua/js (statement start + lvalue with
            # `.attr`/`[idx]` tails) with `[ \t]+=` requiring a space before `=`; a
            # `CONST = 1` constant assignment stays excluded (that is Immutability, not
            # flux), and `(?![=~>])` drops `==`, `=~` and the `=>` hash rocket. Needs re.M.
            # #11125: a statement also starts in a condition (`if x = v`) or a one-line block
            # (`{ n += 1 }`); the lvalue may be `@x[k]`, `$g`, or a constant with a `.` / `[`
            # tail (`ENV["K"] = v`); compound operators count; `a, b = v` is one hit.
            r"(?:(?:^|;|\{(?:[ \t]*\|[^|\n]{0,80}\|)?)[ \t]*"
            r"|(?<![\w.:])(?:if|elsif|unless|while|until)[ \t]+\(?[ \t]*)"
            r"\*?(?:(?:@@?|\$)?[a-z_]["
            + ID_CONTINUE
            + r"]*|[A-Z]["
            + ID_CONTINUE
            + r"]*(?:::[A-Z]["
            + ID_CONTINUE
            + r"]*){0,10}(?=[.\[]))"
            r"(?:&?\.[" + ID_START + r"][" + ID_CONTINUE + r"]*|\[(?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){0,80}\])*"
            # the further targets of a multiple assignment
            r"(?:[ \t]*,(?:[ \t]*\*?(?:@@?|\$)?[a-z_]["
            + ID_CONTINUE
            + r"]{0,80}(?:\.[a-z_]["
            + ID_CONTINUE
            + r"]{0,80}|\[[^\[\]\n]{0,80}\]){0,4})?){0,12}"
            r"[ \t]+(?:\|\||&&|\*\*|<<|>>|[-+*/%|&^])?=(?![=~>])(?![^\n(]{0,300},[ \t]*$)"
            r"|@@?[" + ID_START + r"][" + ID_CONTINUE + r"]*\s*(?:\+|-|\*|/|\|\||&&)?=(?![=~>])"
            r"|\.(?:push|pop|shift|unshift|delete|delete_at|delete_if|keep_if|fill|clear|concat|insert|store|replace"
            r"|prepend|append)\b(?![?!])"
            r"|(?<!class)(?<!class )[ \t]<<(?![~\-]?[A-Z_\"'])"
            r"|\b(?<!def )(?:(?:merge|update|gsub|sub|map|collect|select|filter|reject|sort|sort_by|uniq|compact|flatten"
            r"|reverse|rotate|shuffle|slice|transform_keys|transform_values|strip|lstrip|rstrip|chomp|chop|squeeze"
            r"|upcase|downcase|capitalize|swapcase|tr|tr_s|delete|delete_prefix|delete_suffix|succ|next|encode|scrub"
            r"|unicode_normalize)!)",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # #7207: a statement's shape (`(...)`, `;{}`, an assignment, a quote / `@` / `$` / `:` / `[` argument, or a bare
        # `def|class|module Name [< Super]`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "def|class|module|if|unless|while|puts|p",
                marker="#",
                extra=r"[ \t]+[\"'@$:\[]"
                r"|(?:(?<=def)|(?<=class)|(?<=module))[ \t]+[\w:]+[?!=]?(?:[ \t]*<[ \t]*[\w:]+)?[ \t]*(?m:$)",
            )
        ),
        # 13. doc (Structured Documentation)
        # Captures YARD tags, RDoc blocks/modifiers, and standard documentation headers.
        # #9331 (family validity, cause: the rule counts another construct): a Sorbet `sig { ... }` is code, not the comment
        # surface the doc contract reads, and nearly every method in a typed codebase has one: it no longer counts. `:nodoc:` asks
        # RDoc to leave the item OUT of the documentation, so it is the opposite of documented and no longer counts either.
        "doc": re.compile(
            r"^[ \t]*#\s*@(?:param|return|api|yield|raise|see|abstract|deprecated|note|example)|^=begin\s+(?:rdoc|pod)\b|^[ \t]*#\s*(?::yields:|:args:|:return:)|^[ \t]*#\s*(?:Description|Usage|Example|Summary):\s+",
            re.M | re.I,
        ),
        # 14. test (Testing & Assertions)
        # #2853 contract C3: the bare menu (`context`, `before`, `after`, `setup`,
        # `let`, `subject`, `assert[a-z_]*` matching the noun `assertions`) fired on
        # ordinary prose/comments. Anchor every everyday word to its rspec/minitest
        # form: describe/context to a description string or `do`, it/specify to a
        # description string, before/after to a hook call/`do`/`:each`/`:all`,
        # let/subject to `(`/`{`, expect to `(`, minitest assert/refute to the
        # `assert_<name>` or `assert(` call form, and setup/teardown to a `def`.
        # Ruby has no runtime `assert` keyword, so `assert*` stays test's (C1 n/a).
        "test": re.compile(
            r"\bRSpec\b"
            r"|\b(?:describe|context)\s*(?:['\"(]|do\b)"
            r"|\b(?:it|specify)\s+['\"]"
            r"|\b(?:before|after)\s*(?:\(|do\b|\{|:each|:all|:suite)"
            r"|\b(?:let|subject)!?\s*(?:\(|\{)"
            r"|\bexpect\s*\("
            # #11121: the paren-less forms (`expect x`, `expect { }`, `expect do`), `describe Const`, one-line `it { }`, `is_expected`,
            # Capybara's `feature` / `scenario`, Minitest's `def test_x`. A method call `x.expect y` has a receiver and is not one.
            r"|(?<![.\w:@$])expect[ \t]+(?:\{|do\b|[@\w:'\"\[])"
            r"|\b(?:describe|context)[ \t]+[A-Z:]|\b(?:feature|scenario)[ \t]*\(?[ \t]*['\"]"
            r"|\bit[ \t]*(?:\{|do\b)|\bis_expected\b|\bexpect_any_instance_of\b"
            r"|\bdef[ \t]+test_[A-Za-z0-9_]{1,100}"
            r"|\b(?:assert|refute)(?:_[" + ID_CONTINUE + r"]+|\s*\()"
            r"|\bdef[ \t]+(?:setup|teardown)\b"
            # #12198: Minitest named (`Minitest::Mock.new`, `Minitest.after_run`, `< Minitest::Test`; one path is one site, C2),
            # its `flunk`, minitest/spec's `must_*` / `wont_*` expectations, RSpec's test doubles (`double("name")`,
            # `instance_double`, `allow(x).to receive`), its shared groups and the `around` hook.
            r"|\bMinitest\b(?:(?:::|\.)\w{1,60}){0,4}|\bflunk\b(?=[ \t]*(?:\(|['\"]|$))"
            r"|\.(?:must|wont)_[a-z_]{1,40}\b"
            r"|\b(?:instance|class|object)_(?:double|spy)\b|(?<![.\w:])(?:double|spy)(?:[ \t]*\([ \t]*|[ \t]+)(?:['\"]|:[A-Za-z_])"
            r"|(?<![.\w])allow(?:_any_instance_of)?[ \t]*\([^\n]{0,200}?\)[ \t]*\.(?:to|not_to|to_not)\b"
            r"|(?<![/\"'])\b(?:shared_examples(?:_for)?|shared_context|it_behaves_like|it_should_behave_like|include_examples"
            r"|include_context)\b(?=[ \t]*(?:\([ \t]*)?['\":A-Z])"
            r"|\baround[ \t]*(?:\(|do\b|\{|:each|:example)",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(  # #12170: starting, scheduling or awaiting work. `Mutex`, `Monitor` and `ConditionVariable` are `sync_locks`'.
            r"\bThread\.(?:new|start|fork)\b|\bRactor\.new\b|\bFiber\.(?:new|schedule)\b|\bAsync[ \t]*(?:\(|\{|do\b)|\.await\b"
            r"|\bConcurrent::(?:Future|Promises?|ScheduledTask|TimerTask|dataflow)\b|\bParallel\.(?:each|map|flat_map|each_with_index)\b"
            r"|\.perform_(?:later|async|in|at)\b|(?:[eE]xecutor|[pP]ool)\w{0,20}\.post\b|\.each[ \t]*\([ \t]*&:join\b"
            r"|(?:(?:[tT]hread|[wW]orker)\w{0,20}|\b(?:t|th|thr)\d?)\.join\b(?![ \t]*\(|[ \t]+['\"\d])|" + _TIMER_CALLS
        ),
        # 16. ui_framework (UI / View Components)
        "ui_framework": re.compile(
            r"\b(ActionView|render|render_to_string|ViewComponent::Base|Phlex::HTML|form_with|form_for|link_to|stylesheet_link_tag|Turbo|Stimulus|Hotwire)\b|<%|%>"
            # #12170: the other Action View tag helpers, and Ruby's Tk and GTK bindings.
            r"|(?<![\w.:])(?<!def )(?:button_to|content_tag|image_tag|javascript_include_tag|fields_for|form_tag|submit_tag"
            r"|text_field_tag|turbo_frame_tag|turbo_stream_from)(?=[ \t]|\()"
            r"|\b(?:Tk::Tile::|Tk)(?:Root|Toplevel|Frame|Label|Button|Entry|Text|Canvas|Checkbutton|CheckButton|Radiobutton"
            r"|RadioButton|Scale|Scrollbar|Listbox|Menu|Menubutton|Spinbox|Combobox|Notebook|Treeview|Progressbar)\.new\b"
            r"|\bTk\.(?:messageBox|mainloop|getOpenFile|getSaveFile|chooseColor)\b"
            r"|\.(?:pack|grid|place)[ \t]*(?:\([ \t]*)?(?:\{[ \t]*)?['\":]?(?:side|fill|expand|anchor|padx|pady|row|column|sticky|relx"
            r"|rely)\b['\"]?[ \t]*(?::|=>)"
            r"|\bGtk::(?!TreeIter|TreePath)[A-Z]\w{1,40}\.new\b|\.(?:pack_start|pack_end|show_all|set_child)\b"
            # #12206: FOX widgets, a GTK grid's `attach` with cell numbers, widget properties, the GTK main loop, Turbo streams.
            r"|\bFX(?:App|MainWindow|DialogBox|Button|Label|TextField|Text|CheckButton|RadioButton|ComboBox|ListBox|List|Table"
            r"|TreeList|Slider|Spinner|ProgressBar|Canvas|HorizontalFrame|VerticalFrame|Packer|Matrix|GroupBox|TabBook|TabItem"
            r"|MenuBar|MenuPane|MenuTitle|MenuCommand|ToolBar|StatusBar|Splitter|ScrollWindow|ImageFrame|Switcher|ToolTip)\.new\b"
            r"|\bFXMessageBox\.(?:information|question|warning|error)\b"
            r"|(?:[gG]rid|[tT]able)\.attach(?:[ \t]*\([ \t]*|[ \t]+)\w{1,60}[ \t]*,[ \t]*\d{1,4}[ \t]*,"
            r"|(?:[lL]abel|[bB]utton|_btn|[eE]ntry|[wW]indow|[dD]ialog)\.(?:set_markup|set_text|set_label|set_title)(?=[ \t(])"
            r"|\bGtk\.(?:main|main_quit|init)\b|\bturbo_stream\.(?:append|prepend|replace|update|remove|before|after)\b"
            r"|\b(?:f|form)\.(?:text_field|text_area|password_field|email_field|number_field|hidden_field|file_field|date_field"
            r"|check_box|radio_button|select|collection_select|label|submit)(?:[ \t]*\([ \t]*|[ \t]+)[:'\"]"
        ),
        # 17. closures (Closures / Anonymous Functions)
        # BUG FIX: all 4 alternatives shared one leading \b, but the
        # brace-block (`{ |x| ... }`) and stabby-lambda (`->(x) { ... }`)
        # forms both start with a non-word character (`{`/`-`) -- the
        # shared leading \b could only fire when a word char
        # immediately preceded them, never true for how these are
        # actually written (preceded by whitespace, `=`, or a line
        # start). Only the `do`-based forms ever matched; the brace
        # block and stabby lambda -- two of Ruby's most common closure
        # forms -- never did.
        # `->\s*(?:(...)[ \t]*)?\{`: the blanks before `{` read once, not by `\s*` and `[ \t]*` both (#3641)
        "closures": re.compile(r"\bdo\s*\|[^|]*\||\bdo\b|\{\s*\|[^|]*\||->\s*(?:\([^)]*\)[ \t]*)?\{"),
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            r"\$[" + ID_START + r"][" + ID_CONTINUE + r"]*|\b(ENV|ARGV|ARGF|STDIN|STDOUT|STDERR|RUBY_VERSION)\b"
        ),
        # 19. decorators (Decorators / Annotations)
        "decorators": None,  # #12095: ruby has no attribute syntax; `before_action` / `has_many` are method calls. Stated absence.
        # 20. generics (Generics / Type Parameters)
        "generics": None,  # #12095: ruby has no type parameters; `T::Array[..]` is a Sorbet library call and `Array[1, 2]` builds an array. Stated absence.
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\.(?:map|collect|select|reject|reduce|inject|filter_map|flat_map|each_with_object|partition|group_by)\b"
            # an argument list may sit between the method and its block: `.inject(0) {`, `.each_with_object([]) {` (#9442)
            r"(?:[ \t]*\((?:[^()\n]|\([^()\n]*\))*\))?(?:[ \t]*\{|\s*do)"
            # #12170: the for-each calls, the aggregates (ruling 2026-12-28) and the testing calls with a block
            r"|\.(?:each|each_with_index|each_slice|each_cons|each_pair|each_key|each_value|reverse_each|map!|select!|reject!"
            r"|collect_concat|sum|min_by|max_by|detect|find|find_all|find_index|any\?|all\?|none\?|count|to_h"
            r"|each_entry|zip|tally_by|chunk_while|slice_when|take_while|drop_while|delete_if|keep_if|transform_values"
            r"|transform_keys)(?:[ \t]*\([^()\n]{0,120}\))?(?:[ \t]*\{|[ \t]+do\b)"
            # #12170: the function handed over by name, `map(&:id)`, `inject(:+)`
            r"|\.(?:map|collect|select|reject|reduce|inject|filter|filter_map|flat_map|partition|group_by|each|sum|min_by|max_by"
            r"|detect|find|any\?|all\?|none\?|count|index_by|transform_values|transform_keys)"
            r"[ \t]*\((?:[^()\n]{0,60},[ \t]*)?&"
            r"|\.(?:reduce|inject)[ \t]*\((?:[^()\n]{0,60},[ \t]*)?:(?=[-+*/%&|^\w])"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # #12195 (owner ruling 2026-12-28): Numo's array types (`Numo::DFloat`), `Random`, and the require of the matrix,
        # bigdecimal or Numo libraries count too.
        "scientific": re.compile(
            r"\b(Math|Complex|Rational|Matrix|Vector|BigDecimal)\b|\bNumo::|\bRandom\.(?:new|rand|srand|new_seed|bytes)\b"
            r"|\brequire[ \t(]{1,4}[\"'](?:matrix|bigdecimal(?:/\w{1,20})?|numo/\w{1,20})[\"']"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Metaprogramming and runtime object extensions.
        # BUG FIX: `respond_to_missing\?` ends on `?` (non-word), so the
        # shared trailing \b could never fire. Never matched.
        "reflection_metaprogramming": re.compile(
            r"\b(?:method_missing|define_method|const_missing|included|extended|prepended|class\s*<<\s*self)\b"
            r"|respond_to_missing\?"
            # #10807: asking whether an instance or class variable exists (`safety` leaves this form out, #12186)
            r"|\bdefined\?(?=[ \t]{0,20}\(?[ \t]{0,20}@)"
            # #12131: a class-body call that generates methods
            r"|^[ \t]*(?:attr_(?:accessor|reader|writer)|delegate|def_(?:instance_)?delegators?)\b[ \t]*+(?:\([ \t]*+)?[:*\"']"
            r"|\.(?:const_get|const_set|const_defined\?|const_source_location|instance_variable_get|instance_variables|instance_variable_defined\?|class_variable_(?:get|set)|respond_to\?|instance_methods?|public_methods?|public_instance_methods?"
            r"|private_methods|singleton_methods?|singleton_class|define_singleton_method|(?:public_|private_|instance_)?method_defined\?|remove_method|undef_method|remove_const|alias_method|ancestors|methods)(?!\w)|\.method[ \t]*\(|\bObjectSpace\.each_object\b|(?<![\w.])(?:alias_method|undef_method|remove_method|respond_to\?)(?!\w)",
            re.M,
        ),
        # 24. import (Dependency Inclusions)
        "import": re.compile(
            # `load` as a command only: not a receiver call (`YAML.load`) nor an assignment (`load = 1`) (#9438)
            r"(?:\bautoload\b|" + _RB_KEYWORD_GUARD + r"(?:require|require_relative|load)\b)(?![ \t]*=(?![=~>]))"
            # #10807: one statement (contract C2). The next line is read only after `(`, `,`, `+` or `\`.
            r"(?:[^'\"\n;#(,+\\]|[(,+\\](?:[ \t\r]*+\n)?){0,300}+['\"]"
            # #10807: Gemfile / gemspec / Podfile / podspec declarations and Rails' `require_dependency`, as a statement
            # with a literal name
            r"|(?:^|;)[ \t]*(?:(?:gem|pod|require_dependency)"
            r"|(?:[a-z_]\w{0,60}\.)?add_(?:runtime_|development_)?dependency|[a-z_]\w{0,60}\.dependency)"
            r"(?:[ \t]{1,20}|[ \t]{0,20}\([ \t]{0,20})(?:'[\w.+/-]{1,200}'|\"[\w.+/-]{1,200}\")",
            re.M,
        ),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (RUBY) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Originally, this regex was anchored to the start of the
            # line `^[ \t]*`. While this perfectly prevented hallucinations on commented-out
            # imports, it completely blinded the import policy gate to Ruby's highly dynamic execution
            # patterns. Ruby developers frequently lazy-load dependencies inside methods
            # (e.g., `def parse; require 'json'; end`) or behind conditionals. The anchored
            # regex missed these entirely, allowing Trojans to slip through.
            #
            # THE FIX: The `^` anchor has been stripped. We now rely on the `\b` word
            # boundary to find the keywords anywhere in the file.
            #
            # [ THE OPTIONAL PARENTHESIS & AUTOLOAD SHIELD ]
            # Ruby methods do not require parentheses (e.g., `require 'json'` vs `require('json')`).
            # `autoload` takes a constant name before the path (`autoload :MyMod, 'path'`); only the path
            # is captured. Group 1: a path from the file's own directory. Group 2 / 3: a written literal. Group 4: mixins.
            # Group 5: the literal segments of a `File.join` from the file's own directory.
            # =====================================================================
            _RB_LOAD_CALL
            + _RB_DIR_PREFIX
            + r"([^'\"\n#]{1,300})['\"]|"
            + _RB_LOAD_CALL
            + r"(?:['\"]"
            + _RB_LITERAL_PATH
            + r"['\"]|%[qQwW]\W([^ \t\n\W]+)\W)"
            + _RB_NOT_JOINED
            + r"|"
            + _RB_MIXIN_CAPTURE
            + r"|"
            + _RB_LOAD_CALL
            + _RB_JOIN_PATH,
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 `Copyright:` out; YARD @author joins
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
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
        # #12170: a Rails render of a template, partial, action or view name (`render json:` renders none), Sinatra's template helpers and ERB.
        "ssr_boundaries": re.compile(
            r"\b(?:respond_to(?![?\w])|format\.(?:html|json)\b)"
            r"|(?<![\w.:@$])(?<!def )render(?:_to_string)?(?:[ \t]+|[ \t]*\([ \t]*)(?:(?:template|partial|action|layout|inline|file|html)[ \t]*:|[\"'@]|:\w)"
            r"|(?<![\w.:@$])(?<!def )(?:erb|haml|slim)(?:[ \t]+|[ \t]*\([ \t]*):\w"
            r"|\bERB\.new\((?:[^()\n]|\([^()\n]{0,80}\)){1,200}\)\.(?:result|run)|\.result_with_hash[ \t]*\(|\.result[ \t]*\([ \t]*binding\b"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # #12196: a publish / broadcast / emit call with arguments (`cond.broadcast` wakes threads, `post.publish` flips a
        # flag), Turbo broadcasts, broker clients and readiness waits (ruling 2026-12-26). `def publish` declares.
        "events": re.compile(
            r"(?<!def )(?<!def self\.)\b(?:broadcast|publish|emit)(?:\(|[ \t]{1,4}(?=[:\"'@\[]))"
            r"|(?<!def )(?<!def self\.)\bbroadcast_(?:\w{1,40}_to|to|append|prepend|replace|update|remove|render|refresh|action)(?:_later)?\b"
            r"|\bActiveSupport::Notifications\.instrument\b|(?<!def )\bnotify_observers\b"
            r"|\b(?:Bunny|Kafka|NIO::Selector)\.new\b|\b(?:NATS|MQTT::Client)\.(?:connect|new)\b|\bRdkafka::Config\.new\b"
            r"|\bproducer\.(?:produce|produce_async|deliver_messages)\b"
            r"|\b(?:IO|Kernel)\.select\b|\.wait_(?:readable|writable)\b"
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(r"\b(Dry::Container|Dry::AutoInject|include\s+Import|inject)\b"),
        # 34. macros (Preprocessor Directives / Macros)
        "macros": None,  # #12095: ruby has no macro system; `attr_accessor` / `scope` / `delegate` are run-time method calls. Stated absence.
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # #11125: FFI / Fiddle address types, `:pointer` in a signature or layout list, pointer reads and writes.
        # `FFI::MemoryPointer` is memory_alloc's.
        "pointers": re.compile(
            r"\b(?:FFI::(?:Auto)?Pointer|FFI::Function|Fiddle::(?:Pointer|Function|TYPE_VOIDP))\b"
            r"|(?:[\[,]|\btypedef[ \t(])[ \t]*:pointer\b"
            r"|\.(?:read|write|get|put)_(?:array_of_)?pointer\b"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #12170 (ruling 2026-12-27): a sized request: `Array.new(n)`, `String.new(capacity:)`, IO::Buffer, Fiddle and FFI memory,
        # a buffer's `resize`. `Worker.new` and `Class#allocate` are no sites.
        # #12208: `Fiddle.malloc` / `realloc`, a mapped or string-backed IO::Buffer and a pre-sized `[nil] * n`. The collector's
        # controls (`GC.start`) and `ObjectSpace` request nothing.
        "memory_alloc": re.compile(
            r"\bFFI::MemoryPointer\b|\bFiddle\.(?:malloc|realloc)\b"
            r"|(?<![\w)\]])\[(?:0(?:\.0)?|-1|nil|false|true)\][ \t]*\*[ \t]*\w"
            r"|\bArray\.new[ \t]*\("
            + SIZED_ARG
            + r"|\bString\.new[ \t]*\([^)\n]{0,60}capacity:|\bIO::Buffer\.(?:new|for|map|string)\b|\bFiddle::Pointer\.malloc\b"
            r"|\b\w{0,30}[Bb]u(?:f|ffer)\w{0,10}\.resize[ \t]*\("
        ),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"\b(?:Rails\.logger|Logger\.new|SemanticLogger|(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)?logger)\.(?:debug|info|warn|error|fatal|unknown)\b"
            # #12194: the Syslog module, prometheus-client instruments (receiver named like the metric kind), and
            # OpenTelemetry spans. `StatsD.increment` and `ActiveSupport::Notifications.instrument` are ruled out (2026-12-27).
            r"|\bSyslog\.(?:debug|info|notice|warning|warn|err|crit|alert|emerg|log)\b"
            r"|\b\w{0,30}(?:counter|gauge|histogram|summary|metric)\w{0,10}\.(?:increment|decrement|observe|set)[ \t]*\("
            r"|\.[ \t]*(?:in_span|start_span|add_event)[ \t]*[({]?"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # #9331 (family validity, cause: the rule counts another construct): bare `\bp\b` / `\bprint\b` / `\bwarn\b` matched a block
        # parameter (`{ |p| ... }`), `p.name`, `logger.warn` (a framework call: telemetry's), a `def puts` override and a word in a
        # string. Count the Kernel call form only: no receiver, not a `def`, and called with `(` or an argument. The console
        # objects `$stdout` / `$stderr` / `STDOUT` / `STDERR` are the console themselves; any other receiver is a writer.
        "debug_prints": re.compile(
            r"(?<![\w.:@$|&])(?<!def )(?:puts|print|printf|putc|pp|p|warn)\b"
            r"(?=\(|[ \t]+(?![=.,;)\]}|&?+*/<>%-]|:[ \t]|(?:if|unless|and|or|then|do|end|rescue|while|until)\b)\S)"
            r"|\$std(?:out|err)\.(?:puts|print|printf|write)\b|\bSTD(?:OUT|ERR)\.(?:puts|print|printf|write)\b"
            # #12170: appended to the console, `$stderr << text`, and the rest of the console object's writers
            r"|(?:\$std(?:out|err)|\bSTD(?:OUT|ERR))(?:[ \t]*<<(?![~-])|\.(?:p|pp|putc|syswrite|write_nonblock)\b)"
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            r"\b(Integer|Float|String|Array|Hash|Complex|Rational)\b\s*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<=[\w)\]\"'?!])(?<!\d)(?<!SecureRandom)(?<!Random)(?<!\bresp)(?<!response)(?<!request)\.bytes\b(?![ \t]*(?:\(|=))|\.each_byte\b"
            r"|\.force_encoding\b(?=[ \t]*\(|[ \t]+[\w\"'])|\.encode[ \t]{0,8}\(?[ \t]{0,8}(?:"
            + CHARSET_NAME
            + r"|(?:::)?Encoding\b)"
            r"|\.(?:unpack1?|pack)[ \t]{0,8}\(?[ \t]{0,8}[\"'][CcUaA]\*[\"']"
            # #12203: the core `to_*` conversions, called on a receiver or as a `&:` block (`def self.to_s` declares one)
            r"|(?:(?<!\.)(?<!def self)\.|&:)(?:to_(?:s|i|f|r|c|a|h|d|sym|str|int|ary|hash|set|date|time|datetime)|ord|chr)"
            r"(?![\w?!]|[ \t]*=(?![=~]))"
            # #12203: text to a date or a time
            r"|\b(?:Date|DateTime|Time|Time\.zone)\.(?:parse|strptime|iso8601)\b"
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # BUG FIX: `exit!` ends on `!` (non-word), so a shared trailing \b could never fire: it has its own alternative.
        # #12185: Kernel `exit`, `flunk` and `throw :tag` are counted with no receiver (`Kernel.` / `Process.` also end the
        # process). `def exit`, `thread.exit`, a `:exit` symbol, an `exit:` key, `exit?` and `exit = 1` are not the call.
        "panics_and_aborts": re.compile(
            r"\b(?:raise|fail|abort)\b|\bexit!"
            r"|\b(?:Kernel|Process)(?:\.|::)exit\b(?![?!])"
            r"|(?<![\w.:@$&|])(?<!def )(?:exit|flunk)(?!\w|[?!.]|:(?!:)|[ \t]*(?:=(?![=~])|,))"
            r"|(?<![\w.:@$&|])(?<!def )throw\b(?=[ \t]*\(?[ \t]*:[\w\"'])"
            r"|(?<![\w.])T\.absurd\b"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #9331 (family validity, cause: a missing form): Kernel#sleep is the pause whatever its argument, so `sleep(timeout)`,
        # `sleep delay` and `Kernel.sleep 1` count, not only a numeric literal. A `def sleep`, `sleep = x`, a `:sleep` symbol,
        # a `sleep:` key, `obj.sleep` and `sleep_time` are not the call.
        "thread_sleeps": re.compile(
            r"\bKernel\.sleep\b"
            r"|(?<![\w.@$:])(?<!def[ \t])sleep(?:\(|[ \t]+(?![=:]|do\b)[\w\"'(@$:.\[-])"
            # #12170: the timed waits: `cond.wait(mutex, 5)`, `thread.join(5)`, `queue.pop(timeout: 3)`, `IO.select(nil, nil, nil, t)`,
            # and the deferrals of concurrent-ruby and EventMachine. `cond.wait(mutex)` waits without a limit.
            r"|\.wait[ \t]*\([ \t]*@{0,2}\w+[ \t]*,[ \t]*[^ \t)]|\.(?:wait|join)[ \t]*\([ \t]*\d"
            r"|\.(?:pop|shift|deq|push|enq)[ \t]*\([^()\n]{0,60}?\btimeout:"
            # #12197: the limit as a name or keyword, and the other calls that take one: a future's `value`, a semaphore's
            # `try_acquire`, IO's readiness waits (the fourth argument of `IO.select` is its limit), Timeout and Async.
            r"|\.(?:wait|join)[ \t]*\([ \t]*(?:timeout:|@{0,2}\w{0,30}timeout\w{0,30}[ \t]*\))"
            r"|(?:future|promise|thread|ivar)\w{0,20}\.value!?[ \t]*\([ \t]*(?:\d|\w{0,30}timeout)"
            r"|\.try_acquire[ \t]*\([ \t]*\d{1,6}[ \t]*,[ \t]*[\w@]"
            r"|\.(?:wait_readable|wait_writable|wait_priority)[ \t]*\((?![ \t]*(?:\)|nil\b))"
            r"|\bIO\.select[ \t]*\((?:[ \t]*(?:nil|\[[^\[\]\n]{0,80}\]|@{0,2}\w{1,40})[ \t]*,){3}[ \t]*(?!nil\b)[\w@]"
            r"|\bTimeout(?:\.|::)timeout\b|\.with_timeout[ \t]*\("
            r"|(?:\b|_)(?:mutex|lock|task|Task\.current)\.sleep(?:\([ \t]*|[ \t]{1,4})[\w@]"
            # #12197: the deferrals: concurrent-ruby, EventMachine, Sidekiq's `perform_in` and ActiveJob's `set(wait:)`
            r"|\bConcurrent::(?:ScheduledTask|TimerTask)\.(?:execute|new)\b|\.perform_(?:in|at)\b"
            r"|\.set[ \t]*\([^()\n]{0,60}?\bwait(?:_until)?:|\bdeliver_later[ \t]*\([^()\n]{0,60}?\bwait(?:_until)?:|"
            + _TIMER_CALLS
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #9331 (family validity, cause: the rule counts another construct): a bare `\^` matched the anchor of a regex literal
        # (`/^foo/`, `[^a]`), and `~` the squiggly heredoc `<<~EOS`. Count an operator between operands: `^`, `&`, `|` with an
        # operand before and a space after (so a block parameter `|x|`, `&block`, `&.`, `&&`, `||` are out), `<<` / `>>` shifts
        # with a number operand or a `>>`, the op-assignments `^= &= |= <<= >>=`, and the unary complement `~x`.
        # #12200: an array literal after `&` / `|` (`keys & [a, b]`) makes it a set operation, not a mask (ruling 2026-12-28).
        "bitwise_ops": re.compile(
            r"(?<=[\w)\]])[ \t]+[\^&|](?![&|=.:\w(\[@$])[ \t]+(?=[\w(@$:!-])"
            r"|(?<![|&])[\^&|<>]{1,2}=(?!=)(?<=[ \t][\^&|]=)|(?<=[ \t])(?:<<|>>)=(?=[ \t])"
            r"|\b\d[\w]*[ \t]*(?:<<|>>)(?![<>=~-])|(?<=[\w)\]])[ \t]+(?:<<|>>)[ \t]+\d|(?<=[\w)\]])[ \t]+>>[ \t]+(?=[\w(@$:])"
            r"|(?<![\w=!<~\"'/\\:.-])~(?=[\w(@$])"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: the lock calls and regions, written without parens; `Mutex.new`, `require 'monitor'` and a variable named `lock` are not
            # sites (owner ruling 2026-12-26). `.signal` / `.wait` / `.broadcast` have other meanings, so they need a condition's name.
            r"\.[ \t]*(?:synchronize|mon_synchronize|mon_enter|mon_try_enter|mon_exit|lock!?|unlock|try_lock|with_lock|with_(?:read|write)_lock|(?:acquire|release)_(?:read|write)_lock"
            r"|try_acquire|acquire|flock|compare_and_set)(?![\w?!]|[ \t]*=[^=])|(?<![\w.:])synchronize[ \t]*(?:do\b|\{)|(?<![\w.:@])lock!"
            r"|(?:cv|[cC]ond(?:ition)?|[cC]ondvar|[lL]atch|[bB]arrier|[eE]vent|[sS]em(?:aphore)?)\w{0,40}\.[ \t]*(?:wait|signal|broadcast|release|count_down)(?![\w?!])"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"\b(freeze|frozen_string_literal|immutable)\b"),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: Ruby calls need no parens (`file.close`), so a method call counts by its dot. `File.open(p) do |f|` and its kin, and a line
            # holding `ensure`, open a teardown region; the block form is one site. `closed?` and `x.close = v` are neither.
            r"(?<!def )(?<!def self\.)\b(?:close|dispose|shutdown|cleanup)\b\s*\(|\bGC\.start\b|http\.finish\b(?!\?)"
            r"|(?<!def self)\.[ \t]*(?:close|close!|close_read|close_write|shutdown|disconnect!?|unlink|dispose|rmtree)(?![\w?(]|[ \t]*=[^=])"
            r"|\bFile\.(?:delete|unlink)\b|\bFileUtils\.(?:rm|remove)\w*|\bDir\.(?:rmdir|delete|unlink|mktmpdir)\b|\bTempfile\.create\b"
            r"|\b(?:[A-Z][\w:]{0,60}\.(?:open|popen)|Net::\w{1,20}\.start|(?<![\w.:])open)\b(?:(?!\)\.)[^\n{|]){0,200}?(?:\bdo|\{)[ \t]*\|"
            r"|^[ \t]*ensure[ \t]*(?:;|$)|(?:[tT]imer|[sS]ubscription)\w{0,40}&?\.[ \t]*(?:cancel|unsubscribe)\b",
            re.M,
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Visibility modifiers in Ruby.
        "encapsulation": re.compile(r"\b(private|protected)\b"),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(
            r"\.subscribe\(|\.on\(|\baddEventListener\b"
            + r"|\bSignal\.trap\b|(?<![\w.:])trap[ \t]*(?:\([ \t]*)?['\":]|\bat_exit\b|\.add_observer\b|\.psubscribe\b|(?<!def )\bstream_(?:from|for)\b"
            r"|\bListen\.to\b"
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # #11121: the other disabled-group and pending forms (`xcontext`, `xspecify`, `pending "x"`, test-unit's `omit "x"`)
        "test_skip": re.compile(
            r"\b(?:skip|xit|xdescribe)\b|\b(?:xcontext|xspecify|xscenario|xfeature)\b"
            r"|\b(?:pending|omit)(?:[ \t]+['\"]|[ \t]*\(|[ \t]+do\b)"
            + r"|\bomit_(?:if|unless)\b|\bskip_(?:if|unless)\b"
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Ruby Specifics) ---
        # auth_middleware (#3004): devise's filter registration and session query,
        # cancancan's ability query, pundit's authorize call, and the credential
        # check. The `!`/`?` suffixes and the `[@:]` argument anchor keep plain
        # identifiers and definitions out.
        "auth_middleware": re.compile(
            r"\bbefore_action[ \t]+:authenticate_[" + ID_CONTINUE + r"]+!?"
            r"|(?<!def )(?<!def\t)(?<!self\.)\bauthenticate_[" + ID_CONTINUE + r"]+!"
            r"|\buser_signed_in\?"
            r"|\bcan\?[ \t]*(?:\([ \t]*)?:"  # one blank run unless a `(` splits it, linear (#3641)
            r"|\bauthorize[ \t]+[@:][" + ID_CONTINUE + r"]"
            r"|\.valid_password\?\("
            # #12170: `has_secure_password`'s and BCrypt's checks, devise's sign-in and sign-out, cancancan's `authorize!` / `cannot?`, the Warden
            # and Rack::Auth middleware, Rails' HTTP auth, and a GRANT / REVOKE statement run from code.
            r"|\.authenticate[ \t]*\(|(?<![\w.:@$])(?<!def )sign_(?:in|out)(?:\(|[ \t]+[:@a-z])|(?<!def )\bauthorize!|\bcannot\?[ \t]*(?:\([ \t]*)?:"
            r"|\bload_and_authorize_resource\b(?!:)|\buse[ \t]*\(?[ \t]*(?:Warden::Manager|Rack::Auth::\w{1,20})\b"
            r"|\bBCrypt::Password\.new\([^()\n]{1,80}\)[ \t]*(?:==|\.is_password\?)|(?<!def )\bhttp_basic_authenticate_with\b"
            r"|(?<!def )\bauthenticate_(?:or_request_)?with_http_(?:basic|token|digest)\b"
            r"|\b(?:execute|exec|exec_query)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # #12209: encode as well as decode. json, yaml, csv, rexml and Marshal are the standard library; Nokogiri is the one library.
        "serialization_parsing": re.compile(
            r"\b(?:JSON\.(?:parse!?|generate|pretty_generate|dump|load|load_file)|(?:YAML|Psych)\.(?:load|safe_load|unsafe_load|load_file|safe_load_file|dump|safe_dump|load_stream)"
            r"|Marshal\.(?:load|dump)|CSV\.(?:parse|parse_line|generate|generate_line|read|foreach|open|table)|REXML::Document\.new|Nokogiri::(?:XML|HTML)|Oj\.(?:load|dump)"
            r"|MessagePack\.(?:pack|unpack))\b"
            r"|\.(?:to_json|to_yaml|to_csv)\b"
        ),
        # #9331: add the regex LITERAL (`/re/` after `(`, `[`, `,`, `=`, `~` or `when`/`if`/`unless`/`return`, where a `/` can only open a
        # literal, never divide; `%r{}`), `!~`, and the `Regexp.compile` / `Regexp.union` constructors the contract names.
        "regex_execution": re.compile(
            # #12170: `gsub` / `sub` / `scan` with a plain string pattern search for that text: no expression is evaluated
            # (`match` turns a string into one, so it stays).
            r"\bRegexp\.(?:new|compile|union)\b|\.match\b|\.(?:scan|g?sub)\b(?!!?[ \t]*(?:\([ \t]*)?['\"])|[=!]~"
            r"|(?:[(\[,=~]|\b(?:when|if|unless|return))[ \t]*/(?![ \t=*/])[^/\n]+/[imxounse]*"
            r"|%r(?=[{(\[<|!/])"
        ),
        # #9331: `sleep` is not a clock value (time_date_logic contract; thread_sleeps owns it). Count a call on the stdlib calendar
        # classes (Time.now / at / parse / mktime, Date.today / parse, DateTime.*), the monotonic clock, Benchmark, and the
        # formatting calls strftime / iso8601 / httpdate / rfc2822 / xmlschema.
        # #12205: with ActiveSupport's durations, zones and calendar steps, and the core zone conversions.
        "time_date_logic": re.compile(
            r"\b(?:Time|Date|DateTime)\.[a-z_]|\bProcess\.clock_gettime\b|\bBenchmark\.[a-z_]"
            r"|\bActiveSupport::(?:Duration|TimeZone)(?:\.[a-z_]|\[)"
            r"|\b\d[\d_]{0,15}\.(?:seconds?|minutes?|hours?|days?|weeks?|fortnights?|months?|years?)(?:\.(?:ago|from_now))?\b"
            r"|\.(?:strftime|iso8601|httpdate|rfc2822|xmlschema|to_fs|to_formatted_s|getlocal|getutc|localtime|in_time_zone|utc"
            r"|(?:next|prev)_(?:day|week|month|quarter|year)|(?:beginning|end)_of_(?:minute|hour|day|week|month|quarter|year)"
            r"|from_now)\b(?![?=:])"
        ),
        # BUG FIX: `system\s*\(` ends on `(` and `%x\{` both starts and
        # ends on non-word characters (`%` / `{`) -- the shared \b
        # boundaries could never fire for either. Neither ever matched.
        "ipc_rpc_bridges": re.compile(
            r"\b(?:Open3|IO\.popen|TCPSocket)\b|\bsystem\s*\(|%x\{"
            # #12170: pipes, the other socket classes and their sends, DRb, a Fiddle foreign function, XML-RPC and a gRPC stub.
            r"|\bIO\.pipe\b|\b(?:UNIXSocket|UNIXServer|UDPSocket|TCPServer)\.(?:new|open|pair)\b|(?<!::)\bSocket\.(?:new|tcp|unix|pair)\b"
            r"|\.sendmsg(?:_nonblock)?[ \t(]|\b(?:sock|socket|\w{1,30}_sock(?:et)?)\.send[ \t(]"
            r"|\bDRb\.start_service\b|\bDRbObject\.new\w{0,10}\b|\bFiddle(?:::Function\.new|\.dlopen)\b|\bXMLRPC::Client\.new\w{0,2}\b|::Stub\.new\b"
            # A gRPC server or channel, a spawned process, an FFI library and its functions, a named pipe, a RabbitMQ connection.
            r"|\bGRPC::(?:RpcServer|Core::(?:Channel|Server))\.new\b|\b(?:Process|PTY)\.spawn[ \t(]|\bFile\.mkfifo\b|\bBunny\.new\b"
            r"|(?<![\w.:])(?:ffi_lib|attach_function)[ \t(]+[:'\"\[A-Z]"
        ),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation primitive; host config is file I/O or backtick command
        # text (their owners'). `add_index` is DDL on the application's own tables,
        # not shared system config (#10807).
        "system_config_mutation": None,
    },
}
