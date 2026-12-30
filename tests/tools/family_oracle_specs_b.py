"""Tree-sitter oracle specs for Ruby, PHP, Lua and shell (bash), batch B of the keyword-family validity tool (#8863).

Import this module after `family_oracle` / `family_oracle_ts` are on sys.path; it fills `family_oracle_ts.SPECS` and registers a
`BOracle` for each language so `family_oracle.score(db, src, "ruby")` works unchanged. `Spec` itself is the repository class: nothing
here edits it. What the repository `TreeSitterOracle` cannot express (receiver-aware callee matching, per-language operator and
statement rules, per-language doc and parameter reading) lives in `BOracle`, a subclass that overrides `index` and `count`.

Callee patterns (see `match`): "puts" = receiverless call (or Kernel.puts); "File.read" = exact receiver.method (namespace prefixes ok);
"Time." = any method on that receiver; "*.read" = that method on any receiver. Names are lowercased for PHP (case-insensitive language).
Every callee list is the author's reading of the family contract in gitgalaxy/standards/signal_contracts.py, justified per line.
"""

from __future__ import annotations

import collections
import re
from typing import NamedTuple

import family_oracle_ts as fts
from family_oracle_ts import Spec, TreeSitterOracle, _fs, _text

# --------------------------------------------------------------------------------------------------------------------------
# Ruby (grammar: ruby). Functions: method, singleton_method. Calls: `call` (receiver/method fields).
# --------------------------------------------------------------------------------------------------------------------------
_RUBY_CALLS = {
    # Kernel#puts/print/p/pp/printf/putc write to stdout, warn to stderr: ad-hoc console output. $stdout/$stderr/STDOUT/STDERR are the console
    # objects themselves (a writer variable such as `io.puts` is NOT listed: that is a writer, not the console).
    "print": (
        "puts",
        "print",
        "p",
        "pp",
        "printf",
        "putc",
        "warn",
        "$stdout.puts",
        "$stdout.print",
        "$stdout.printf",
        "$stdout.write",
        "$stderr.puts",
        "$stderr.print",
        "$stderr.printf",
        "$stderr.write",
        "STDOUT.puts",
        "STDOUT.print",
        "STDOUT.printf",
        "STDOUT.write",
        "STDERR.puts",
        "STDERR.print",
        "STDERR.printf",
        "STDERR.write",
    ),
    # Kernel#sleep is the only core sleep. Timeout.timeout is a deadline, not a delay (not listed).
    "sleep": ("sleep",),
    # =~ and !~ are binary nodes, a regex literal is its own node type; here: Regexp constructors and Regexp/String/MatchData#match(?).
    "regex": ("Regexp.new", "Regexp.compile", "Regexp.union", "*.match", "*.match?"),
    # Time/Date/DateTime are the stdlib calendar classes (any call on them: now, at, parse, mktime, strptime, today, new ...);
    # strftime/iso8601/httpdate/rfc2822/xmlschema are the formatting calls; Process.clock_gettime is the monotonic clock; Benchmark times blocks.
    "time": (
        "Time.",
        "Date.",
        "DateTime.",
        "Process.clock_gettime",
        "Benchmark.",
        "*.strftime",
        "*.iso8601",
        "*.httpdate",
        "*.rfc2822",
        "*.xmlschema",
    ),
    # File/IO/Dir/FileUtils/Tempfile are the stdlib file facilities; Net::HTTP/Socket/TCPSocket/TCPServer/UDPSocket/URI.open the network;
    # Kernel#open/gets/readlines/readline read; read/write/readlines/binread/binwrite/open on any receiver (Pathname, IO, File) are data movement.
    # Excluded: File.exist?/File.join/File.basename (metadata and path string work, not data movement), close (cleanup's).
    "io": (
        "File.read",
        "File.write",
        "File.open",
        "File.binread",
        "File.binwrite",
        "File.readlines",
        "File.foreach",
        "File.delete",
        "File.unlink",
        "File.rename",
        "File.new",
        "File.copy_stream",
        "File.symlink",
        "File.chmod",
        "File.truncate",
        "IO.",
        "Dir.glob",
        "Dir.entries",
        "Dir.children",
        "Dir.each_child",
        "Dir.mkdir",
        "Dir.rmdir",
        "Dir.foreach",
        "Dir.[]",
        "FileUtils.",
        "Tempfile.",
        "Net::HTTP.",
        "Socket.",
        "TCPSocket.",
        "TCPServer.",
        "UDPSocket.",
        "UNIXSocket.",
        "URI.open",
        "open",
        "gets",
        "readlines",
        "readline",
        "*.read",
        "*.write",
        "*.readlines",
        "*.binread",
        "*.binwrite",
        "*.open",
        "*.mkpath",
        "*.rmtree",
        "*.readpartial",
    ),
    # raise/fail raise; throw is non-local exit; exit/exit!/abort end the process (Kernel and Process forms).
    "bailout": ("raise", "fail", "throw", "exit", "exit!", "abort", "Process.exit", "Process.exit!", "Process.abort"),
}

# --------------------------------------------------------------------------------------------------------------------------
# PHP (grammar: php). Functions: function_definition, method_declaration. Names are lowercased.
# --------------------------------------------------------------------------------------------------------------------------
_PHP_CALLS = {
    # var_dump/print_r/var_export/debug_zval_dump/printf/vprintf are stdout dumps; `echo` and `print` are statement nodes (print_node_types).
    # print_r/var_export with a true 2nd argument return a string and are excluded in BOracle._php_returns_string.
    "print": ("var_dump", "print_r", "var_export", "debug_zval_dump", "printf", "vprintf"),
    # sleep family of core PHP.
    "sleep": ("sleep", "usleep", "time_nanosleep", "time_sleep_until"),
    # PCRE preg_* evaluate; mb_ereg* are the multibyte regex functions. preg_quote only escapes (not listed).
    "regex": (
        "preg_match",
        "preg_match_all",
        "preg_replace",
        "preg_replace_callback",
        "preg_replace_callback_array",
        "preg_split",
        "preg_grep",
        "mb_ereg",
        "mb_eregi",
        "mb_ereg_replace",
        "mb_eregi_replace",
        "mb_split",
        "mb_ereg_match",
    ),
    # Core clock/calendar functions, plus the DateTime family constructed with `new` or a static call (datetime::createfromformat).
    "time": (
        "time",
        "date",
        "gmdate",
        "mktime",
        "gmmktime",
        "strtotime",
        "microtime",
        "hrtime",
        "idate",
        "getdate",
        "localtime",
        "checkdate",
        "strftime",
        "gmstrftime",
        "date_default_timezone_set",
        "date_default_timezone_get",
        "date_create",
        "date_create_immutable",
        "date_diff",
        "date_add",
        "date_sub",
        "date_parse",
        "date_parse_from_format",
        "date_format",
        "date_interval_create_from_date_string",
        "timezone_open",
        "datetime",
        "datetimeimmutable",
        "dateinterval",
        "datetimezone",
        "dateperiod",
        "datetime.",
        "datetimeimmutable.",
        "dateinterval.",
        "datetimezone.",
    ),
    # Core file, stream, socket and curl functions move data to/from the outside; mysqli/PDO/pg are external data stores.
    # Excluded: fclose (cleanup's), file_exists/is_file/is_dir (metadata), include/require (import's), header (response metadata).
    "io": (
        "file_get_contents",
        "file_put_contents",
        "fopen",
        "fread",
        "fwrite",
        "fputs",
        "fgets",
        "fgetc",
        "fgetcsv",
        "fputcsv",
        "fscanf",
        "file",
        "readfile",
        "fpassthru",
        "unlink",
        "rename",
        "copy",
        "mkdir",
        "rmdir",
        "touch",
        "tempnam",
        "tmpfile",
        "scandir",
        "glob",
        "opendir",
        "readdir",
        "fsockopen",
        "pfsockopen",
        "stream_socket_client",
        "stream_socket_server",
        "stream_get_contents",
        "curl_exec",
        "move_uploaded_file",
        "readline",
        "mysqli_connect",
        "mysqli_query",
        "pg_connect",
        "pg_query",
        "pdo",
        "mysqli",
    ),
    # die()/exit() end the process (die is a function node, exit an exit_statement); throw is a throw_expression node.
    "bailout": ("die", "exit"),
}

# --------------------------------------------------------------------------------------------------------------------------
# Lua (grammar: lua). Functions: function_declaration (name field), function_definition bound to a name. Calls: function_call.
# --------------------------------------------------------------------------------------------------------------------------
_LUA_CALLS = {
    # print and io.write go to the default output; io.stdout/io.stderr:write are the console handles.
    "print": ("print", "io.write", "io.stdout.write", "io.stderr.write"),
    # Lua's standard library has no sleep; these are the near-universal host-library names (LuaSocket, OpenResty, luaposix).
    # loader.delay(us) is the FreeBSD boot-loader Lua API's blocking delay; os.execute("sleep N") is handled in BOracle.
    "sleep": (
        "socket.sleep",
        "ngx.sleep",
        "posix.sleep",
        "posix.usleep",
        "posix.unistd.sleep",
        "posix.unistd.usleep",
        "loader.delay",
    ),
    # Lua patterns are not POSIX regular expressions; string.find/match/gmatch/gsub are the pattern-matching operators (the closest analogue),
    # lrexlib (rex_pcre / rex.) and the `re` module are real regex. Method-form :find is scored only with a string-literal first argument.
    "regex": (
        "string.find",
        "string.match",
        "string.gmatch",
        "string.gsub",
        "*.match",
        "*.gmatch",
        "*.gsub",
        "rex_pcre.",
        "rex_posix.",
        "rex.",
        "re.match",
        "re.find",
        "re.gsub",
    ),
    # os.time/date/clock/difftime are the entire standard clock and calendar library.
    "time": ("os.time", "os.date", "os.clock", "os.difftime"),
    # io.open/lines/read/input/output/popen/tmpfile open streams; os.remove/rename are cleanup's and tmpname only returns a name
    # (#9339); file handles are read/written with :read/:write/:lines/:seek (method calls only). `require`/`dofile` are imports (not listed), io.write is the console (print above).
    "io": (
        "io.open",
        "io.lines",
        "io.read",
        "io.input",
        "io.output",
        "io.popen",
        "io.tmpfile",
        "*.read",
        "*.write",
        "*.lines",
        "*.seek",
    ),
    # error() raises; os.exit ends the process. assert is a conditional check (not listed).
    "bailout": ("error", "os.exit"),
}

# --------------------------------------------------------------------------------------------------------------------------
# Shell (grammar: bash). Functions: function_definition. Calls: `command` nodes (command_name word); callee = basename of the command word.
# --------------------------------------------------------------------------------------------------------------------------
_SH_CALLS = {
    # echo/printf (and print in ksh/zsh) write to the terminal; BOracle drops them when piped on, captured in $(...) or redirected to a file.
    "print": ("echo", "printf", "print"),
    # The only sleeping commands: sleep(1) and the obsolete usleep.
    "sleep": ("sleep", "usleep"),
    # grep family / sed / awk evaluate regular expressions; `[[ x =~ re ]]` is a binary_expression handled in BOracle. fgrep and grep -F are
    # fixed-string but share the command, so they are not separated.
    "regex": ("grep", "egrep", "sed", "awk", "gawk", "mawk", "rg", "pcregrep"),
    # date prints/formats clocks, time (keyword/command) measures, hwclock/uptime/cal read the clock; $EPOCHSECONDS-style variables in BOracle.
    "time": ("date", "time", "hwclock", "uptime", "cal"),
    # Commands whose job is moving file/network data: cat cp mv rm rmdir mkdir touch ln tee dd (files), curl wget scp rsync nc ncat (network),
    # read/mapfile/readarray read stdin or fds, mktemp creates a file. File redirections (> >> <) are added in BOracle.
    "io": (
        "cat",
        "cp",
        "mv",
        "rm",
        "rmdir",
        "mkdir",
        "touch",
        "ln",
        "tee",
        "dd",
        "curl",
        "wget",
        "scp",
        "rsync",
        "nc",
        "ncat",
        "read",
        "mapfile",
        "readarray",
        "mktemp",
    ),
    # exit ends the shell process. return only leaves the function; kill/die are not language constructs.
    "bailout": ("exit",),
}

_RUBY = Spec(
    "ruby",
    (".rb", ".rake", ".gemspec", ".ru"),
    _fs("method", "singleton_method"),
    _fs("block", "do_block", "lambda"),
    # arms: if/unless/elsif/while/until/for/when/in_clause/ternary/modifiers; `else` handled in BOracle (arm of if/case only);
    # rescue/ensure are handlers, excluded by branch_rule_contract.md corollary 1.
    _fs(
        "if",
        "unless",
        "elsif",
        "while",
        "until",
        "for",
        "when",
        "in_clause",
        "conditional",
        "if_modifier",
        "unless_modifier",
        "while_modifier",
        "until_modifier",
    ),
    _fs(),
    _fs("call"),
    _RUBY_CALLS,
    regex_node_types=_fs("regex"),
    skip_families=_fs("struct_decorators"),  # Ruby has no annotation/attribute syntax on declarations
)
_PHP = Spec(
    "php",
    (".php", ".inc", ".phtml"),
    _fs("function_definition", "method_declaration"),
    _fs("anonymous_function", "arrow_function"),
    _fs(
        "if_statement",
        "else_if_clause",
        "else_clause",
        "for_statement",
        "foreach_statement",
        "while_statement",
        "do_statement",
        "case_statement",
        "default_statement",
        "match_conditional_expression",
        "match_default_expression",
        "conditional_expression",
    ),
    _fs("throw_expression", "exit_statement"),
    _fs(
        "function_call_expression",
        "member_call_expression",
        "nullsafe_member_call_expression",
        "scoped_call_expression",
        "object_creation_expression",
    ),
    _PHP_CALLS,
)
_LUA = Spec(
    "lua",
    (".lua",),
    _fs("function_declaration"),
    _fs("function_definition"),
    _fs("if_statement", "elseif_statement", "else_statement", "for_statement", "while_statement", "repeat_statement"),
    _fs(),
    _fs("function_call"),
    _LUA_CALLS,
    skip_families=_fs(
        "struct_decorators"
    ),  # Lua has no annotation syntax (LuaCATS ---@ lines are doc comments, scored as doc)
)
_SH = Spec(
    "bash",
    (".sh", ".bash", ".ksh", ".zsh", ".bats"),
    _fs("function_definition"),
    _fs(),
    _fs(
        "if_statement",
        "elif_clause",
        "else_clause",
        "for_statement",
        "c_style_for_statement",
        "while_statement",
        "case_item",
        "ternary_expression",
    ),
    _fs(),
    _fs("command"),
    _SH_CALLS,
    # Shell has no anonymous callables, no annotation syntax and no doc convention in the language (a comment block above a function is a
    # comment; shdoc-style tags are a third-party generator, not scored).
    skip_families=_fs("struct_closures", "struct_decorators", "is_documented"),
)

# --------------------------------------------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------------------------------------------
_SIMPLE_RECV = {
    "ruby": {
        "constant",
        "scope_resolution",
        "identifier",
        "instance_variable",
        "class_variable",
        "global_variable",
        "self",
    },
    "php": {"variable_name", "name", "qualified_name", "relative_scope"},
    "lua": {"identifier", "dot_index_expression"},
}
_SH_SKIP_PREFIX = {"sudo", "command", "builtin", "nohup", "env", "nice", "exec", "xargs", "time"}
_SH_TIME_VARS = {"EPOCHSECONDS", "EPOCHREALTIME", "SECONDS"}
_SH_STD_DEV = {"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/stdin", "/dev/fd"}


def match(recv: str | None, name: str, pats: tuple[str, ...]) -> str | None:
    r = (recv or "").lstrip(".")
    for p in pats:
        if p.startswith("*."):
            if recv is not None and name == p[2:]:
                return p
        elif p.endswith("."):
            c = p[:-1]
            if recv is not None and (r == c or r.endswith("." + c)):
                return p
        elif "." in p:
            c, m = p.rsplit(".", 1)
            if name == m and recv is not None and (r == c or r.endswith("." + c)):
                return p
        elif name == p and (recv is None or recv == "Kernel"):
            return p
    return None


def _op(node) -> str:
    o = node.child_by_field_name("operator")
    if o is not None:
        return _text(o)
    for c in node.children:
        if not c.is_named:
            return c.type
    return ""


def _recv_text(lang: str, rn) -> str:
    if rn is None:
        return None  # type: ignore[return-value]
    t = _text(rn).replace("::", ".").replace("->", ".").replace("?.", ".").replace(":", ".")
    if rn.type in _SIMPLE_RECV[lang]:
        t = "".join(t.split())
        return t.lstrip("\\.").replace("\\", ".")
    return "()"


def _contiguous_comments(node, comment_types=("comment",)) -> list:
    """Comment nodes directly above `node` with no blank line between them, nearest first."""
    out = []
    prev = node.prev_sibling
    want = node.start_point[0] - 1
    while prev is not None and prev.type in comment_types and prev.end_point[0] >= want:
        out.append(prev)
        want = prev.start_point[0] - 1
        prev = prev.prev_sibling
    return out


# --------------------------------------------------------------------------------------------------------------------------
# PHP `test` (docs/test_rule_contract.md): PHPUnit, Mockery, Prophecy and Pest. One site per declaration or call chain (#11121)
# --------------------------------------------------------------------------------------------------------------------------
# Shell `test` (#11125): shunit2 (kward/shunit2) and bats-core with bats-assert / -support / -file.
_SH_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a shunit2 `assert*` / `fail*` command; in a file that sources shunit2 also "
        "`fail`, `startSkipping` / `endSkipping` / `suite_addTest`, that source command, and a `test*` or fixture function "
        "declaration; in a bats file `run`, `load`, `skip`, `bats_*`, the `assert_*` / `refute_*` helpers and a fixture "
        "declaration (not a name the file itself defines)"
    ),
    "test",
)
_SHUNIT_ASSERT = re.compile(
    r"assert(?:Not)?(?:Equals|Same|Contains|Null)|assertTrue|assertFalse|failNot(?:Equals|Same|Found)|fail(?:Same|Found)"
)
_SHUNIT_WORDS = frozenset({"fail", "startSkipping", "endSkipping", "suite_addTest"})
_SHUNIT_FIXTURES = frozenset({"setUp", "tearDown", "oneTimeSetUp", "oneTimeTearDown"})
_BATS_WORDS = re.compile(r"run|load|skip|fail|bats_\w+|(?:assert|refute)(?:_\w+)?")
_BATS_FIXTURES = frozenset({"setup", "teardown", "setup_file", "teardown_file"})


class _ShTestFile(NamedTuple):
    shunit: bool  # sources shunit2
    bats: bool  # a bats shebang, a bats library command, or a `load` of a test helper
    defined: frozenset[str]  # the functions the file declares


def _sh_command(node) -> tuple[str, str]:
    """(command name, the text of its first argument) of a `command` node."""
    name = node.child_by_field_name("name")
    if name is None:
        return "", ""
    arg = next((c for c in node.named_children if c != name and c.type != "variable_assignment"), None)
    return _text(name), _text(arg) if arg is not None else ""


def _sh_sources_shunit(name: str, arg: str) -> bool:
    return name in (".", "source") and "shunit" in arg.lower() and "helper" not in arg.lower()


def _sh_test_file(root) -> _ShTestFile:
    shunit = False
    text = _text(root)
    bats = text.startswith("#!") and "bats" in text.split("\n", 1)[0]
    defined: set[str] = set()
    for node in _walk(root):
        if node.type == "function_definition":
            defined.add(_text(node.child_by_field_name("name")))
        elif node.type == "command":
            name, arg = _sh_command(node)
            shunit = shunit or _sh_sources_shunit(name, arg)
            bats = bats or name in ("@test", "bats_load_library", "bats_require_minimum_version")
            bats = bats or (name == "load" and ("bats" in arg or "test_helper" in arg))
    return _ShTestFile(shunit, bats, frozenset(defined))


def _sh_test_declaration(fn, file: _ShTestFile) -> str | None:
    name = _text(fn.child_by_field_name("name"))
    if file.shunit and (name in _SHUNIT_FIXTURES or name.startswith("test")):
        return "test*()" if name.startswith("test") else f"{name}()"
    return f"{name}()" if file.bats and name in _BATS_FIXTURES else None


def _sh_test_call(node, file: _ShTestFile) -> str | None:
    name, arg = _sh_command(node)
    if _sh_sources_shunit(name, arg):
        return "source shunit2"
    if name in file.defined:
        return None
    if _SHUNIT_ASSERT.fullmatch(name):
        return name
    if file.shunit and name in _SHUNIT_WORDS:
        return name
    return name if file.bats and _BATS_WORDS.fullmatch(name) else None


_PHP_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a PHPUnit test or fixture method of a test class (`testX`, `#[Test]`, `@test`, "
        "`setUp`), a framework assertion or expectation call, a PHPUnit, Mockery or Prophecy mock or stubbing word, or a bare Pest "
        "call, one site per chain (not the `assert()` statement: safety's, corollary 1; not argument matchers or data providers)"
    ),
    "test",
)
_PHP_TEST_BASE = re.compile(r"(TestCase|TestBase)$")
_PHP_TEST_NAME = re.compile(r"(Tests?|TestCases?|TestBase)$|(Test|Mock|Spy)\w*Trait$")
_PHP_FIXTURES = _fs("setup", "teardown", "setupbeforeclass", "teardownafterclass")
_PHP_TEST_ATTRIBUTES = _fs("test", "before", "after", "beforeclass", "afterclass")
_PHP_TEST_DOCTAG = re.compile(r"(?m)^\s*(?:/\*\*|\*)\s*@(test|before|after|beforeClass|afterClass)\b")
_PHP_OWN_RECEIVERS = _fs("this", "self", "static")
_PHP_MOCKS = _fs(
    "createmock",
    "createstub",
    "createpartialmock",
    "createconfiguredmock",
    "createconfiguredstub",
    "createmockforintersectionofinterfaces",
    "createstubforintersectionofinterfaces",
    "createtestproxy",
    "getmockbuilder",
    "getmockforabstractclass",
    "getmockfortrait",
    "getmockfromwsdl",
    "prophesize",
)
_PHP_OWN_WORDS = re.compile(r"assert(?!$)|expect(?!$)|fail$|marktestskipped$|marktestincomplete$")
# said on a mock, whatever variable holds it
_PHP_MOCK_WORDS = re.compile(
    r"expects$|will(?:return\w*|throwexception)$|should(?:not)?(?:receive|havereceived)$|should(?:not)?be(?:en)?called\w*$"
)
_PHP_PEST = _fs("test", "it", "expect", "beforeeach", "aftereach", "beforeall", "afterall")
_PHP_CHAIN_LINKS = _fs(
    "function_call_expression",
    "member_call_expression",
    "nullsafe_member_call_expression",
    "scoped_call_expression",
)


class _PhpTestFile(NamedTuple):
    classes: dict[str, str]  # lowercased local alias -> the imported name (`use A\\B as C;`)
    functions: dict[str, str]  # the same for `use function`
    methods: frozenset[str]  # lowercased method and function names the file declares


def _php_test_file(root) -> _PhpTestFile:
    """What the file under `root` imports and declares, as far as a `test` site depends on it."""
    classes: dict[str, str] = {}
    functions: dict[str, str] = {}
    methods: set[str] = set()
    for node in _walk(root):
        if node.type in ("method_declaration", "function_definition"):
            methods.add(_text(node.child_by_field_name("name")).lower())
        elif node.type == "namespace_use_declaration":
            prefix = next((_text(c) + "\\" for c in node.named_children if c.type == "namespace_name"), "")
            for clause in (c for c in _walk(node) if c.type == "namespace_use_clause"):
                # `use function A\\b;` carries the word on the clause, `use function A\\{b, c};` on the declaration
                into = functions if any(c.type == "function" for c in (*node.children, *clause.children)) else classes
                names = [_text(c) for c in clause.named_children if c.type != "function"]
                full = (prefix + names[0]).lstrip("\\")
                alias = names[1] if len(names) > 1 else full.rsplit("\\", 1)[-1]
                into[alias.lower()] = full
    return _PhpTestFile(classes, functions, frozenset(methods))


def _php_in_test_class(fn) -> bool:
    """`fn` is a method of a test class: one that extends a `*TestCase` / `*TestBase`, or a class or trait named as a test."""
    node = fn.parent
    while node is not None:
        if node.type in ("class_declaration", "trait_declaration"):
            base = next((c for c in node.children if c.type == "base_clause"), None)
            if base is not None and _PHP_TEST_BASE.search(_text(base).strip()):
                return True
            return bool(_PHP_TEST_NAME.search(_text(node.child_by_field_name("name"))))
        node = node.parent
    return False


def _php_declaration(fn) -> str | None:
    """The token of a test or fixture declaration: once per method, however many marks say so."""
    if fn.type != "method_declaration" or not _php_in_test_class(fn):
        return None
    name = _text(fn.child_by_field_name("name")).lower()
    if name.startswith("test"):
        return "testX()"
    if name in _PHP_FIXTURES:
        return name
    for attributes in (c for c in fn.children if c.type == "attribute_list"):
        for attribute in (a for a in _walk(attributes) if a.type == "attribute"):
            mark = _text(attribute.named_children[0]).rsplit("\\", 1)[-1].lower()
            if mark in _PHP_TEST_ATTRIBUTES:
                return f"#[{mark}]"
    for comment in _contiguous_comments(fn):
        found = _PHP_TEST_DOCTAG.search(_text(comment)) if _text(comment).startswith("/**") else None
        if found:
            return f"@{found.group(1)}"
    return None


def _php_class_is(node, file: _PhpTestFile, full: str) -> bool:
    """`node` names the class `full`: written whole, or imported by a `use`."""
    text = _text(node)
    if text.lstrip("\\").lower() == full.lower():
        return True
    head, sep, rest = text.partition("\\")
    return (file.classes.get(head.lower(), "") + sep + rest).lower() == full.lower()


def _php_test_link(node, file: _PhpTestFile, in_test: bool) -> str | None:
    """The `test` token one call of a chain would be a site of."""
    if node.type == "function_call_expression":
        function = node.child_by_field_name("function")
        if function is None or function.type not in ("name", "qualified_name"):
            return None
        path = _text(function).lstrip("\\")
        path = file.functions.get(path.lower(), path)
        name = path.rsplit("\\", 1)[-1]
        if path.lower().startswith("phpunit\\framework\\"):
            return name if name.startswith("assert") else None
        low = name.lower()
        if "\\" in path or low in file.methods:
            return None
        args = node.child_by_field_name("arguments")
        first = args.named_children[0] if args is not None and args.named_children else None
        first_text = _text(first)
        if low in ("test", "it"):
            return low if first_text.startswith(("'", '"')) else None
        if low in ("mock", "spy"):
            return low if first_text.endswith("::class") else None
        return low if low in _PHP_PEST else None
    if node.type == "scoped_call_expression":
        scope = node.child_by_field_name("scope")
        name = _text(node.child_by_field_name("name")).lower()
        if _text(scope).lower() in _PHP_OWN_RECEIVERS:
            return _php_own_word(name, file, in_test)
        if _php_class_is(scope, file, "PHPUnit\\Framework\\Assert"):
            return f"Assert::{name}" if name.startswith(("assert", "fail", "marktest")) else None
        if _php_class_is(scope, file, "Mockery"):
            return f"Mockery::{name}" if name in ("mock", "spy", "namedmock") else None
        # `TestCase::fail()`: the framework's assertions, inherited by a test case
        if _text(scope).endswith("TestCase") and name.startswith(("assert", "fail", "marktest")):
            return f"TestCase::{name}"
        # a facade's fake (`Queue::assertPushed`); any other `Assert` class is a runtime guard
        if in_test and name.startswith("assert") and not _text(scope).endswith("Assert"):
            return name
        return None
    if node.type not in ("member_call_expression", "nullsafe_member_call_expression"):
        return None
    receiver = node.child_by_field_name("object")
    name = _text(node.child_by_field_name("name")).lower()
    if _text(receiver) == "$this":
        site = _php_own_word(name, file, in_test)
        if site:
            return site
    if not in_test:
        return None
    # `$response->assertStatus(200)`: a framework's own assertion on the object under test
    if _PHP_MOCK_WORDS.match(name) or (name.startswith("assert") and name != "assert" and _text(receiver) != "$this"):
        return name
    return None


def _php_own_word(name: str, file: _PhpTestFile, in_test: bool) -> str | None:
    """`$this->X()` / `self::X()` / `static::X()` of a test class, unless the file declares `X` itself."""
    if not in_test or name in file.methods:
        return None
    return name if name in _PHP_MOCKS or _PHP_OWN_WORDS.match(name) else None


def _php_test_call(node, file: _PhpTestFile, in_test: bool) -> str | None:
    """`_php_test_link`, once per chain: a link whose receiver already holds a site is not a second one."""
    site = _php_test_link(node, file, in_test)
    inner = node
    while site is not None:
        if inner.type in ("member_call_expression", "nullsafe_member_call_expression", "member_access_expression"):
            inner = inner.child_by_field_name("object")
        elif inner.type == "parenthesized_expression":
            inner = inner.named_children[0]
        else:
            break
        if _php_test_link(inner, file, in_test):
            return None
    return site


# --------------------------------------------------------------------------------------------------------------------------
# Ruby `test` (docs/test_rule_contract.md): Minitest, Rails, RSpec and Mocha. One site per declaration or call chain (#11121)
# --------------------------------------------------------------------------------------------------------------------------
_RUBY_TEST_FAMILY = (
    "def_test",
    "test",
    (
        "a site that engages a testing framework: a test or fixture method of a test class (`test_x`, `setup`, `teardown`), a "
        "Minitest or Rails assertion (`assert*`, `refute*`, `flunk`, `must_*` / `wont_*`), an RSpec expectation, double or DSL "
        "call, a Mocha or Minitest mock or stubbing word, one site per chain (not argument matchers, and not `skip`: test_skip's)"
    ),
    "test",
)
_RUBY_TEST_BASE = re.compile(r"(TestCase|IntegrationTest|SystemTestCase|Test|Spec)$")
_RUBY_TEST_NAME = re.compile(r"(Tests?|TestCases?|TestHelpers?|Assertions|Spec)$")
_RUBY_FIXTURES = _fs("setup", "teardown", "before_setup", "after_setup", "before_teardown", "after_teardown")
_RUBY_ASSERTIONS = re.compile(r"(assert|refute)(_\w+[?!]?)?$|flunk$")
# receiverless words of a test context: RSpec's expectations and doubles, Mocha's mocks
_RUBY_OWN_WORDS = _fs(
    "expect",
    "is_expected",
    "allow",
    "expect_any_instance_of",
    "allow_any_instance_of",
    "double",
    "instance_double",
    "class_double",
    "object_double",
    "spy",
    "instance_spy",
    "class_spy",
    "object_spy",
    "stub_const",
    "it_behaves_like",
    "include_examples",
    "include_context",
    "mock",
    "stub",
    "stub_everything",
    "stub_request",
)
# DSL calls: a site only when they open a block (`it "x" do`), so a local or a plain method of that name is not one
_RUBY_DSL = _fs(
    "test",
    "it",
    "specify",
    "describe",
    "context",
    "shared_examples",
    "shared_context",
    "before",
    "after",
    "around",
    "setup",
    "teardown",
    "let",
    "let!",
    "subject",
)
# said on an object under test or on a mock, whatever variable holds it
_RUBY_RECEIVER_WORDS = re.compile(
    r"(stubs|expects|expect|stub|stub_any_instance|should|should_not|should_receive|should_not_receive)$|(must|wont)_\w+[?!]?$"
)
_RUBY_FRAMEWORKS = re.compile(r"(::)?(RSpec|Mini[Tt]est|Mocha)(::|$)")


def _ruby_holds_tests(node) -> bool:
    """The class or module `node` itself defines a `test_*` method that asserts: shared tests, whatever its name."""
    body = node.child_by_field_name("body")
    for method in body.named_children if body is not None else ():
        if method.type != "method" or not _text(method.child_by_field_name("name")).startswith("test_"):
            continue
        for n in _walk(method):
            word = (
                n.child_by_field_name("method") if n.type == "call" and not n.child_by_field_name("receiver") else None
            )
            if word is not None and _RUBY_ASSERTIONS.match(_text(word)):
                return True
    return False


def _ruby_in_test_context(fn) -> bool:
    """`fn` sits in a test class or module (by superclass, name or asserting `test_*` methods) or a `describe` block."""
    node = fn.parent
    while node is not None:
        if node.type in ("class", "module"):
            base = node.child_by_field_name("superclass")
            if base is not None and _RUBY_TEST_BASE.search(_text(base).strip()):
                return True
            if _RUBY_TEST_NAME.search(_text(node.child_by_field_name("name"))) or _ruby_holds_tests(node):
                return True
        elif (
            node.type == "call"
            and node.child_by_field_name("block") is not None
            and _text(node.child_by_field_name("method")) in ("describe", "context")
        ):
            return True
        node = node.parent
    return False


def _ruby_declared(root) -> frozenset[str]:
    """The method names the file under `root` declares: a call of one is the file's own, not the framework's."""
    return frozenset(
        _text(n.child_by_field_name("name")) for n in _walk(root) if n.type in ("method", "singleton_method")
    )


def _ruby_declaration(fn) -> str | None:
    """The token of a test or fixture declaration."""
    if fn.type != "method" or not _ruby_in_test_context(fn):
        return None
    name = _text(fn.child_by_field_name("name"))
    if name.startswith("test_"):
        return "def test_"
    return f"def {name}" if name in _RUBY_FIXTURES else None


def _ruby_test_link(node, declared: frozenset[str], in_test: bool) -> str | None:
    """The `test` token one call of a chain would be a site of."""
    if node.type == "identifier":
        # `flunk` / `is_expected` with no argument is not a `call` node
        name = _text(node)
        parent = node.parent
        if parent is not None and parent.type == "call" and parent.child_by_field_name("method") == node:
            return None
        return name if in_test and name in ("flunk", "is_expected") and name not in declared else None
    if node.type != "call":
        return None
    method = node.child_by_field_name("method")
    if method is None:
        return None
    name = _text(method)
    receiver = node.child_by_field_name("receiver")
    if receiver is not None:
        if _RUBY_FRAMEWORKS.match(_text(receiver)):
            return f"{_text(receiver)}.{name}"
        return name if in_test and _RUBY_RECEIVER_WORDS.match(name) else None
    if not in_test or name in declared:
        return None
    if _RUBY_ASSERTIONS.match(name) or name in _RUBY_OWN_WORDS:
        return name
    return name if name in _RUBY_DSL and node.child_by_field_name("block") is not None else None


def _ruby_test_call(node, declared: frozenset[str], in_test: bool) -> str | None:
    """`_ruby_test_link`, once per chain: a link whose receiver already holds a site is not a second one."""
    site = _ruby_test_link(node, declared, in_test)
    inner = node
    while site is not None and inner is not None:
        if inner.type == "call":
            inner = inner.child_by_field_name("receiver")
        elif inner.type == "parenthesized_statements" and inner.named_children:
            inner = inner.named_children[-1]
        else:
            break
        if inner is not None and _ruby_test_link(inner, declared, in_test):
            return None
    return site


# #11125: `state_mutation` (`fts._MUTATION_FAMILY`). PHP, Ruby and shell declare no local by assigning, so every assignment
# is a write (Ruby's first binding too, #2817); a parameter default, a property, `static`, `global` and a constant are not.
_PHP_ARRAY_MUTATORS = frozenset(
    [
        "array_push",
        "array_pop",
        "array_shift",
        "array_unshift",
        "array_splice",
        "array_multisort",
        "shuffle",
        "sort",
        "rsort",
        "usort",
        "uasort",
        "uksort",
        "asort",
        "arsort",
        "ksort",
        "krsort",
        "natsort",
        "natcasesort",
    ]
)
_PHP_WRITES = _fs(
    "assignment_expression",
    "augmented_assignment_expression",
    "reference_assignment_expression",
    "update_expression",
)
_RUBY_MUTATORS = frozenset(
    [
        "push",
        "pop",
        "shift",
        "unshift",
        "insert",
        "concat",
        "clear",
        "delete",
        "delete_at",
        "delete_if",
        "keep_if",
        "fill",
        "replace",
        "store",
        "append",
        "prepend",
    ]
)
_RUBY_BANGS = frozenset(
    f"{name}!"
    for name in [
        "merge",
        "update",
        "gsub",
        "sub",
        "map",
        "collect",
        "select",
        "filter",
        "reject",
        "sort",
        "sort_by",
        "uniq",
        "compact",
        "flatten",
        "reverse",
        "rotate",
        "shuffle",
        "slice",
        "transform_keys",
        "transform_values",
        "strip",
        "lstrip",
        "rstrip",
        "chomp",
        "chop",
        "squeeze",
        "upcase",
        "downcase",
        "capitalize",
        "swapcase",
        "tr",
        "tr_s",
        "delete",
        "delete_prefix",
        "delete_suffix",
        "succ",
        "next",
        "encode",
        "scrub",
        "unicode_normalize",
    ]
)


def _php_mutation_site(node) -> str | None:
    if node.type in _PHP_WRITES:
        return node.type
    if node.type == "function_call_expression":
        name = _text(node.child_by_field_name("function")).lstrip("\\")
        return name if name in _PHP_ARRAY_MUTATORS else None
    return None


def _ruby_mutation_site(node) -> str | None:
    """An assignment to anything but a constant, a mutator or core bang method on a receiver, or a `<<` append."""
    t = node.type
    if t in ("assignment", "operator_assignment"):
        left = node.child_by_field_name("left")
        return None if left is None or left.type in ("constant", "scope_resolution") else t
    if t == "call" and node.child_by_field_name("receiver") is not None:
        name = _text(node.child_by_field_name("method"))
        return name if name in _RUBY_MUTATORS or name in _RUBY_BANGS else None
    if t == "binary" and _text(node.child_by_field_name("operator")) == "<<":
        left = node.child_by_field_name("left")
        return None if left is not None and left.type == "integer" else "<<"
    return None


_SH_ASSIGN_OPS = _fs("=", "+=", "-=", "*=", "/=", "%=", "**=", "<<=", ">>=", "&=", "^=", "|=")
_SH_LET_WRITE = re.compile(r"(?<![=!<>])=(?!=)|<<=|>>=|\+\+|--")


def _sh_in_arithmetic(node) -> bool:
    """Whether `node` sits in `(( ))`, `$(( ))` or a C-style `for` header, not in a `[ ]` / `[[ ]]` test."""
    parent = node.parent
    while parent is not None:
        if parent.type in ("arithmetic_expansion", "c_style_for_statement"):
            return True
        if parent.type == "compound_statement":
            return _text(parent).startswith("((")
        if parent.type in ("test_command", "command", "program", "do_group", "function_definition"):
            return False
        parent = parent.parent
    return False


def _sh_mutation_site(node) -> str | None:
    """A shell assignment (not a `declare` / `local` declaration, not one command's environment), an arithmetic write,
    `let`, `${x:=v}` or `printf -v`. `read` / `mapfile` are `io`'s and `unset` is `cleanup`'s (corollary 4)."""
    t = node.type
    parent = node.parent.type if node.parent is not None else ""
    if t == "variable_assignments":
        return None if parent == "declaration_command" else t
    if t == "variable_assignment":
        return None if parent in ("declaration_command", "variable_assignments", "command") else t
    if t == "binary_expression":
        return t if _op(node) in _SH_ASSIGN_OPS and _sh_in_arithmetic(node) else None
    if t in ("postfix_expression", "unary_expression"):
        return t if any(c.type in ("++", "--") for c in node.children) and _sh_in_arithmetic(node) else None
    if t == "expansion":
        return ":=" if any(c.type in ("=", ":=") and not c.is_named for c in node.children) else None
    if t == "command":
        name = _text(node.child_by_field_name("name"))
        args = [_text(a) for a in node.children_by_field_name("argument")]
        if name == "let":
            return "let" if any(_SH_LET_WRITE.search(a) for a in args) else None
        if name == "printf" and args and args[0].startswith("-v"):
            return "printf -v"
    return None


_LUA_MUTATORS = _fs("table.insert", "table.remove", "table.move", "table.sort")


def _lua_mutation_site(node) -> str | None:
    """An assignment that is not a `local` declaration, or an in-place `table.` mutator. A table constructor's `k = v` is a
    `field`, not an assignment."""
    if node.type == "assignment_statement":
        return None if node.parent is not None and node.parent.type == "variable_declaration" else "="
    if node.type == "function_call":
        name = _text(node.child_by_field_name("name"))
        return name if name in _LUA_MUTATORS else None
    return None


_MUTATION_SITES = {
    "php": _php_mutation_site,
    "ruby": _ruby_mutation_site,
    "bash": _sh_mutation_site,
    "lua": _lua_mutation_site,
}


class BOracle(TreeSitterOracle):
    """Per-language oracle for ruby / php / lua / bash."""

    def __init__(self, spec: Spec) -> None:
        super().__init__(spec)
        self.lang = spec.ts_name
        if self.lang == "bash":
            self.families += (fts.Family(*_SH_TEST_FAMILY),)
        if self.lang == "php":
            self.families += (fts.Family(*_PHP_TEST_FAMILY), fts.Family(*fts._FREEZE_FAMILY))
        if self.lang == "ruby":
            self.families += (fts.Family(*_RUBY_TEST_FAMILY),)
        if self.lang in ("ruby", "lua", "bash"):
            self.families += (fts.Family(*fts._FREEZE_FAMILY),)
        if self.lang in _MUTATION_SITES:
            self.families += (fts.Family(*fts._MUTATION_FAMILY),)
        self._php_file: tuple[bytes, _PhpTestFile] | None = None  # the last file read, by its bytes
        self._ruby_file: tuple[bytes, frozenset[str]] | None = None  # the same, for the names a Ruby file declares
        self.stmt_parents = {
            "ruby": {
                "body_statement",
                "block_body",
                "program",
                "then",
                "else",
                "do",
                "begin",
                "ensure",
                "rescue",
                "when",
                "elsif",
                "if",
                "unless",
                "if_modifier",
                "unless_modifier",
                "while_modifier",
                "until_modifier",
            },
        }.get(self.lang, set())

    def _php_context(self, node) -> _PhpTestFile:
        while node.parent is not None:
            node = node.parent
        if self._php_file is None or self._php_file[0] != node.text:
            self._php_file = (node.text, _php_test_file(node))
        return self._php_file[1]

    def _ruby_context(self, node) -> frozenset[str]:
        while node.parent is not None:
            node = node.parent
        if self._ruby_file is None or self._ruby_file[0] != node.text:
            self._ruby_file = (node.text, _ruby_declared(node))
        return self._ruby_file[1]

    # ---------------------------------------------------------------- index
    def _names(self, node) -> list[str]:
        t = node.type
        nm = node.child_by_field_name("name")
        s = _text(nm)
        if not s:
            return []
        if self.lang == "ruby":
            names = [s]
            obj = node.child_by_field_name("object")
            if t == "singleton_method":
                names += ["self." + s, _text(obj) + "." + s]
            return names
        if self.lang == "lua":
            seg = re.split(r"[.:]", s)[-1]
            return list({s, seg, s.replace(":", ".")})
        return [s]

    def index(self, text: str) -> dict:
        if self._parser is None:
            self._parser = fts.get_parser(self.spec.ts_name)
        root = self._parser.parse(text.encode("utf-8", "surrogateescape")).root_node
        index: dict = {}
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type in self.spec.func_types:
                lines = {node.start_point[0] + 1}
                nm = node.child_by_field_name("name")
                if nm is not None:
                    lines.add(nm.start_point[0] + 1)
                for c in _contiguous_comments(node):  # a scan may key a function by its doc-comment's first line
                    lines.add(c.start_point[0] + 1)
                for name in self._names(node):
                    for ln in lines:
                        index.setdefault((name, ln), node)
            elif self.lang == "lua" and node.type == "function_definition":
                bound, bound_lines = self._lua_bound(node)
                for nm2 in {bound, re.split(r"[.:]", bound)[-1]} if bound else ():
                    for ln in bound_lines:
                        index.setdefault((nm2, ln), node)
            stack.extend(node.children)
        return index

    def _lua_bound(self, node) -> tuple[str, list[int]]:
        """`M.f = function() end`, `local f = function`, `{ f = function }`: the name a function literal is bound to."""
        e = node.parent  # expression_list
        p = e.parent if e is not None else None
        name = ""
        if p is not None and p.type == "assignment_statement" and e.type == "expression_list":
            vl = next((c for c in p.children if c.type == "variable_list"), None)
            if vl is not None and vl.named_child_count == 1:
                name = _text(vl.named_children[0])
        elif e is not None and e.type == "field":
            name = _text(e.child_by_field_name("name"))
            p = e
        if not name or p is None:
            return "", []
        lines = sorted(
            {
                node.start_point[0] + 1,
                p.start_point[0] + 1,
                (p.parent.start_point[0] + 1) if p.parent is not None else 1,
            }
        )
        return name, lines

    # ---------------------------------------------------------------- parameters, docs
    def _args(self, fn) -> int:
        if self.lang == "bash":
            return self._sh_args(fn)
        params = fn.child_by_field_name("parameters")
        if params is None:
            return 0
        return sum(1 for c in params.named_children if "comment" not in c.type)

    def _sh_args(self, fn) -> int:
        """Shell has no parameter list: the documented stand-in is the highest positional reference ($1..$n, ${n}) or $@ $* $# (args_rule_contract.md)."""
        best = 0
        stack = [fn.child_by_field_name("body") or fn]
        while stack:
            n = stack.pop()
            if n.type == "function_definition" and n is not fn:
                continue  # an inner function's positionals are its own
            stack.extend(n.children)
            if n.type == "variable_name" and n.text.isdigit() and n.text != b"0":
                best = max(best, int(n.text))
            elif n.type == "special_variable_name" and n.text in (b"@", b"*", b"#"):
                best = max(best, 1)
        return best

    def _documented(self, fn) -> bool:
        anchor = fn
        if self.lang == "ruby":
            # #9331: YARD and Sorbet attach the comment above a `sig { ... }` / `sig do ... end` to the method under it
            prev = fn.prev_sibling
            while (
                prev is not None
                and prev.type == "call"
                and _text(prev).lstrip().startswith("sig")
                and (prev.end_point[0] >= anchor.start_point[0] - 1)
            ):
                anchor, prev = prev, prev.prev_sibling
        com = _contiguous_comments(anchor)
        if not com:
            return False
        if self.lang == "php":
            return _text(com[0]).lstrip().startswith("/**")  # PHPDoc
        if self.lang == "lua":
            # LuaDoc / LDoc / LuaCATS: a `---` line (or `--[[--` block) in the comment block directly above
            return any(_text(c).lstrip().startswith(("---", "--[[--")) for c in com)
        if self.lang == "ruby":
            # YARD and RDoc: the comment block directly above `def` documents it (RDoc takes any such block; magic and linter comments are not docs)
            real = [
                c
                for c in com
                if not re.match(r"#\s*(rubocop:|typed:|frozen_string_literal|encoding:|sorbet:|:nodoc:)", _text(c))
            ]
            return bool(real)
        return False

    # ---------------------------------------------------------------- callee extraction
    def _callee(self, node) -> tuple[str | None, str] | None:
        t, lang = node.type, self.lang
        if lang == "ruby":
            m = node.child_by_field_name("method")
            if m is None:
                return None
            r = node.child_by_field_name("receiver")
            return (_recv_text(lang, r) if r is not None else None, _text(m))
        if lang == "php":
            if t == "function_call_expression":
                f = node.child_by_field_name("function")
                if f is None or f.type not in ("name", "qualified_name"):
                    return None
                return None, re.split(r"\\", _text(f))[-1].lower()
            if t in ("member_call_expression", "nullsafe_member_call_expression"):
                o, nm = node.child_by_field_name("object"), node.child_by_field_name("name")
                return _recv_text(lang, o).lower(), _text(nm).lower()
            if t == "scoped_call_expression":
                s, nm = node.child_by_field_name("scope"), node.child_by_field_name("name")
                return re.split(r"\\", _text(s))[-1].lower(), _text(nm).lower()
            if t == "object_creation_expression":
                for c in node.named_children:
                    if c.type in ("name", "qualified_name"):
                        return None, re.split(r"\\", _text(c))[-1].lower()
            return None
        if lang == "lua":
            f = node.child_by_field_name("name")
            if f is None:
                return None
            if f.type == "identifier":
                return None, _text(f)
            if f.type == "dot_index_expression":
                return _recv_text(lang, f.child_by_field_name("table")), _text(f.child_by_field_name("field"))
            if f.type == "method_index_expression":
                return _recv_text(lang, f.child_by_field_name("table")), _text(f.child_by_field_name("method"))
            return None
        if lang == "bash":
            cn = node.child_by_field_name("name")
            if cn is None:
                return None
            words = [cn] + [c for c in node.named_children if c is not cn and c.type == "word"]
            i = 0
            nm = _text(words[0]).rsplit("/", 1)[-1]
            while nm in _SH_SKIP_PREFIX and nm not in ("time",) and i + 1 < len(words):
                i += 1
                nm = _text(words[i]).rsplit("/", 1)[-1]
            return None, nm
        return None

    # ---------------------------------------------------------------- shell redirect and pipeline context
    def _sh_console_ok(self, cmd) -> bool:
        """echo/printf is console output unless piped on, captured, or written to a file (that is data flow, not a debug print)."""
        p = cmd.parent
        while p is not None and p.type in ("redirected_statement", "pipeline", "negated_command", "list"):
            if p.type == "pipeline" and cmd is not p.named_children[-1]:
                return False
            if p.type == "redirected_statement":
                for r in p.children:
                    if r.type == "file_redirect" and self._sh_file_dest(r) is not None:
                        return False
                    if r.type == "heredoc_redirect":
                        return False
            cmd, p = p, p.parent
        a = cmd.parent
        while a is not None:
            if a.type in ("command_substitution", "process_substitution"):
                return False
            if a.type == "function_definition":
                break
            a = a.parent
        return True

    def _sh_file_dest(self, r) -> str | None:
        """The file a file_redirect reads or writes, or None for fd duplication, stderr redirection and the standard devices."""
        op = _op(r)
        dest = next(
            (
                c
                for c in r.named_children
                if c.type in ("word", "string", "concatenation", "simple_expansion", "expansion")
            ),
            None,
        )
        if dest is None or ">&" in op or "<&" in op:
            return None
        fd = next((c for c in r.named_children if c.type == "file_descriptor"), None)
        if fd is not None and _text(fd) == "2":
            return None
        d = _text(dest).strip("\"'")
        if d in _SH_STD_DEV or d.startswith("/dev/fd"):
            return None
        return d

    # ---------------------------------------------------------------- count
    def _is_stmt_append(self, node) -> bool:
        """Ruby `a << x` / `a << x << y` used as a statement: the array/string append idiom, whose value is discarded (a shift would be pointless)."""
        n = node
        while (
            n.parent is not None
            and n.parent.type == "binary"
            and _op(n.parent) == "<<"
            and n.parent.child_by_field_name("left") == n
        ):
            n = n.parent
        return n.parent is not None and n.parent.type in self.stmt_parents

    def count(self, fn):
        spec, lang = self.spec, self.lang
        n: collections.Counter = collections.Counter()
        tokens: dict = collections.defaultdict(collections.Counter)

        def add(key: str, tok: str | None = None) -> None:
            n[key] += 1
            if tok:
                tokens[key][tok] += 1

        php_file = self._php_context(fn) if lang == "php" else None
        in_test = php_file is not None and _php_in_test_class(fn)
        declared = _php_declaration(fn) if php_file is not None else None
        ruby_names = self._ruby_context(fn) if lang == "ruby" else None
        if ruby_names is not None:
            in_test = _ruby_in_test_context(fn)
            declared = _ruby_declaration(fn)
            for token in fts._ruby_hidden_def(fn):
                add("encapsulation", token)
        sh_file = self._file_context(fn, _sh_test_file) if lang == "bash" else None
        if sh_file is not None:
            declared = _sh_test_declaration(fn, sh_file)
        if declared:
            add("test", declared)

        stack = list(fn.children)
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            if not node.is_named:
                continue
            t = node.type
            written = _MUTATION_SITES[lang](node) if lang in _MUTATION_SITES else None
            if written:
                add("mutation", written)
            # `<const>` is lua's added lock; `<close>` is a lifetime, not a lock
            if lang == "lua" and t == "attribute" and _text(node).strip("<> ") == "const":
                add("freeze", "<const>")
            if lang in ("lua", "php", "ruby"):
                for token in fts._pointer_sites(lang, node):
                    add("pointer", token)
            if lang in ("php", "ruby", "bash"):
                for token in fts._freeze_sites(lang, node):
                    add("freeze", token)
                for token in fts._encapsulation_sites(lang, node):
                    add("encapsulation", token)
            if php_file is not None and t in _PHP_CHAIN_LINKS:
                site = _php_test_call(node, php_file, in_test)
                if site:
                    add("test", site)
            if sh_file is not None and t == "command":
                site = _sh_test_call(node, sh_file)
                if site:
                    add("test", site)
            if ruby_names is not None and t in ("call", "identifier"):
                site = _ruby_test_call(node, ruby_names, in_test)
                if site:
                    add("test", site)
            if t in spec.branch_types:
                add("branch", t)
            if t in spec.closure_types and not (
                lang == "ruby" and t == "block" and node.parent is not None and node.parent.type == "lambda"
            ):
                add(
                    "closures", t
                )  # a `->(x) { }` literal is one closure: its `lambda` node, not also its `block` child
            if t in spec.throw_types:
                add("bailout", t)
            if t in spec.regex_node_types:
                add("regex", "regex-literal")
            # ---- operators
            op = ""
            if t in (
                "binary",
                "binary_expression",
                "operator_assignment",
                "augmented_assignment_expression",
                "boolean_operator",
            ) or (t == "unary" or t in ("unary_expression", "unary_op_expression")):
                op = _op(node)
            if t in ("binary", "binary_expression"):
                if op in ("&&", "||", "and", "or"):
                    add("short_circuit", op)
                elif lang == "php" and op == "??":
                    add("branch", op)  # value-selection operator: counts per branch_rule_contract.md ("stay dual")
                if (
                    (op in ("<<", ">>", "&", "|") or (op == "^" and lang != "lua"))  # Lua `^` is exponentiation (#9339)
                    or (lang == "lua" and op == "~")
                    or (lang == "bash" and op in ("<<=", ">>=", "^=", "&=", "|="))
                ):
                    skip = False
                    l, r = node.child_by_field_name("left"), node.child_by_field_name("right")
                    if lang == "ruby" and op in ("&", "|"):
                        # ruling 2026-12-28: a set or array intersection / union (`keys & %i[a b]`) is no bitwise operator
                        arrays = ("array", "string_array", "symbol_array")
                        skip = any(side is not None and side.type in arrays for side in (l, r))
                    elif lang == "ruby" and op == "<<" and not (l is not None and l.type == "integer"):
                        # `1 << n` shifts wherever it stands, a method's last expression included
                        lit = (
                            "string",
                            "array",
                            "hash",
                            "symbol",
                            "heredoc_beginning",
                            "bare_string",
                            "interpolation",
                            "string_array",
                        )
                        skip = (
                            (l is not None and l.type in lit)
                            or (r is not None and r.type in lit)
                            or self._is_stmt_append(node)
                        )
                    if not skip:
                        add("bitwise", op)
                if lang == "ruby" and op in ("=~", "!~"):
                    add("regex", op)
                if lang == "bash" and op == "=~":
                    add("regex", op)
            elif t in ("operator_assignment", "augmented_assignment_expression"):
                if op in ("<<=", ">>=", "^=", "&=", "|="):
                    add("bitwise", op)
                elif op in ("||=", "&&=") and lang == "ruby":
                    add("short_circuit", op)
                elif op == "??=" and lang == "php":
                    add("branch", op)
            elif t in ("unary", "unary_expression", "unary_op_expression") and op == "~":
                add("bitwise", "~")
            # ---- shell specifics
            if lang == "bash":
                if t == "list":
                    for c in node.children:
                        if not c.is_named and c.type in ("&&", "||"):
                            add("short_circuit", c.type)
                elif t == "file_redirect" and self._sh_file_dest(node) is not None:
                    add("io", "redirect")
                elif (
                    t == "variable_name"
                    and node.text.decode() in _SH_TIME_VARS
                    and node.parent is not None
                    and node.parent.type in ("simple_expansion", "expansion")
                ):
                    add("time", node.text.decode())
            # ---- ruby else arms
            if (
                lang == "ruby"
                and t == "else"
                and node.parent is not None
                and node.parent.type in ("if", "unless", "elsif", "case", "case_match")
            ):
                add("branch", "else")
            # ---- php statement nodes
            if lang == "php":
                if t in ("echo_statement", "print_intrinsic"):
                    add("print", t)
                if t == "unary_op_expression":
                    pass
            # ---- calls
            if t in spec.call_types:
                ce = self._callee(node)
                if ce is None:
                    continue
                recv, name = ce
                printed = False
                if lang == "bash" and name in ("echo", "printf", "print") and not self._sh_console_ok(node):
                    pass
                else:
                    hit = match(recv, name, spec.calls.get("print", ()))
                    if hit and not (
                        lang == "php" and name in ("print_r", "var_export") and self._php_returns_string(node)
                    ):
                        add("print", hit)
                        printed = True
                for key, pats in spec.calls.items():
                    if key == "print" or (key == "io" and printed):
                        continue
                    hit = match(recv, name, pats)
                    if not hit:
                        continue
                    if lang == "lua" and hit == "*.find":
                        continue
                    if lang == "lua" and key == "io" and hit in ("*.read", "*.write", "*.lines", "*.seek"):
                        # #9339: only a file-handle METHOD call (f:read) is a stream operation; pandoc.read / password.read are plain
                        # functions, and io.stdout:/io.stderr: are the console handles (print's).
                        fn = node.child_by_field_name("name")
                        if fn is None or fn.type != "method_index_expression" or recv in ("io.stdout", "io.stderr"):
                            continue
                    if (
                        lang == "ruby"
                        and key == "io"
                        and hit in ("*.read", "*.write", "*.open")
                        and recv in ("$stdout", "$stderr", "STDOUT", "STDERR")
                    ):
                        continue
                    add(key, hit)
                if lang == "lua" and recv == "os" and name == "execute":
                    args = node.child_by_field_name("arguments")
                    if (
                        args is not None
                        and args.named_children
                        and re.match(r"""["']\s*(sleep|usleep)\b""", _text(args.named_children[0]))
                    ):
                        add("sleep", 'os.execute("sleep")')
                if lang == "lua" and recv is not None and name == "find":
                    args = node.child_by_field_name("arguments")
                    if args is not None and args.named_children and args.named_children[0].type == "string":
                        add("regex", ":find")
        n["args"] = self._args(fn)
        if lang == "php":
            deco = [c for c in fn.children if c.type == "attribute_list"]
            # #8863: a parameter attribute (`#[\SensitiveParameter] $password`) is a metadata attribute on the declaration it
            # precedes, as for C# (family_oracle_specs_a); `formal_parameters` holds the parameters, never the body's closures.
            for params in (c for c in fn.children if c.type == "formal_parameters"):
                for prm in params.children:
                    deco.extend(al for al in prm.children if al.type == "attribute_list")
            cnt = sum(1 for d in deco for a in _walk(d) if a.type == "attribute")
            if cnt:
                n["decorators"] = cnt
                tokens["decorators"]["#["] += cnt
        if "is_documented" not in spec.skip_families:
            n["doc"] = 1 if self._documented(fn) else 0
        return n, tokens

    @staticmethod
    def _php_returns_string(node) -> bool:
        args = node.child_by_field_name("arguments")
        if args is None or len(args.named_children) < 2:
            return False
        return _text(args.named_children[1]).strip().lower() in ("true", "argument:true", "return: true")


def _walk(node):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(n.children)


SPECS: dict[str, Spec] = {"ruby": _RUBY, "php": _PHP, "lua": _LUA, "bash": _SH}


def register() -> None:
    for lang, spec in SPECS.items():
        fts.SPECS[lang] = spec
        fts._ORACLES[lang] = BOracle(spec)
    fts.SPECS["shell"], fts._ORACLES["shell"] = SPECS["bash"], fts._ORACLES["bash"]
