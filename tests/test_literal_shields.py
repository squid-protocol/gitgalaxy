"""Shield traps for `gitgalaxy/core/literal_shields.py`: each trap is a small snippet written from the language's OWN literal syntax,
with the expected blanked output marked in place.

A trap is the source with `⟦...⟧` around every stretch the shield must blank (literal delimiters, literal text, comments, the `#{`
and `}` around an interpolation hole). Everything outside the brackets must come back unchanged: interpolation-hole code, operators
(division, modulo, transpose, `foldl'`), and every line after an unterminated literal. The expected output is the source with the
bracketed stretches replaced by spaces (newlines kept), so one string is both the input and the answer.
"""

from __future__ import annotations

import re

import pytest

from gitgalaxy.core import literal_shields as ls

OPEN, CLOSE = "⟦", "⟧"


def _split(trap: str) -> tuple[str, str]:
    """(source, expected blanked output) from an annotated trap."""
    src: list[str] = []
    exp: list[str] = []
    inside = False
    for ch in trap:
        if ch == OPEN:
            inside = True
        elif ch == CLOSE:
            inside = False
        else:
            src.append(ch)
            exp.append(" " if inside and ch not in "\n\r" else ch)
    return "".join(src), "".join(exp)


# language -> {trap id: annotated snippet}. Every language carries: escapes and an escaped delimiter, a multi-line or heredoc form, a
# comment marker inside a string, a string marker inside a comment, the language's own ambiguity, interpolation holes kept as code
# (where the language has them), and an unterminated literal that must stay on its line.
TRAPS: dict[str, dict[str, str]] = {
    "ruby": {
        "escaped quote and comment marker in a string": 'x = ⟦"a \\" # b"⟧ + y ⟦# c "d"⟧',
        "single quote escapes": "x = ⟦'it\\'s # not'⟧ if z",
        "string marker in a comment": '⟦# don\'t "quote"⟧\ny = if_x',
        "hole kept as code": 'puts ⟦"v=⟧#{x.size if y}⟦ and ⟧#{h[⟦"k"⟧]}⟦"⟧',
        "squiggly heredoc, opener stays code": 'x = <<~EOS\n⟦  if a\n  "b" # c\nEOS⟧\ny = 1',
        "raw heredoc has no holes": "x = <<~'EOS'\n⟦  #{if a}\nEOS⟧\ny = 1",
        "two heredocs on one line": "f(<<~A, <<~B)\n⟦a if\nA⟧\n⟦b if\nB⟧\nz = 1",
        "percent literals vs modulo": "x = ⟦%w[if else]⟧; y = a % b if c; z = ⟦%q(a (b) c)⟧; w = ⟦%Q(a ⟧#{k}⟦)⟧",
        "regex vs division": "x = a / b / c; s =~ ⟦/if x # y/i⟧; puts ⟦/z/⟧; t = (a+b) / 2",
        "symbol with quotes": 'm(⟦:"a b"⟧, :c) if d',
        "=begin block": '⟦=begin\nif "x"\n=end⟧\ny = 1',
        "char literal and ternary": 'a = ⟦?"⟧; b = c ? ⟦"d"⟧ : e',
        "unterminated string stays on its line": 'x = ⟦"abc⟧\ny = if_z',
    },
    "crystal": {
        "a regex does not run into the next line": "a = /[!\nb = ⟦/(?:x)/⟧\nc = d / e / f",
        "escaped quote and comment marker": 'x = ⟦"a \\" # b"⟧ ⟦# c "d"⟧',
        "char literal": "c = ⟦'a'⟧; d = ⟦'\\''⟧; e = ⟦'\"'⟧; f = g if h",
        "hole kept": 'puts ⟦"v=⟧#{x.size}⟦"⟧',
        "percent literals": "x = ⟦%w(if a)⟧; y = ⟦%q(a (b) c)⟧; z = a % b",
        "macro tag is code": "{% if flag?(:a) %}x{% end %}",
        "regex vs division": "a / b / c; s =~ ⟦/if x/i⟧",
        "dash heredoc": 'x = <<-EOS\n⟦ a "b"\n EOS⟧\ny = 1',
        "symbol with quotes": 'm(⟦:"a b"⟧)',
        "unterminated string": 'x = ⟦"abc⟧\ny = if_z',
    },
    "shell": {
        "escaped quote, hole kept, comment marker in string": 'echo ⟦"a \\" # b ⟧$(date +%s)⟦"⟧ ⟦# c "d"⟧',
        "single quotes take no escape": "echo ⟦'a\\'⟧ b ⟦# c⟧",
        "string marker in a comment": '⟦# it\'s "x"⟧\necho ok',
        "hash is a comment only at a word start": "n=$# m=${#x} echo a#b ⟦'x'⟧",
        "heredoc body, terminator is code": "cat <<EOF\n⟦hello if⟧\nEOF",
        "unquoted heredoc keeps its holes": "cat <<EOF\n⟦v=⟧${x}⟦ if⟧\nEOF\nz=1",
        "quoted heredoc has no holes": "cat <<'EOF'\n⟦v=${x} if⟧\nEOF\nz=1",
        "indented heredoc": "cat <<-EOF\n⟦\tif a⟧\n\tEOF\nz=1",
        "ansi-c string and backslash outside": "echo ⟦$'a\\'b'⟧ it\\'s fine",
        "here-string is an ordinary string": 'cat <<<⟦"if x"⟧',
        "shift in arithmetic is not a heredoc": "x=$((1<<2)) ⟦'a'⟧",
        "nested quotes in a hole": 'echo ⟦"a ⟧$(f ⟦"b"⟧)⟦ c"⟧',
        "unterminated string": "echo ⟦'abc⟧\nfi",
    },
    "perl": {
        "escaped quote, comment marker in a string": 'my $x = ⟦"a \\" # b"⟧; ⟦# c "d"⟧',
        "single quote escapes": "my $x = ⟦'it\\'s'⟧;",
        "quote-like operators": "my @a = ⟦qw(if else)⟧; my $s = ⟦q{a {b} c}⟧; my $t = ⟦qq[v=⟧@{[$x->if]}⟦]⟧;",
        "substitution and transliteration": "$x =~ ⟦s/if/else/g⟧; $x =~ ⟦tr/a-z/A-Z/⟧; $x =~ ⟦y/a/b/⟧; $x =~ ⟦s{a}{b}e⟧;",
        "hole kept as code": 'print ⟦"a ⟧@{[$x->if]}⟦ b ⟧${\\ f()}⟦"⟧;',
        "plain ${name} is a variable": 'print ⟦"a ${name} b"⟧;',
        "heredoc": "print <<EOT;\n⟦if $x\nEOT⟧\nprint 1;",
        "quoted and tilde heredoc": "print <<'EOT';\n⟦a $b\nEOT⟧\nprint <<~EOT;\n⟦  a\n  EOT⟧\nprint 2;",
        "division, defined-or, regex": "my $r = $a / $b / 2; my $v = $a // ⟦'x'⟧; $x =~ ⟦/if x/i⟧; split ⟦/,/⟧, $s;",
        "hash keys and fat commas are not operators": "$h{s} = ⟦'y'⟧; my %o = (y => 1, q => 2, s => ⟦'z'⟧); $h{q}{y} = 1;",
        "special variables are not quotes": "my $n = $#a; my $c = $#{$r}; local $; = 1; ⟦'x'⟧",
        "pod": '⟦=pod\nit\'s "x"\n=cut⟧\nprint 1;',
        "unterminated string": 'my $x = ⟦"abc;⟧\nprint 1;',
    },
    "r": {
        "escaped quote, comment marker": 'x <- ⟦"a \\" # b"⟧ ⟦# c "d"⟧',
        "single quote escape and multi-line": "x <- ⟦'it\\'s'⟧; y <- ⟦\"a\nif b\"⟧",
        "raw strings": 'x <- ⟦r"(a "q" \\ if)"⟧; y <- ⟦R"---[a ]" b]---"⟧',
        "backtick name is not a string": '`a "b"` <- ⟦"c"⟧',
        "string marker in a comment": "⟦# don't⟧\nf(x)",
        "infix operator": "x %in% c(⟦\"a\"⟧, ⟦'b'⟧)",
        "unterminated string": 'x <- ⟦"abc⟧\nfoo(y)',
    },
    "julia": {
        "escaped quote, comment marker": 'x = ⟦"a \\" # b"⟧ ⟦# c "d"⟧',
        "hole kept": 'y = ⟦"v=⟧$(f(x) if z)⟦ and ⟧$name⟦!"⟧',
        "triple quoted": 'x = ⟦"""a "b"\nif c"""⟧',
        "char literal vs adjoint": "a = ⟦'x'⟧; b = A'; c = ⟦'\\n'⟧; d = x' * y'; e = ⟦')'⟧",
        "prefixed strings": 'r = ⟦r"a\\d+"⟧; b = ⟦b"if"⟧; m = ⟦md"""# t\nx"""⟧',
        "nested block comment": '⟦#= a "b" #= c =# d =#⟧ x = 1',
        "command literal": 'run(⟦`ls "x"`⟧)',
        "unterminated string": 'x = ⟦"abc⟧\ny = if_z',
    },
    "lua": {
        "escaped quote, comment marker": 'x = ⟦"a \\" -- b"⟧ ⟦-- c "d"⟧',
        "single quote and line continuation": "x = ⟦'it\\'s'⟧; y = ⟦\"abc\\z\n   def\"⟧",
        "long bracket string": 'x = ⟦[[a "b" -- c\nif]]⟧; y = ⟦[==[a ]] b]==]⟧',
        "long comment": '⟦--[[ x "y"\n z ]]⟧ y = 1; ⟦--[==[ a ]] b ]==]⟧',
        "a dash comment that is not long": '⟦--[ not long "x"⟧\nz = 1',
        "length operator is not a literal": "local n = #t ⟦-- len⟧",
        "unterminated string": 'x = ⟦"abc⟧\ny = 1',
        "unterminated long bracket": "x = ⟦[[abc⟧\ny = 1",
    },
    "powershell": {
        "backtick escape, comment marker": '$x = ⟦"a `" # b"⟧ ⟦# c "d"⟧',
        "doubled quotes": '$x = ⟦\'it\'\'s\'⟧; $y = ⟦"say ""hi"""⟧',
        "hole kept": '$x = ⟦"v=⟧$(Get-Item ⟦"p"⟧)⟦ and ⟧$(1+1)⟦"⟧',
        "single-quote here-string": "$x = ⟦@'\nif 'q' `\n'@⟧\n$y = 1",
        "expandable here-string keeps its hole": '$x = ⟦@"\na ⟧$(1+1)⟦\n"@⟧\n$y = 1',
        "block comment": '⟦<# x "y" #>⟧ $a = 1',
        "hash is a comment only at a token start": "echo a#b ⟦'x'⟧",
        "string marker in a comment": "⟦# it's⟧\nGet-X",
        "unterminated string": '$x = ⟦"abc⟧\n$y = 1',
    },
    "elixir": {
        "escaped quote, comment marker": 'x = ⟦"a \\" # b"⟧ ⟦# c "d"⟧',
        "hole kept": 'y = ⟦"v=⟧#{x}⟦ ⟧#{f(⟦"b"⟧)}⟦"⟧',
        "heredoc": '@doc ⟦"""\n  a "b" if\n  """⟧\ndef f, do: 1',
        "sigils": 'a = ⟦~r/if x/i⟧; b = ⟦~s(a "b" ⟧#{x}⟦)⟧; c = ⟦~S(a #{x})⟧; d = ⟦~w[a b]a⟧',
        "charlist and character literals": "a = ⟦'a'⟧; b = ⟦?\"⟧ + ⟦?a⟧; c = ⟦?\\n⟧; d = empty?(x)",
        "quoted atom and plain atom": 'm(⟦:"a b"⟧, :ok, ⟦"k"⟧: 1)',
        "string marker in a comment": '⟦# it\'s "x"⟧\nf(x)',
        "unterminated string": 'x = ⟦"abc⟧\ny = 1',
    },
    "erlang": {
        "escaped quote, comment marker": 'X = ⟦"a \\" % b"⟧. ⟦% c "d"⟧',
        "character literals": 'X = ⟦$"⟧, Y = ⟦$%⟧, Z = ⟦$\\n⟧, W = ⟦"s"⟧.',
        "quoted atom is not a string": "X = 'a%b', Y = ⟦\"s\"⟧, 'my atom'(1).",
        "string marker in a comment": '⟦% it\'s "x"⟧\nf().',
        "multi-line string": 'X = ⟦"a\nif b"⟧.',
        "unterminated string": 'X = ⟦"abc⟧\nf().',
    },
    "haskell": {
        "escaped quote, comment marker": 'x = ⟦"a \\" -- b"⟧ ⟦-- c⟧',
        "string gap": 'x = ⟦"abc\\\n   \\def"⟧\ny = 1',
        "character literals vs primes": "c = ⟦'a'⟧; d = ⟦'\\''⟧; e = ⟦'\"'⟧\nf' x = foldl' g x'",
        "promoted constructor is not a char": "type T = 'Just Int",
        "block comments nest": '⟦{- a "b" {- n -} c -}⟧ x = 1',
        "operators that start with dashes": "a --> b; c |-- d ⟦-- real comment⟧",
        "a pragma is code (the decorators rule reads it)": "{-# LANGUAGE X #-}\n⟦-- c⟧\nmodule M where",
        "a pragma with a string": '{-# DEPRECATED f ⟦"use g"⟧ #-}\nf = 1',
        "unterminated string": 'x = ⟦"abc⟧\ny = 1',
    },
    "ocaml": {
        "escaped quote, comment marker": 'let s = ⟦"a \\" (* b"⟧ in x',
        "a string inside a comment hides its closer": '⟦(* a "*)" b *)⟧ let x = 1',
        "nested comment": "⟦(* a (* b *) c *)⟧ let x = 1",
        "char literals vs type variables": "let c = ⟦'a'⟧ and d = ⟦'\\n'⟧ and e = ⟦'\"'⟧ in\ntype 'a t = 'a list\nlet f (x : 'a) = x",
        "quoted strings": 'let a = ⟦{|a "b" |}⟧ and b = ⟦{id|a |} b|id}⟧ in x',
        "multi-line string": 'let s = ⟦"a\\\n  b"⟧ in x',
        "unterminated string": 'let s = ⟦"abc⟧\nlet x = 1',
        "unterminated comment": "⟦(* abc⟧\nlet x = 1",
    },
    "fsharp": {
        "escaped quote, comment marker": 'let s = ⟦"a \\" // b"⟧ ⟦// c⟧',
        "verbatim and triple-quoted": 'let a = ⟦@"a\\ "" b"⟧ and b = ⟦"""a "b" """⟧',
        "interpolated string keeps its hole": 'let s = ⟦$"v=⟧{x}⟦ and {{lit}}"⟧ in y',
        "char literal vs type parameter": "let c = ⟦'a'⟧\nlet f (x: 'a) = x'",
        "block comment and the (*) operator": 'let m = (*)\n⟦(* a "b" *)⟧ let x = 1',
        "doc comment": "⟦/// it's⟧\nlet x = 1",
        "unterminated string": 'let s = ⟦"abc⟧\nlet x = 1',
    },
    "scheme": {
        "escaped quote, comment marker": '(define s ⟦"a \\" ; b"⟧) ⟦; c "d"⟧',
        "character literals": '(list ⟦#\\a⟧ ⟦#\\"⟧ ⟦#\\;⟧ ⟦#\\space⟧ ⟦"s"⟧)',
        "block comment": '⟦#| a "b" #| n |# |#⟧ (x)',
        "bar symbol is not a string": '(quote |a "b"|) ⟦"s"⟧',
        "parens in a bar symbol": "(define |odd ⟦(⟧name ⟦)⟧| 1)",
        "quote mark is not a delimiter": "(f 'x '(a) ⟦\"s\"⟧ `(b ,c))",
        "multi-line string": '(define s ⟦"a\nif b"⟧)',
        "booleans": '(if #t #f ⟦"s"⟧)',
        "unterminated string": '(define s ⟦"abc⟧\n(f)',
    },
    "matlab": {
        "doubled quote, comment marker": "x = ⟦'it''s % not'⟧; ⟦% c \"d\" 'e'⟧",
        "transpose vs string": "y = a'; z = a.' * b'; w = [a' ⟦'str'⟧]; v = (a + b)'; u = ⟦'q'⟧",
        "double-quoted string": 's = ⟦"a ""b"" %"⟧;',
        "block comment": "⟦%{\nif x 'y'\n%}⟧\nz = 1",
        "ellipsis continues a line as a comment": "x = [1 ⟦... it's⟧\n 2];",
        "format string": "fprintf(⟦'%d %s\\n'⟧, x)",
        "unterminated string": "x = ⟦'abc⟧\ny = 1",
    },
    "nim": {
        "escaped quote, comment marker": 'let s = ⟦"a \\" # b"⟧ ⟦# c "d"⟧',
        "raw and generalized raw": 'let a = ⟦r"a\\"⟧; let b = ⟦r"a ""b"""⟧; let c = ⟦re"a\\d"⟧',
        "triple quoted": 'let s = ⟦"""a "b"\nif c"""⟧',
        "character literal vs number suffix": "let c = ⟦'a'⟧; let d = ⟦'\\n'⟧; let n = 1'u8 + 0xFF'i64",
        "block and doc comments nest": '⟦#[ a "b" #[ n ]# ]#⟧ let x = 1\n⟦## it\'s⟧',
        "interpolated string keeps its hole": 'echo ⟦fmt"v=⟧{x if y}⟦"⟧',
        "unterminated string": 'let s = ⟦"abc⟧\nlet y = 1',
    },
    "tcl": {
        "escaped quote and hash in a string": 'puts ⟦"a \\" # b"⟧',
        "comment only at a command start": 'puts a # b\nset x 1; ⟦# c "d"⟧\n⟦# e⟧',
        "command substitution hole kept": 'puts ⟦"v=⟧[string length $x]⟦ if"⟧',
        "quote inside a word is a character": 'set x a"b c"d',
        "braces are code": 'if {$x} { puts ⟦"y"⟧ }',
        "multi-line quoted word": 'puts ⟦"a\nif b"⟧',
        "string marker in a comment": '⟦# it\'s "x"⟧\nputs 1',
        "unterminated quote is left as code": 'puts "abc\nputs 1',
        "a close not at a word boundary is not a close": 'puts "a"b\nputs ⟦"c"⟧',
        # batch 2: inside braces Tcl does no quote processing, so a quoted word there must close on its own line
        "a quote in braced data does not pair with a later line": "do_execsql_test 1 {\n  SELECT json_valid('\" \\( \"');\n} {0}\ndo_execsql_test 2 {\n  SELECT x;\n}",
        "a one-line quoted word inside a proc body": 'proc f {} {\n  puts ⟦"if x"⟧\n}',
        "a multi-line quoted word at the top level": 'set m ⟦"a\n  if b"⟧\nputs 1',
        "a continued quoted word inside braces may span lines": 'proc t {c} {\n  uplevel 1 ⟦"\\\n    if {$c} { \\n\\\n    }"⟧\n}\nputs 1',
        # #10754: a string inside a braced expression
        "a string closed before a paren in a braced expression": 'if {($x eq ⟦"yes"⟧) || $y} { puts ⟦"hi"⟧ }',
        "a quote right after == in a braced expression": 'if {[permutation]==⟦"inmemory_journal"⟧} { puts 1 }',
        "an operator after a string in a braced expression": 'if {$a eq ⟦"x"⟧&&$b ne ⟦"y"⟧} { puts 1 }',
        "a mid-word quote outside braces is still a character": 'puts a=="x"\nputs 1',
        "braced data: a quote after = still pairs only on its line": 't {\n  a="b\n  c=d"\n}',
        "an escaped brace does not change the depth": 'puts ⟦"\\{"⟧\nset s ⟦"a\nb"⟧',
    },
    "yacc": {
        "grammar char and string tokens, escaped quote": "%token A\n%%\nr: A ⟦'+'⟧ B ⟦'\\''⟧ ⟦\"if\"⟧ { s = ⟦\"a \\\" b\"⟧; } ;\n%%\n",
        "a char token that is a double quote": "%token A\n%%\nr: ⟦'\"'⟧ A { x = ⟦'\"'⟧; } ;\n",
        "comment marker in a string, string marker in a comment": '%token A\n%%\nr: A { s = ⟦"/* if */"⟧; ⟦/* don\'t "x" */⟧ } ;\n',
        "prologue and user code are C": '%{\n#include ⟦"x.h"⟧\n%}\n%token A\n%%\nr: A ;\n%%\nint main() { puts(⟦"if"⟧); ⟦// c "d"⟧\n}\n',
        "goyacc go action with a raw string": '%union { s string }\n%%\nr: A { $$ = ⟦`if "x"`⟧ } ;\n',
        "lex pattern: quotes in a class and escaped quotes are characters": '%%\n\\"[^"]+\\"\t{ return STR; }\n⟦"if"⟧\t{ return IF; }\n[\'"]\t{ c = ⟦\'"\'⟧; }\n',
        "lex definition pattern runs to the end of the line": 'q\t\\"[^"]*\\" ⟦"x y"⟧\nD [0-9]\n%%\n{D}+\t{ n = 1; }\n',
        "lex action lines and multi-line actions are C": '%%\n⟦"a"⟧\t{\nx = a[⟦"q"⟧];\n}\n    s = ⟦"c"⟧;\n',
        "unterminated string stays on its line": '%token A\n%%\nr: A { s = ⟦"abc⟧\nif (x) y(); } ;\n',
    },
    "zscript": {
        "escaped quote and comment marker in a string": 'String s = ⟦"a \\" // b"⟧; ⟦// c "d"⟧',
        "name literal": "if (item is ⟦'Powerup'⟧) return;",
        "string marker in a block comment": '⟦/* don\'t "x" */⟧ int y = 1;',
        "a state frame placeholder is code": '#### # 5 A_GenericFreezeDeath;\nTNT1 A 0 A_StartSound(⟦"x/y"⟧);',
        "directives are code": '#include ⟦"zscript/actor.zs"⟧\nversion ⟦"4.10"⟧',
        "unterminated string stays on its line": 'String s = ⟦"abc⟧\nif (x) y();',
    },
    "acs": {
        "escaped quote and comment marker in a string": 'print(s:⟦"a \\" // b"⟧); ⟦// c "d"⟧',
        "char literal": "int c = ⟦'a'⟧; int d = ⟦'\\''⟧;",
        "string marker in a block comment": '⟦/* don\'t "x" */⟧ int y = 1;',
        "directives are code, their strings are strings": '#library ⟦"strfhelp"⟧\n#include ⟦"zcommon.acs"⟧\nscript 1 (void) { if (x) y(); }',
        "a comment marker in a char is a char": "int c = ⟦'/'⟧; int d = 2 / 1;",
        "unterminated string stays on its line": 'str s = ⟦"abc⟧\nif (x) y();',
    },
    "cobol": {
        "doubled quotes and an inline comment marker in a literal": "       DISPLAY ⟦'IT''S *> NOT'⟧ ⟦\"A \"\"IF\"\" B\"⟧ X. ⟦*> c 'd'⟧",
        "other quote kind inside a literal": '       MOVE ⟦"DON\'T IF"⟧ TO A. MOVE ⟦\'SAY "IF"\'⟧ TO B.',
        "hex, national and null-terminated prefixes belong to the literal": "       MOVE ⟦X'FF'⟧ TO A. MOVE ⟦N'IF'⟧ TO B. MOVE ⟦NX'00'⟧ TO C. MOVE ⟦z'IF'⟧ TO D.",
        "a hyphenated name ending in X is not a prefix": "       MOVE WS-X ⟦'IF'⟧ TO B.",
        "string marker in a comment": '       ⟦*> DON\'T "QUOTE"⟧\n           IF A = B',
        "fixed-format comment line, column 7": "⟦000100* IT'S \"IF\" A COMMENT⟧\n000200     IF A = B\n⟦      / PAGE 'X'⟧",
        "continuation: each line ends the literal, the next re-opens it": '           VALUE ⟦"ABC        ⟧\n      -    ⟦"DEF IF"⟧.\n           IF X',
        "EXEC SQL quotes": "           EXEC SQL SELECT A FROM T WHERE B = ⟦'IF''X'⟧ END-EXEC.",
        "CALL target literal": "           CALL ⟦'PROG'⟧ USING A.",
        "pseudo-text is code": "       COPY X REPLACING ==IF== BY ==WHEN==.",
        "unterminated literal stays on its line": "           DISPLAY ⟦'ABC⟧\n           IF A = B",
    },
    "fortran": {
        "doubled quotes and a comment marker in a literal": "s = ⟦'it''s ! not'⟧ // ⟦\"a \"\"if\"\" b\"⟧ ⟦! c 'd'⟧",
        "no backslash escape": "s = ⟦'a\\'⟧ // x",
        "concatenation is not a comment": "s = a // ⟦'if'⟧ // b",
        "free-form continuation inside a literal": "s = ⟦'abc&⟧\n     ⟦&def if'⟧ // x\ny = 1",
        "kind prefix belongs to the literal": "s = ⟦ck_'if'⟧ // ⟦1_\"x\"⟧",
        "string marker in a comment": '⟦! don\'t "quote"⟧\nif (x) then',
        "line without a trailing & ends an unterminated literal": "s = ⟦'abc⟧\nif (x) then",
        "other quote kind inside a literal": 'print *, ⟦"don\'t if"⟧, ⟦\'say "if"\'⟧',
    },
    "ada": {
        "doubled quotes and a comment marker in a string": 'X := ⟦"a ""if"" -- b"⟧ & Y; ⟦-- c "d"⟧',
        "char literals, including the quote character": "C := ⟦'x'⟧; Q := ⟦'''⟧; D := ⟦'\"'⟧; E := ⟦'-'⟧;",
        "attribute ticks are code": "N := X'Length + A(I)'First + Y.all'Access;",
        "qualified expression: tick then a char literal": "C := Character'(⟦'x'⟧); S := String'(⟦\"if\"⟧);",
        "char after a reserved word": "when ⟦'a'⟧ => null; if C in ⟦'0'⟧ .. ⟦'9'⟧ then",
        "string marker in a comment": '⟦-- don\'t "quote"⟧\nif X then',
        "unterminated string stays on its line": 'X := ⟦"abc⟧\nif Y then',
    },
    "sqlite": {
        "doubled quote and comment marker in a string": "SELECT ⟦'it''s -- not /* a comment'⟧ FROM t WHERE c ⟦-- c 'x'⟧",
        "backslash is not an escape": "SELECT ⟦'a\\'⟧, b FROM t ⟦/* 'q' */⟧ WHERE d",
        "string marker in a comment": "⟦-- don't 'quote'⟧\nCASE WHEN a THEN b END",
        "quoted identifiers are names, not strings": 'SELECT "it\'s", `case`, [when] FROM "t""" WHERE ⟦\'x\'⟧',
        "blob literal": "INSERT INTO t VALUES (⟦X'0A1B'⟧, ⟦'case'⟧, x2)",
        "multi-line string": "INSERT INTO t VALUES (⟦'a\nCASE WHEN'⟧);\nSELECT 1",
        "block comments do not nest in sqlite": "⟦/* a /* b */⟧ CASE ⟦/* c */⟧",
        "unterminated string stays on its line": "SELECT ⟦'abc⟧\nCASE WHEN x THEN y END",
    },
    "postgresql": {
        "doubled quote and comment marker in a string": "SELECT ⟦'it''s -- x'⟧ ⟦-- c 'd'⟧",
        "E string: a backslash escapes": "SELECT ⟦E'it\\'s -- x'⟧, ⟦e'\\\\'⟧, y",
        "standard string: a backslash is a character": "SELECT ⟦'a\\'⟧, ⟦'b'⟧",
        "prefixed constants": "SELECT ⟦B'0101'⟧, ⟦X'1F'⟧, ⟦U&'d\\0061t'⟧, ⟦N'x'⟧, name",
        "nested block comment": "⟦/* a /* 'b' */ CASE */⟧ CASE WHEN x THEN y END",
        "string marker in a comment": "⟦-- don't⟧\nIF x THEN y; END IF;",
        "dollar-quoted body is code, its strings are shielded": "CREATE FUNCTION f() RETURNS text AS $$\nBEGIN\n  IF x THEN RETURN ⟦'a'⟧; END IF;\nEND $$ LANGUAGE plpgsql;",
        "positional parameter and quoted identifier": "SELECT $1, \"case\" FROM t WHERE c = ⟦'x'⟧",
        "unterminated string stays on its line": "SELECT ⟦'abc⟧\nIF x THEN y; END IF;",
    },
    "db2_sql": {
        "doubled quote and comment marker in a string": "SET M = ⟦'it''s -- x'⟧; ⟦-- c 'd'⟧",
        "graphic and hex constants": "VALUES (⟦G'ab'⟧, ⟦GX'0041'⟧, ⟦UX'0041'⟧, ⟦X'C1'⟧, ⟦N'n'⟧, GX)",
        "double quote inside a string is a character": "SET M = ⟦'Value \"NULL\"'⟧; IF X THEN",
        "quoted identifier": "SELECT \"IF\" FROM T WHERE C = ⟦'case'⟧",
        "string marker in a comment": "⟦/* don't */⟧ IF X THEN\n⟦-- it's⟧\nEND IF;",
        "doubled quotes only": "SET S = ⟦''''⟧ || ⟦''' '⟧;",
        "unterminated string stays on its line": "SET S = ⟦'abc⟧\nIF X THEN Y; END IF;",
    },
    "livecode": {
        "comment markers in a string": 'put ⟦"a -- b # c // d /* e"⟧ into x ⟦-- f "g"⟧',
        "no escape character": 'put ⟦"cmd.exe /k \\"⟧ & x into y',
        "string marker in a comment": '⟦# don\'t "quote"⟧\nif x then y',
        "block comment": '⟦/* if "a"\nthen */⟧ if b then c',
        "slash and hash comments": "put 1 into x ⟦// if⟧\nput 2 into y ⟦#if⟧",
        "the server's $# is not a comment": "repeat with x = 1 to $# - 1\nif x <= $# then y",
        "unterminated string stays on its line": 'put ⟦"abc⟧\nif x then y',
    },
    # ---- batch 2: configuration and build languages ----
    "hcl": {
        "escaped quote and comment markers in a string": 'x = ⟦"a \\" # b // c"⟧ ⟦# d "e"⟧',
        "block labels are names, values are strings": (
            'resource "aws_sns_topic" "alerts" {\n  name = ⟦"if aws_sns_topic"⟧\n}\nmodule "vpc" {\nx = ⟦"aws_sns_topic"⟧ {'
        ),
        "template holes stay code, strings inside them are literals": (
            'x = ⟦"a ⟧${var.b ? ⟦"c"⟧ : ⟦"d"⟧}⟦ e ⟧%{ if f }⟦g⟧%{ endif }⟦"⟧'
        ),
        "escaped template openers are literal text": 'x = ⟦"$${a} %%{b}"⟧',
        "heredoc: opener and terminator are delimiters, holes code": "x = ⟦<<-EOT⟧\n⟦  if ⟧${a}\n⟦  EOT⟧\ny = 1",
        "a backslash in a heredoc is not an escape": "x = ⟦<<EOT⟧\n⟦a \\⟧${b}\n⟦EOT⟧\nz = 2",
        "string marker in a comment": '⟦// it\'s "x"⟧\n⟦/* "y" */⟧ z = 1',
        "unterminated string stays on its line": 'x = ⟦"abc⟧\ny = if_z',
    },
    "css": {
        "escaped quote and comment marker in a string": 'a { content: ⟦"a \\" /* b"⟧; } ⟦/* c "d" */⟧',
        "single quote with an escape": "a::after { content: ⟦'it\\'s'⟧ }",
        "an unquoted url is code": 'a { background: url(x.png); b: url(⟦"y.png"⟧) }',
        "string marker in a comment": '⟦/* don\'t "x" */⟧ a { }',
        "an escaped newline continues the string": 'a { content: ⟦"a\\\nb"⟧ }',
        "unterminated string stays on its line": 'a { content: ⟦"abc⟧\n  color: red; }',
    },
    "yaml": {
        "escapes, doubled quotes and a comment marker in a scalar": 'a: ⟦"q\\" # x"⟧ ⟦# real "y"⟧\nb: ⟦\'it\'\'s # z\'⟧',
        "an apostrophe in a plain scalar is text": "msg: don't do it\nb: ⟦'x'⟧",
        "quotes inside a plain scalar expression are text": "if: ${{ github.event_name != 'push' && contains(a, 'b') }}",
        "flow collection entries": 'on: [⟦"push"⟧, ⟦\'pr\'⟧, plain]\nm: {⟦"a"⟧: ⟦"b"⟧, c: d}',
        "a block scalar is an embedded program, left as code": 'run: |\n  echo "if x" # y\n  z \'w\'\nnext: ⟦"v"⟧',
        "a quoted run value is an embedded program, left as code": "- run: 'chmod 777 x'\n  with: ⟦'v'⟧\nrun: \"rm -rf y\"",
        "quoted script entries are code, a sibling key is a literal": 'script:\n  - \'make all\'\n  - "echo hi"\nenv:\n  NOTE: ⟦"eval"⟧',
        "a flow list under script is code": "script: ['a', \"b\"]\nother: [⟦'c'⟧]",
        "a comment needs whitespace before it": "url: http://x/#frag ⟦# c⟧",
        "quoted key, tag and anchor": '⟦"key"⟧: !!str ⟦"v"⟧\n- &a ⟦\'w\'⟧',
        "string marker in a comment": '⟦# it\'s "x"⟧\na: 1',
        "unterminated quote stays on its line": 'a: ⟦"abc⟧\nb: if_x',
    },
    "nix": {
        "escaped quote and comment marker in a string": 'x = ⟦"a \\" # b"⟧; ⟦# c "d"⟧',
        "holes stay code, strings inside them are literals": 'x = ⟦"a ⟧${f ⟦"b"⟧}⟦ c"⟧;',
        "indented string escapes and hole": "x = ⟦''\n  if ''${a} '''q''' ⟧${b}⟦\n''⟧;",
        "an identifier may end in primes": "x'' = 1; y = ⟦''a''⟧;",
        "an escaped hole opener is literal text": 'x = ⟦"$${a}"⟧;',
        "string marker in a comment": '⟦/* "x" */⟧ y = 1; ⟦# it\'s⟧',
        "unterminated string stays on its line": 'x = ⟦"abc⟧\ny = if_z;',
    },
    "dockerfile": {
        "escapes and a comment marker in a string": 'RUN echo ⟦"a \\" # b"⟧ && ⟦\'c # d\'⟧',
        "a comment is a whole line": '⟦# it\'s "x"⟧\nRUN echo a#b ⟦"c"⟧',
        "shell holes stay code": 'RUN echo ⟦"a ⟧$(date) ${X}⟦ b"⟧',
        "a RUN heredoc is the program, a COPY heredoc is data": (
            'RUN <<EOT\n  echo ⟦"if"⟧\nEOT\nCOPY <<EOF /f\n⟦if x⟧\nEOF\n'
        ),
        "a RUN heredoc after flags on a continuation line": "RUN --mount=type=cache \\\n  <<EOT\n  echo ⟦'x'⟧\nEOT\n",
        "after SHELL powershell a RUN step is PowerShell": (
            'SHELL [⟦"powershell"⟧, ⟦"-Command"⟧]\nRUN $x = ⟦"a `"q`" ""b"" "⟧; $y = ⟦\'it\'\'s\'⟧'
        ),
        "JSON form": 'CMD [⟦"sh"⟧, ⟦"-c"⟧, ⟦"if x; then y; fi"⟧]',
        "unterminated string stays on its line": 'RUN echo ⟦"abc⟧\nRUN if_x',
    },
    "makefile": {
        "recipe quotes with an escape and a comment marker": 'all:\n\techo ⟦"a \\" # b"⟧ ⟦\'c\'⟧',
        "make references are code, in single quotes too": "all:\n\techo ⟦\"a ⟧$(CC)⟦ b ⟧${X}⟦\"⟧ ⟦'⟧$(Y)⟦'⟧",
        "outside a recipe make's comment still ends a quote": "X = ⟦\"a # b\"⟧\nY := ⟦'if'⟧ ⟦# c⟧",
        "an apostrophe after a word and an escaped quote are text": '$(error don\'t do if)\nCFLAGS += -DV=\\"1\\" -DW=⟦"if"⟧',
        "a conditional's quoted operands": 'ifeq ⟦"⟧$(X)⟦"⟧ ⟦"if"⟧\nendif',
        "an escaped hash is not a comment": "X = a\\#b ⟦# c⟧",
        "a shell comment in a recipe starts at a word": 'all:\n\techo a#b ⟦# c "d"⟧',
        "a doubled dollar passes a command substitution to the shell": 'all:\n\techo ⟦"$⟧$(date)⟦"⟧',
        "a continued recipe line is still a recipe": 'all:\n\techo ⟦"a"⟧ \\\n  ⟦"b"⟧',
        "string marker in a comment": '⟦# it\'s "x"⟧\nall:',
        "unterminated string stays on its line": 'all:\n\techo ⟦"abc⟧\n\tif_x',
    },
    "assembly": {
        "escape and a comment marker in a string": 'msg: .ascii ⟦"a \\" ; b"⟧ ⟦; c "d"⟧',
        "char and string literals, doubled quote": "mov al, ⟦'A'⟧\n cmp al, ⟦'it''s'⟧",
        "a gas char constant with no close stays code, a mid-line # is an immediate": "movb $'A, %al\n mov r0, #1",
        "string marker in a comment": 'nop ⟦// it\'s "x"⟧\n⟦/* "y" */⟧ nop',
        "a # at a line start is a comment": '⟦#include "x.h"⟧\n mov r0, #1',
        "an apostrophe in a word does not open a literal": "! don't touch\n mov eax, 1",
        "unterminated string stays on its line": '.ascii ⟦"abc⟧\n mov eax, 1',
    },
    # batch 2, no tree-sitter oracle (owner 2026-11-30, policy (a)): traps from the IBM / SAP language references
    "pli": {
        "doubled quote and comment marker in a string": "X = ⟦'IT''S /* NOT */ IF'⟧; Y = 1;",
        "double-quoted string": 'Z = ⟦"Q""X \'IF\'"⟧;',
        "bit, hex and bit-hex suffixes are part of the literal": "F = ⟦'1'B⟧; H = ⟦'C1'X⟧; G = ⟦'0F'BX⟧; IF F THEN Y = 1;",
        "a word after a string is not a suffix": "IF A = ⟦'X'⟧ THEN B = 1;",
        "string marker in a comment": '⟦/* IT\'S "X" */⟧ IF A THEN B;',
        "block comment over lines": "⟦/* A\n IF 'B' */⟧ X = 1;",
        "picture and empty strings": "DCL N PIC ⟦'ZZ9'⟧; S = ⟦''⟧; IF S = ⟦''⟧ THEN T = 1;",
        "unterminated string stays on its line": "S = ⟦'ABC⟧\nIF X THEN Y;",
    },
    "rexx": {
        "doubled quotes in both quote kinds": "say ⟦'it''s'⟧ ⟦\"a\"\"b\"⟧ if",
        "a clause that begins with a string is a host command (code)": (
            '"EXECIO * DISKW F (STEM L. FINIS"\nIf RC = 0 Then "FREE DD(X)"\nAddress ISPEXEC \'CONTROL ERRORS RETURN\'\n'
            "say ⟦'free if'⟧; 'ALLOC F(X)'\nif a = ⟦'b'⟧ then 'TBEND T'\nsay ⟦'x then'⟧ ⟦'y'⟧"
        ),
        "hex and binary strings": "x = ⟦'41'x⟧ ⟦'0101'B⟧ y",
        "abuttal is not a suffix": "say ⟦'abc'⟧xyz ⟦'d'⟧x1",
        "nested block comment": "⟦/* a /* b */ if */⟧ x = 1",
        "comment marker in a string": "say ⟦'/* not a comment */'⟧ if",
        "string marker in a comment": '⟦/* it\'s "x" */⟧ if a then b',
        "one quote kind inside the other": "c = ⟦\"Isredit Change '<X>' '\"⟧CSDNAME⟦\"' All\"⟧",
        "TSO/E string continued by a trailing comma": "c = ⟦'TBCREATE T KEYS(K),\n   NAMES(A,B) NOWRITE'⟧\nx = 1",
        "a comma after the string continues the clause, not the string": "x = ⟦'a'⟧ ||,\n  ⟦'b'⟧",
        "unterminated string stays on its line": "say ⟦'abc⟧\nif a then b",
    },
    "abap": {
        "doubled quote in a text field": "lv = ⟦'it''s'⟧.",
        "a double quote is a comment, never a string": "lv = 1. ⟦\" it's 'x'⟧",
        "star comment only in column 1": "⟦* IF 'x'⟧\nlv = a * b.",
        "string with a doubled backtick": "lv = ⟦`a``b IF`⟧.",
        "string template keeps its holes": "lv = ⟦|a ⟧{ lv_x }⟦ b \\| c \\{ d|⟧.",
        "comment marker inside a literal": "lv = ⟦'a \" b'⟧. ⟦\" c⟧",
        "template hole over lines": "lv = ⟦|a ⟧{ lv_x\n }⟦ b|⟧.",
        "unterminated literal stays on its line": "lv = ⟦'abc⟧\nIF a = b.",
    },
    "easytrieve": {
        "doubled quote": "WS-S = ⟦'IT''S IF'⟧",
        "comment is a star as the first non-blank": "⟦* IF 'X'⟧\n  ⟦* ELSE⟧\nA = B * C",
        "hex literal, the prefix is code": "WS-H = X⟦'C1'⟧",
        "comment marker in a string": "WS-S = ⟦'* NOT A COMMENT'⟧",
        "string marker in a comment": "⟦* IT'S⟧\nIF A = B",
        "unterminated string stays on its line": "WS-S = ⟦'ABC⟧\nIF A = B",
    },
    "jcl": {
        "doubled quote and comment marker in a value": "//S1 EXEC PGM=X,PARM=⟦'IT''S //* X'⟧",
        "a comment statement is a whole line": "⟦//* IT'S TODO 'X'⟧\n//S1 EXEC PGM=X",
        "a delimiter statement is not a comment": "//S1 EXEC PGM=X\n/*\n//S2 EXEC PGM=Y ⟦'Z'⟧",
        "//* after column 1 is not a comment": "//S1 EXEC PGM=X,PARM=A //* NOT B",
        "continued value, each piece quoted on its own line": "//S1 EXEC PGM=X,PARM=⟦'AB,⟧\n//  ⟦'CD'⟧",
        "an SQL string in the instream data": "//SYSIN DD *\nSET X = ⟦'A,B'⟧;\n/*",
        "unterminated string stays on its line": "//S1 EXEC PGM=X,PARM=⟦'ABC⟧\n//S2 EXEC PGM=Y",
    },
    "bms": {
        "doubled quote and a star inside a value": "  DFHMDF POS=(1,1),INITIAL=⟦'IT''S * X'⟧",
        "a comment line is a whole line": "⟦* IT'S TODO 'X'⟧\n  DFHMDF POS=(1,1)",
        "a macro comment line": "⟦.* IT'S⟧\n  DFHMDF POS=(1,1)",
        "a star after column 1 is not a comment": "  DFHMDF POS=(1,1),LENGTH=1 * NOT A COMMENT",
        "a continued value: the first piece is a literal, the continuation text stays code (stated limit)": "  DFHMDF INITIAL=⟦'AB *⟧\nCD⟦'⟧",
        "unterminated string stays on its line": "  DFHMDF INITIAL=⟦'ABC⟧\n  DFHMDF POS=(2,1)",
    },
    "csd": {
        "a marker inside a quoted value": " DEFINE FILE(A) GROUP(G)\n DESCRIPTION(⟦'TODO fix'⟧)",
        "a star comment line is a whole line": "⟦* IT'S TODO 'X'⟧\n DEFINE FILE(A) GROUP(G)",
        "a star after column 1 is not a comment": " DEFINE FILE(A) GROUP(G) * NOT A COMMENT",
        "doubled quote inside a value": " DESCRIPTION(⟦'IT''S * X'⟧)",
        "unterminated string stays on its line": " DESCRIPTION(⟦'ABC⟧\n DEFINE FILE(B) GROUP(G)",
        "an unquoted description with an apostrophe leaves the next line code": " DESCRIPTION(Bob⟦'s file)⟧\n DEFINE FILE(B) GROUP(G)",
    },
    "m4": {
        "a marker inside a double-quoted value": 'echo ⟦"TODO fix"⟧\nAC_OUTPUT',
        "a hash comment holds quotes": 'AC_INIT ⟦# IT\'S "TODO"⟧\nAC_OUTPUT',
        "dnl comment after a close paren or bracket": 'AC_X([a])⟦dnl "TODO"⟧\n[b]⟦dnl it\'s⟧\n⟦dnl⟧\nAC_OUTPUT',
        "dnl inside a longer word is no comment": "xdnl dnl_x m4_dnl dnls AC_OUTPUT",
        "a dollar-hash argument count is no comment": "define([n], [$#]) AC_OUTPUT",
        "a shell length expansion is no comment": "n=${#var}; echo ${#}; AC_OUTPUT",
        "a quote left open on its line is code": 'DISPLAY ⟦"1"⟧ *> " a hack\nx=⟦"b"⟧ AC_OUTPUT',
        "a hash or dnl inside a string is not a comment": 'x=⟦"#define A dnl"⟧ AC_OUTPUT',
        "a command substitution in a string is code": 'x=⟦"a ⟧$(echo ⟦"b"⟧)⟦ c"⟧',
        "an escaped quote in code opens nothing": 'echo \\"TODO\\" AC_OUTPUT',
        "bracket and backquote bodies are code": "AC_DEFUN([A], [ifelse([$1], [TODO])]) define(`b', `TODO')",
        "an apostrophe and a single-quoted shell word stay code": "AC_MSG_ERROR([can't]) echo 'TODO'",
        "a hash inside brackets reads as a comment (stated limit)": "AC_X([[⟦#include <a.h>]])⟧\nAC_OUTPUT",
        "unterminated string is code": 'x="abc\nAC_OUTPUT',
    },
    "agc_assembly": {
        "a remark holds quotes and a marker": '\t\tTCF\tP63SPOT3\t⟦# PROCEED\tSEE IF HE\'S LYING "TODO"⟧\n\t\tTC\tQ',
        "a full-line remark": "⟦# IT'S TODO 'X'⟧\n\t\tCA\tBANKSET",
        "an apostrophe in a label is no string": "COUNT'EM\tCAF\tBIT13\t⟦# ARE WE IN ATTITUDE-HOLD?⟧",
        "an interpretive operand line with a remark": "\t\tDLOAD\tDSU\t⟦# 'X' - \"Y\"⟧\n\t\tTC\tQ",
        "a remark after a tab-only field": "\t\t\t\t\t⟦#   OUT OF LM'S ORBITAL PLANE⟧",
        "an unterminated quote in a remark is still a comment": "\t\tTS\tL\t⟦# SET'S \"OPEN⟧\n\t\tTC\tQ",
        "a remark with no text ends at its line": "\t\tTS\tL\t⟦#⟧\n\t\tTC\tQ",
    },
    "html": {
        "a marker and a `>` inside a double-quoted value": '<p title=⟦"a > TODO"⟧>it\'s TODO</p>',
        "a single-quoted value holding a double quote": "<a href = ⟦'x\"y'⟧>z</a>",
        "a value continued over lines": '<div class=⟦"a\nb"⟧>q</div>',
        "a comment holds markup and quotes": '⟦<!-- <b title="x"> it\'s TODO -->⟧\n<p>ok</p>',
        "text content apostrophe is no string": "<p>don't TODO 'x'</p>\n<i title=⟦\"y\"⟧>",
        "a quote with no `=` before it is no value": '<p "x">TODO</p>',
        "unterminated string stays code": '<a b="unterminated>\n<p>hi</p>',
        "unterminated comment runs to the end": "⟦<!-- TODO never closed\n<p>x</p>⟧",
    },
    "clist": {
        "doubled quote and comment marker in a quoted string": "SET &S = ⟦'IT''S /* X */'⟧",
        "&STR is data, its variables stay code": "SET &A = ⟦&STR(IF (B) ⟧&VAR⟦ END)⟧",
        "&NRSTR is data": "SET &A = ⟦&NRSTR(IF X)⟧ + 1",
        "a comment with no close ends at its line": "⟦/* IF 'X'⟧\nIF &A = 1 THEN DO",
        "string marker in a comment": "⟦/* IT'S */⟧ IF &A = 1",
        "unterminated string stays on its line": "WRITE ⟦'ABC⟧\nIF &A = 1",
    },
    "hlasm": {
        "constant, and a remark with a quote": "         DC    CL08⟦'IF  '⟧⟦                REMARK 'X'⟧",
        "attribute references are code": "LABEL    MVC   A(L'B),=C⟦'00'⟧⟦           skip past ':'⟧",
        "conditional assembly: blanks inside parentheses": "         AIF   (⟦'&X'⟧ EQ ⟦'Y'⟧).SKIP⟦      remark⟧",
        "EXEC CICS operands hold blanks, no remark": "         EXEC CICS ABEND ABCODE(⟦'X'⟧) NOHANDLE",
        "comment lines": "⟦* comment 'x⟧\n⟦.* macro comment⟧\n         MNOTE 8,⟦'IT''S'⟧",
        "doubled quote and ampersand": "         MNOTE ⟦'A''B && C'⟧",
        "a D-type float constant vs the D' attribute": "         LA    R1,D'X\n         DC    D⟦'1.5'⟧",
        "string continued at column 72": None,  # built below: the columns must be exact
        "operands continued after a comma": None,
        "continued remark": None,
        "unterminated string stays on its line": "         MNOTE ⟦'ABC⟧\n         BR    14",
    },
}


def _col72(head: str) -> str:
    """`head` (annotated) padded so the continuation indicator `X` lands in column 72; the indicator is blanked."""
    visible = len(head.replace(OPEN, "").replace(CLOSE, ""))
    return head + OPEN + " " * (71 - visible) + "X" + CLOSE


TRAPS["hlasm"]["string continued at column 72"] = (
    _col72("         MNOTE ⟦'" + "A" * 55 + "⟧").replace(CLOSE + OPEN, "")
    + "\n⟦               BBB'⟧⟦ REM⟧\n         BR    14"
)
TRAPS["hlasm"]["operands continued after a comma"] = (
    _col72("         MACRO A=⟦'1'⟧,⟦  remark⟧") + "\n               B=⟦'Q'⟧⟦ remark b⟧\n         BR    14"
)
TRAPS["hlasm"]["continued remark"] = (
    _col72("         LA    R1,X⟦   first part of a remark⟧")
    + "\n⟦                  and its second line⟧\n         BR    14"
)


def _cases() -> list[tuple[str, str, str]]:
    return [(lang, name, trap) for lang, traps in TRAPS.items() for name, trap in traps.items()]


@pytest.mark.parametrize(("lang", "name", "trap"), _cases(), ids=[f"{lang}-{name}" for lang, name, _ in _cases()])
def test_shield_trap(lang: str, name: str, trap: str) -> None:  # noqa: ARG001
    src, expected = _split(trap)
    assert ls.shield_literals(src, lang) == expected


def test_every_spec_has_traps_for_the_required_cases() -> None:
    assert set(TRAPS) == set(ls.SPECS)
    for lang, traps in TRAPS.items():
        assert len(traps) >= 6, lang
        joined = " ".join(traps)
        assert "unterminated" in joined, lang
        assert re.search(r"comment", joined), lang


def test_shield_keeps_length_and_newlines() -> None:
    for lang, name, trap in _cases():
        src, _ = _split(trap)
        out = ls.shield_literals(src, lang)
        assert len(out) == len(src), (lang, name)
        assert [i for i, c in enumerate(src) if c == "\n"] == [i for i, c in enumerate(out) if c == "\n"], (lang, name)


def test_a_language_with_no_spec_is_returned_unchanged() -> None:
    assert ls.shield_literals('x = "a"', "plaintext") == 'x = "a"'
    assert ls.literal_mask('x = "a"', "plaintext") is None


def test_unterminated_literals_never_cascade() -> None:
    """A stray opener ends at its own line: the lines after it come back untouched, whatever the language."""
    tails = {
        "ruby": 'x = "abc',
        "shell": "echo 'abc",
        "perl": 'my $x = "abc',
        "julia": 'x = "abc',
        "lua": "x = [[abc",
        "elixir": 'x = "abc',
        "haskell": 'x = "abc',
        "cobol": "           DISPLAY 'ABC",
        "fortran": "s = 'abc",
        "ada": 'X := "abc',
        "sqlite": "SELECT 'abc",
        "postgresql": "SELECT E'abc\\'",
        "db2_sql": "SET S = 'abc''",
        "livecode": 'put "abc',
        "hcl": 'x = "abc',
        "css": 'a { content: "abc',
        "yaml": "a: 'abc",
        "nix": "x = ''abc",
        "dockerfile": "RUN echo 'abc",
        "makefile": '\techo "abc',
        "assembly": ".ascii 'abc",
        "m4": 'echo "abc',
    }
    for lang, head in tails.items():
        src = head + "\nif x then y end\nwhile z do w end\n"
        out = ls.shield_literals(src, lang)
        assert out.split("\n", 1)[1] == src.split("\n", 1)[1], lang


# --- the shield inside the engine: the `outside_literals` default for the batch-1 languages ---------------------------------

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.standards import string_evidence as se  # noqa: E402
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

# lang -> (a `branch` keyword inside a string, the same keyword as code)
_BRANCH: dict[str, tuple[str, str]] = {
    "ruby": ('s = "if x then y end"\n', "if x\n  y\nend\n"),
    "shell": ('echo "if x; then y; fi"\n', 'if [ -n "$x" ]; then\n  y\nfi\n'),
    "perl": ('my $s = "if (x) { y }";\n', "if ($x) {\n  y();\n}\n"),
    "r": ('s <- "if (x) y"\n', "if (x) {\n  y()\n}\n"),
    "julia": ('s = "if x y end"\n', "if x\n  y\nend\n"),
    "lua": ('local s = "if x then y end"\n', "if x then\n  y()\nend\n"),
    "powershell": ('$s = "if (x) { y }"\n', "if ($x) {\n  y\n}\n"),
    "elixir": ('s = "if x do y end"\n', "if x do\n  y\nend\n"),
    "erlang": ('S = "case X of a -> b end".\n', "f(X) ->\n  case X of\n    a -> b\n  end.\n"),
    "haskell": ('s = "if x then y else z"\n', "f x = if x then y else z\n"),
    "ocaml": ('let s = "if x then y else z"\n', "let f x = if x then y else z\n"),
    "fsharp": ('let s = "if x then y else z"\n', "let f x = if x then y else z\n"),
    "scheme": ('(define s "(if x y z)")\n', "(define (f x) (if x y z))\n"),
    "matlab": ("s = 'if x, y, end';\n", "if x\n  y\nend\n"),
}


def _branch_hits(lang: str, src: str) -> int:
    ref = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    return int((res.get("equations") or {}).get("branch", 0))


def test_the_batch_one_languages_are_the_ones_with_a_verified_shield() -> None:
    assert set(_BRANCH) <= set(se.LITERAL_SHIELD_LANGS)
    assert se.LITERAL_SHIELD_LANGS <= se.STRING_MASKED_LANGS
    assert se.LITERAL_SHIELD_LANGS <= set(ls.SPECS)


# batch 2 (owner 2026-11-30: traps + 30 hand-read literals for languages without a usable tree-sitter oracle; nim, crystal
# and tcl move forward once they pass). Registered by monkeypatch here so the tests hold before and after membership lands;
# fold into `_BRANCH` when they join `LITERAL_SHIELD_LANGS`.
_BRANCH_HELDBACK: dict[str, tuple[str, str]] = {
    "nim": ('let s = "if x: y"\n', "if x:\n  y()\n"),
    "crystal": ('s = "if x then y end"\n', "if x\n  y\nend\n"),
    "tcl": ('set s "if {$x} {y}"\n', "if {$x} {\n  y\n}\n"),
    "yacc": ('%token A\n%%\nr: A { s = "if (a) b();"; } ;\n', "%token A\n%%\nr: A { if (a) b(); } ;\n"),
    "zscript": ('class C { void f() { String s = "if (x) y"; } }\n', "class C { void f() { if (x) y(); } }\n"),
    "acs": ('script 1 (void) { print(s:"if (x) y"); }\n', "script 1 (void) { if (x) y(); }\n"),
}


def _register_heldback(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from gitgalaxy.core import detector

    monkeypatch.setattr(se, "STRING_MASKED_LANGS", se.STRING_MASKED_LANGS | {lang})
    monkeypatch.setattr(detector, "LITERAL_SHIELD_LANGS", detector.LITERAL_SHIELD_LANGS | {lang})


@pytest.mark.parametrize("lang", sorted(_BRANCH_HELDBACK))
def test_batch_two_shield_in_the_engine(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    in_string, in_code = _BRANCH_HELDBACK[lang]
    _register_heldback(lang, monkeypatch)
    assert _branch_hits(lang, in_string) == 0
    assert _branch_hits(lang, in_code) >= 1
    monkeypatch.setattr(ls, "shield_literals", lambda code, _lang: code)  # the blank-nothing mutant
    assert _branch_hits(lang, in_string) >= 1


@pytest.mark.parametrize("lang", ["crystal", "elixir"])
def test_prism_keeps_a_nested_interpolation_and_a_regex_hole_as_code(lang: str) -> None:
    """`#{` is never a comment in crystal / elixir (ruby's #3646 rule): a nested `"#{u}"` inside a hole, or a `#{}` inside a
    regex, used to cut the line there and leave an open string the shield then ran on (crystal http/client.cr: 51 lines)."""
    src = 'x = "Basic #{enc("#{u}:#{p}")}"\nre = /a(?<n>#{V})/i\ny = 1 # real comment\n'
    ref = _PRISM.split_streams(src, lang)
    assert 'x = "Basic #{enc("#{u}:#{p}")}"' in ref["code_stream"]
    assert "re = /a(?<n>#{V})/i" in ref["code_stream"]
    assert "# real comment" not in ref["code_stream"]
    assert "# real comment" in ref["comment_stream"]


def test_bms_is_specced_trapped_and_shipped() -> None:
    """The bms spec (operand values `'...'`, `*` / `.*` comment lines) is shipped: registered and in `LITERAL_SHIELD_LANGS`,
    with the bms probe in the `tests/test_string_mask_*_9640.py` pins (#9640)."""
    assert "bms" in ls.SPECS
    assert "bms" in se.LITERAL_SHIELD_LANGS
    in_string, in_comment = "  DFHMDF POS=(1,1),INITIAL='TODO'\n", "* TODO\n"
    assert _family_hits("bms", "planned_debt", in_string) == 0
    assert _family_hits("bms", "planned_debt", in_comment) >= 1


def test_csd_is_specced_trapped_and_shipped() -> None:
    """The csd spec (quoted command values, `*` in column 1 comments) is shipped: registered and in `LITERAL_SHIELD_LANGS`,
    with the csd probe in the `tests/test_string_mask_*_9640.py` pins (#9640)."""
    assert "csd" in ls.SPECS
    assert "csd" in se.LITERAL_SHIELD_LANGS
    in_string, in_comment = " DEFINE FILE(A) GROUP(G) DESCRIPTION('TODO')\n", "* TODO\n"
    assert _family_hits("csd", "planned_debt", in_string) == 0
    assert _family_hits("csd", "planned_debt", in_comment) >= 1


def test_m4_is_specced_trapped_and_shipped() -> None:
    """`"..."` values are literals, `#` and `dnl` are comments (#9640); `$#` and `${#var}` are neither."""
    assert "m4" in ls.SPECS
    assert "m4" in se.LITERAL_SHIELD_LANGS
    in_string, in_comment = 'echo "TODO"\n', "dnl TODO\n"
    assert _family_hits("m4", "planned_debt", in_string) == 0
    assert _family_hits("m4", "planned_debt", in_comment) >= 1
    code = _PRISM.split_streams("n=${#var}; echo $# ${#}; AC_OUTPUT # note\n", "m4")["code_stream"]
    assert "AC_OUTPUT" in code and "note" not in code


def test_jcl_is_specced_trapped_and_shipped() -> None:
    """The jcl spec (quoted values, `//*` comment statements) is shipped: registered and in `LITERAL_SHIELD_LANGS`,
    with the jcl probe in the `tests/test_string_mask_*_9640.py` pins (#9640)."""
    assert "jcl" in ls.SPECS
    assert "jcl" in se.LITERAL_SHIELD_LANGS
    in_string, in_comment = "//S1 EXEC PGM=X,PARM='TODO'\n", "//* TODO\n"
    assert _family_hits("jcl", "planned_debt", in_string) == 0
    assert _family_hits("jcl", "planned_debt", in_comment) >= 1


def test_html_is_specced_trapped_and_shipped() -> None:
    """The html spec (a start tag's quoted attribute values, `<!-- -->`) is shipped: registered and in `LITERAL_SHIELD_LANGS`,
    with the html probe in the `tests/test_string_mask_*_9640.py` pins (#9640)."""
    assert "html" in ls.SPECS
    assert "html" in se.LITERAL_SHIELD_LANGS
    in_string, in_comment = '<a title="TODO fix">x</a>\n', "<!-- TODO fix -->\n"
    assert _family_hits("html", "planned_debt", in_string) == 0
    assert _family_hits("html", "planned_debt", in_comment) >= 1


def test_agc_assembly_is_specced_trapped_and_shipped() -> None:
    """AGC has no string literal: the spec is the `#` remark only (a `'` is a label character). It is shipped: registered
    and in `LITERAL_SHIELD_LANGS`, with the agc probe in the `tests/test_string_mask_*_9640.py` pins (#9640)."""
    assert "agc_assembly" in ls.SPECS
    assert "agc_assembly" in se.LITERAL_SHIELD_LANGS
    label, remark = "COUNT'EM\tCAF\tBIT13\n", "\t\tCAF\tBIT13\t# TODO fix\n"
    assert _family_hits("agc_assembly", "planned_debt", label) == 0
    assert _family_hits("agc_assembly", "planned_debt", remark) >= 1


def test_easytrieve_and_clist_are_held_back() -> None:
    """Specced and trapped, but not shipped: no real source file to hand-read (owner policy (a), 2026-11-30)."""
    for lang in ("easytrieve", "clist"):
        assert lang in ls.SPECS
        assert lang not in se.LITERAL_SHIELD_LANGS
        assert lang not in se.STRING_MASKED_LANGS


@pytest.mark.parametrize("lang", sorted(_BRANCH))
def test_a_keyword_in_a_string_does_not_count_but_the_same_keyword_in_code_does(lang: str) -> None:
    in_string, in_code = _BRANCH[lang]
    assert _branch_hits(lang, in_string) == 0
    assert _branch_hits(lang, in_code) >= 1


@pytest.mark.parametrize(
    ("lang", "src"),
    [
        ("haskell", "f' x = foldl' g x\ng y = if y then 1 else 2\n"),  # primes are not char literals
        ("ocaml", "type 'a t = 'a list\nlet f x = if x then 1 else 2\n"),  # type variables are not char literals
        ("matlab", "y = a';\nif y\n  z\nend\n"),  # a transpose is not a string
        ("julia", "y = A'\nif y\n  z\nend\n"),  # an adjoint is not a char
        ("scheme", "(define x '(1 2))\n(define (f x) (if x 1 2))\n"),  # a quote mark is not a string
        ("lua", "local n = #t\nif n then\n  y()\nend\n"),  # the length operator is not a comment or a string
        ("shell", "n=$#\nif [ $n ]; then\n  y\nfi\n"),  # `$#` is not a comment
        ("ruby", "x = a % b\nif x\n  y\nend\n"),  # modulo is not `%w`
    ],
)
def test_the_ambiguous_character_does_not_hide_the_code_after_it(lang: str, src: str) -> None:
    assert _branch_hits(lang, src) >= 1


@pytest.mark.parametrize("lang", sorted(set(_BRANCH) - {"perl"}))  # perl's `branch` has its own `perl_literals` filter
def test_a_shield_that_blanks_nothing_lets_the_string_keyword_count(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The blank-nothing mutant: with the shield replaced by the identity the in-string keyword counts again, so the
    zero above is the shield's doing (ocaml, f# and nim declared a python-shaped `branch` filter of their own before)."""
    in_string, _ = _BRANCH[lang]
    monkeypatch.setattr(ls, "shield_literals", lambda code, _lang: code)
    assert _branch_hits(lang, in_string) >= 1


def test_the_shielded_copy_is_built_once_per_file_segment(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    real = ls.shield_literals
    monkeypatch.setattr(ls, "shield_literals", lambda code, lang: calls.append(lang) or real(code, lang))
    src = 'if a\n  s = "x"\nend\nwhile b\n  t = "y if z"\nend\n'
    _branch_hits("ruby", src)
    assert calls == ["ruby"]


# --- batch 2 (sql dialects, livecode): the shield inside the engine, registered for the test ----------------------------------

from gitgalaxy.core import detector  # noqa: E402

# lang -> (a `branch` keyword inside a string, the same keyword as code)
_BRANCH_BATCH2: dict[str, tuple[str, str]] = {
    "sqlite": ("SELECT 'CASE WHEN a THEN b END' FROM t;\n", "SELECT CASE WHEN a THEN b END FROM t;\n"),
    "postgresql": (
        "SELECT 'CASE WHEN a THEN b END' FROM t;\n",
        "SELECT CASE WHEN a THEN b END FROM t;\n",
    ),
    "db2_sql": ("SET M = 'CASE WHEN A THEN B END';\n", "SELECT CASE WHEN A THEN B END FROM T;\n"),
    "livecode": ('put "if x then y" into z\n', "on f\n  if x then\n    y\n  end if\nend f\n"),
}


def _register(monkeypatch: pytest.MonkeyPatch, lang: str) -> None:
    monkeypatch.setattr(se, "STRING_MASKED_LANGS", se.STRING_MASKED_LANGS | {lang})
    monkeypatch.setattr(detector, "LITERAL_SHIELD_LANGS", detector.LITERAL_SHIELD_LANGS | {lang})


@pytest.mark.parametrize("lang", sorted(_BRANCH_BATCH2))
def test_batch2_a_keyword_in_a_string_does_not_count_but_in_code_does(
    lang: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _register(monkeypatch, lang)
    in_string, in_code = _BRANCH_BATCH2[lang]
    assert _branch_hits(lang, in_string) == 0
    assert _branch_hits(lang, in_code) >= 1


@pytest.mark.parametrize("lang", sorted(_BRANCH_BATCH2))
def test_batch2_a_shield_that_blanks_nothing_lets_the_string_keyword_count(
    lang: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _register(monkeypatch, lang)
    monkeypatch.setattr(ls, "shield_literals", lambda code, _lang: code)
    assert _branch_hits(lang, _BRANCH_BATCH2[lang][0]) >= 1


@pytest.mark.parametrize(
    ("lang", "src"),
    [
        (
            "postgresql",
            "CREATE FUNCTION f() RETURNS int AS $$\nBEGIN\n  RETURN CASE WHEN x THEN 1 ELSE 2 END;\nEND $$ LANGUAGE plpgsql;\n",
        ),
        (
            "sqlite",
            'SELECT "it\'s" FROM t;\nSELECT CASE WHEN a THEN b END FROM t;\n',
        ),  # a quote inside a quoted identifier
        ("livecode", "on f\n  if x <= $# then\n    y\n  end if\nend f\n"),  # `$#` is not a comment
    ],
)
def test_batch2_code_that_looks_like_a_literal_still_counts(
    lang: str, src: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _register(monkeypatch, lang)
    assert _branch_hits(lang, src) >= 1


# --- interpolation holes: the DELIMITERS stay code, not only the content (#9659 follow-up) --------------------------------
#
# A rule match is judged by its FIRST non-blank character. Shell `time_date_logic` starts at the `(` of `"$(date)"` (its prefix
# class is `[;&|({`)]`), so a shield that blanked the `$(` dropped the whole match while `date` survived (shell parser-cell recall
# 1.00 -> 0.50). Every hole form of every shipped language is listed here with the text that must come back unchanged.

# lang -> {hole kind in `ls.HOLES` (or a feature name): (snippet, text inside it that must survive unchanged)}
_HOLE_CASES: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    "m4": {"m4sh": ('x="built $(date +%s) here"\nAC_OUTPUT\n', ("$(date +%s)",))},
    "shell": {
        "shell": (
            'echo "a $(date +%s) b ${X:-y} c `uname` d $((1 + 2)) e"\n',
            ("$(date +%s)", "${X:-y}", "`uname`", "$((1 + 2))"),
        ),
        "heredoc": ("cat <<EOF\na $(date) ${X} `uname`\nEOF\n", ("$(date)", "${X}", "`uname`")),
    },
    "ruby": {
        "#{": ('x = "a #{File.read(p)} b `#{c}`"\n', ("#{File.read(p)}", "#{c}")),
        "heredoc": ("x = <<~EOS\n  a #{b.c} d\nEOS\n", ("#{b.c}",)),
    },
    "perl": {
        "perl": ('my $x = "a @{[ f() ]} b ${\\ g()} c";\n', ("@{[ f() ]}", "${\\ g()}")),
        "heredoc": ("print <<EOT;\na @{[ f() ]} b\nEOT\n", ("@{[ f() ]}",)),
    },
    "julia": {"jl": ('x = "a $(f(x)) b $name c"\n', ("$(f(x))", "$name"))},
    "powershell": {
        "ps": ('$x = "a $(Get-Date) b $($a.b) c"\n', ("$(Get-Date)", "$($a.b)")),
        "heredoc": ('$x = @"\na $(Get-Date) b\n"@\n', ("$(Get-Date)",)),
    },
    "elixir": {"#{": ('x = "a #{File.read!(p)} b"\n', ("#{File.read!(p)}",))},
    "crystal": {"#{": ('x = "a #{File.read(p)} b"\n', ("#{File.read(p)}",))},
    "abap": {"{": ("lv = |a { lines( lt ) } b|.\n", ("{ lines( lt ) }",))},
    "fsharp": {"{": ('let x = $"a {File.ReadAllText p} b {{lit}}"\n', ("{File.ReadAllText p}",))},
    "hcl": {
        "hcl": ('x = "a ${file(p)} b %{ if c }d%{ endif } e"\n', ("${file(p)}", "%{ if c }", "%{ endif }")),
        "heredoc": ("x = <<EOT\na ${timestamp()} b\nEOT\n", ("${timestamp()}",)),
    },
    "nix": {
        "nix": ('x = "a ${builtins.readFile p} b";\n', ("${builtins.readFile p}",)),
        "indented": ("x = ''\n  a ${builtins.readFile p} b\n'';\n", ("${builtins.readFile p}",)),
    },
    "dockerfile": {
        "shell": ('RUN echo "a $(date) b ${X:-y} c `uname` d"\n', ("$(date)", "${X:-y}", "`uname`")),
        "ps": ('SHELL ["pwsh", "-c"]\nRUN $x = "a $(Get-Date) b"\n', ("$(Get-Date)",)),
    },
    "makefile": {
        "make": ("all:\n\techo \"a $(shell date) b ${X} c\" '$(Y)'\n", ("$(shell date)", "${X}", "$(Y)")),
    },
}


def _hole_kinds(lang: str) -> set[str]:
    return {q.hole for q in ls.SPECS[lang].quotes if q.hole}


@pytest.mark.parametrize("lang", sorted(se.LITERAL_SHIELD_LANGS))
def test_every_hole_form_of_a_shipped_language_is_covered(lang: str) -> None:
    covered = set(_HOLE_CASES.get(lang, {}))
    # fsharp builds its strings in `f_fs_strings` (hole "{"), ruby/perl/shell/powershell heredocs have their own entry
    assert _hole_kinds(lang) - {"{"} <= covered or lang == "fsharp", lang
    if "{" in _hole_kinds(lang):
        assert "{" in covered or lang == "fsharp", lang
    if lang in ("ruby", "shell", "perl", "powershell"):
        assert "heredoc" in covered


@pytest.mark.parametrize(
    ("lang", "kind"), [(lang, kind) for lang, cases in sorted(_HOLE_CASES.items()) for kind in sorted(cases)]
)
def test_hole_delimiters_and_content_survive_the_shield(lang: str, kind: str) -> None:
    snippet, keep = _HOLE_CASES[lang][kind]
    out = ls.shield_literals(snippet, lang)
    for text in keep:
        assert text in out, (lang, kind, text, out)
    # and the literal text around the holes is still blanked
    assert out != snippet  # something around the holes was blanked


def test_the_languages_without_a_hole_form_have_none_in_their_spec() -> None:
    for lang in sorted(se.LITERAL_SHIELD_LANGS - set(_HOLE_CASES)):
        assert not _hole_kinds(lang), lang


# a real construct sitting in a hole counts, where the rule's match starts at the hole's opener or inside it
_HOLE_ENGINE: list[tuple[str, str, str]] = [
    ("shell", "time_date_logic", 'f() {\n  echo "now: $(date)"\n}\n'),
    ("shell", "time_date_logic", 'log "$(date +%s) start"\n'),
    ("shell", "time_date_logic", 'echo "now: `date`"\n'),
    ("shell", "time_date_logic", 'echo "${X:-$(date)}"\n'),
    ("shell", "io", 'echo "$(cat f)"\n'),
    ("ruby", "io", 'x = "a #{File.read(p)} b"\n'),
    ("ruby", "time_date_logic", 'x = "a #{Time.now} b"\n'),
    ("perl", "time_date_logic", 'my $x = "a @{[ time() ]} b";\n'),
    ("perl", "io", 'my $x = "a @{[ open(F, $p) ]} b";\n'),
    ("julia", "time_date_logic", 'x = "a $(now()) b"\n'),
    ("elixir", "io", 'x = "a #{File.read!(p)} b"\n'),
    ("elixir", "time_date_logic", 'x = "a #{DateTime.utc_now()} b"\n'),
    ("powershell", "time_date_logic", '$x = "a $(Get-Date) b"\n'),
    ("powershell", "io", '$x = "a $(Get-Content f) b"\n'),
    ("fsharp", "io", 'let x = $"a {File.ReadAllText p} b"\n'),
    ("fsharp", "time_date_logic", 'let x = $"a {DateTime.Now} b"\n'),
]


@pytest.mark.parametrize(
    ("lang", "family", "src"), _HOLE_ENGINE, ids=[f"{lang}-{fam}-{i}" for i, (lang, fam, _) in enumerate(_HOLE_ENGINE)]
)
def test_a_construct_in_an_interpolation_hole_counts(lang: str, family: str, src: str) -> None:
    ref = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    assert int((res.get("equations") or {}).get(family, 0)) >= 1


def test_a_keyword_in_the_text_around_a_hole_still_does_not_count() -> None:
    assert _branch_hits("ruby", 's = "if #{x} then y end"\n') == 0
    assert _branch_hits("shell", 'echo "if $(x); then y; fi"\n') == 0
    assert _branch_hits("elixir", 's = "if #{x} do y end"\n') == 0


# --- batch 2, no tree-sitter oracle (owner 2026-11-30, policy (a)): the shield inside the engine ---------------------------
# Membership (`LITERAL_SHIELD_LANGS`) is decided with the rest of batch 2; these tests patch it in, the way
# `tests/tools/literal_shield_oracle.py --ab` does, so they pin the shield's effect whatever the membership is.

from gitgalaxy.core import detector  # noqa: E402

# lang -> (family, a keyword of the family inside a string, the same construct as code)
_ENGINE_B2: dict[str, tuple[str, str, str]] = {
    "pli": ("branch", "S = 'IF X THEN Y = 1;';\n", "IF A THEN B = 1;\n"),
    "rexx": ("branch", "s = 'if x then y'\n", "if a then b\n"),
    "abap": ("pointers", "lv = 'TYPE REF TO data'.\n", "DATA lr TYPE REF TO data.\n"),
    "easytrieve": ("branch", "WS-S = 'IF A = B'\n", "IF A = B\nEND-IF\n"),
    "clist": ("branch", "SET &S = 'IF &A = 1 THEN DO'\n", "IF &A = 1 THEN DO\nEND\n"),
}


def _family_hits(lang: str, family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    return int((res.get("equations") or {}).get(family, 0))


def _mask_in(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(se, "STRING_MASKED_LANGS", se.STRING_MASKED_LANGS | {lang})
    monkeypatch.setattr(detector, "LITERAL_SHIELD_LANGS", detector.LITERAL_SHIELD_LANGS | {lang})


@pytest.mark.parametrize("lang", sorted(_ENGINE_B2))
def test_batch_two_a_keyword_in_a_string_stops_counting_once_masked(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    family, in_string, in_code = _ENGINE_B2[lang]
    with monkeypatch.context() as m:  # not masked: the in-string keyword counts
        m.setattr(se, "STRING_MASKED_LANGS", se.STRING_MASKED_LANGS - {lang})
        m.setattr(detector, "LITERAL_SHIELD_LANGS", detector.LITERAL_SHIELD_LANGS - {lang})
        assert _family_hits(lang, family, in_string) >= 1
    _mask_in(lang, monkeypatch)
    assert _family_hits(lang, family, in_string) == 0
    assert _family_hits(lang, family, in_code) >= 1


@pytest.mark.parametrize("lang", sorted(_ENGINE_B2))
def test_batch_two_blank_nothing_mutant_keeps_the_hit(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    family, in_string, _ = _ENGINE_B2[lang]
    _mask_in(lang, monkeypatch)
    monkeypatch.setattr(ls, "shield_literals", lambda code, _lang: code)
    assert _family_hits(lang, family, in_string) >= 1


@pytest.mark.parametrize(
    "src",
    [
        "jobs:\n  a:\n    steps:\n      - run: 'chmod 777 /tmp/probe'\n",
        'jobs:\n  a:\n    steps:\n      - run: "chmod 777 /tmp/probe"\n',
        "script:\n  - 'chmod 777 /tmp/probe'\n",
    ],
)
def test_yaml_quoted_program_value_still_counts_signals(src: str) -> None:
    """#9724: a quoted `run:` / `script:` value is an embedded shell program, so the shield must leave it as code."""
    assert _family_hits("yaml", "safety_bypasses", src) >= 1
    assert _family_hits("yaml", "safety_bypasses", "env:\n  NOTE: 'chmod 777 /tmp/probe'\n") == 0


def test_batch_two_unterminated_literals_never_cascade() -> None:
    tails = {
        "pli": "S = 'ABC",
        "rexx": "say 'abc",
        "abap": "lv = 'abc",
        "easytrieve": "WS-S = 'ABC",
        "clist": "WRITE 'ABC",
    }
    for lang, head in tails.items():
        src = head + "\nIF X THEN Y\nIF Z THEN W\n"
        assert ls.shield_literals(src, lang).split("\n", 1)[1] == src.split("\n", 1)[1], lang
    src = "         MNOTE 'ABC\n         BC    8,X\n"  # hlasm: a short line is never continued
    assert ls.shield_literals(src, "hlasm").split("\n", 1)[1] == src.split("\n", 1)[1]


def test_abap_template_holes_survive_the_shield() -> None:
    out = ls.shield_literals("lv = |a { lo_x->run( ) } b { COND #( WHEN c = 1 THEN 2 ) } d|.\n", "abap")
    assert "{ lo_x->run( ) }" in out and "{ COND #( WHEN c = 1 THEN 2 ) }" in out
    assert "|" not in out and " b " not in out and " d" not in out  # the template text and its bars are blanked


# hlasm. The rules count a statement keyword only in operation position and walk operands over WHOLE quoted strings, so
# a keyword in a quoted operand or a remark never matches, masked or not (owner 2026-11-29/30). What a column-1
# anchor can not see is a CONTINUATION line (column 16) that is the rest of a remark or of a quoted string: the
# operation-position rules read its first word as an operation, and the shield is what blanks it.
_HLASM_QUOTED_OR_REMARK: list[tuple[str, str, str]] = [
    ("pointers", "         MNOTE 'DC A(X)'\n", "         DC    A(X)\n"),
    ("pointers", "         MNOTE 'LA R1,=A(X)'\n", "         L     R1,=A(X)\n"),
    ("ipc_rpc_bridges", "         MNOTE 'EXEC CICS LINK PROGRAM(X)'\n", "         EXEC CICS LINK PROGRAM(X)\n"),
    ("ipc_rpc_bridges", "         LA    R1,0     EXEC CICS LINK PROGRAM(X)\n", "         EXEC CICS LINK PROGRAM(X)\n"),
    ("pointers", "         LA    R1,0     uses =A(X) later\n", "         L     R1,=A(X)  remark\n"),
]


@pytest.mark.parametrize(
    ("family", "hidden", "code"),
    _HLASM_QUOTED_OR_REMARK,
    ids=[f"{f}-{i}" for i, (f, _, _) in enumerate(_HLASM_QUOTED_OR_REMARK)],
)
@pytest.mark.parametrize("masked", [False, True])
def test_hlasm_a_keyword_in_a_quoted_operand_or_remark_never_counts(
    family: str, hidden: str, code: str, masked: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    if masked:
        _mask_in("hlasm", monkeypatch)
    assert _family_hits("hlasm", family, hidden) == 0
    assert _family_hits("hlasm", family, code) == 1


def _col72(text: str) -> str:
    return text.ljust(71) + "X\n"


_HLASM_CONTINUED = {
    "remark": _col72("         LR    R1,R2      first part of the remark") + "               WTO   goes here\n",
    "string": _col72("         MNOTE '" + "A" * 56) + "               WTO   inside the string'\n",
}


@pytest.mark.parametrize("kind", sorted(_HLASM_CONTINUED))
def test_hlasm_a_continued_remark_or_string_is_blanked_by_the_shield(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = _HLASM_CONTINUED[kind]
    with monkeypatch.context() as m:  # not masked: `WTO` in column 16 reads as an operation
        m.setattr(se, "STRING_MASKED_LANGS", se.STRING_MASKED_LANGS - {"hlasm"})
        m.setattr(detector, "LITERAL_SHIELD_LANGS", detector.LITERAL_SHIELD_LANGS - {"hlasm"})
        assert _family_hits("hlasm", "debug_prints", src) == 1
    _mask_in("hlasm", monkeypatch)
    assert _family_hits("hlasm", "debug_prints", src) == 0
    assert _family_hits("hlasm", "debug_prints", "         WTO   'HELLO'\n") == 1
    monkeypatch.setattr(ls, "shield_literals", lambda c, _lang: c)  # the blank-nothing mutant
    assert _family_hits("hlasm", "debug_prints", src) == 1


# --- batch 2 members whose engine check is not above: (family, a keyword of it inside a string, the same construct as code) ---
_ENGINE_REST: dict[str, tuple[str, str, str]] = {
    "cobol": ("branch", "       MOVE 'IF X THEN Y' TO A.\n", "       IF A = B\n           MOVE 1 TO C\n       END-IF.\n"),
    "fortran": ("branch", "s = 'if (x) then'\n", "if (x) then\n  y = 1\nend if\n"),
    "ada": ("branch", 'S : String := "if X then Y";\n', "if X then\n   Y;\nend if;\n"),
    "hcl": ("branch", 'x = "a if b"\ny = "c ? d : e"\n', "x = a ? b : c\n"),
    "css": ("branch", 'a { content: "@media screen and (min-width: 1px)"; }\n', "@media screen and (min-width: 1px) { a { color: red; } }\n"),
    "yaml": ("branch", "a: 'if: x'\nb: \"if x\"\n", "if: x\n"),
    "dockerfile": ("branch", "RUN echo 'if [ x ]; then y; fi'\n", "RUN if [ x ]; then y; fi\n"),
    "makefile": ("io", 'all:\n\techo "cat /etc/passwd > out.txt"\n', "all:\n\tcat /etc/passwd > out.txt\n"),
    "assembly": ("branch", 'msg: .ascii "jne done"\n', "    cmp eax, 1\n    jne done\n"),
    "jcl": ("planned_debt", "//S1 EXEC PGM=X,PARM='TODO'\n", "//* TODO\n"),
    "bms": ("planned_debt", "  DFHMDF POS=(1,1),INITIAL='TODO'\n", "* TODO\n"),
    "csd": ("planned_debt", " DEFINE FILE(A) GROUP(G) DESCRIPTION('TODO')\n", "* TODO\n"),
    "html": ("planned_debt", '<a title="TODO fix">x</a>\n', "<!-- TODO fix -->\n"),
    "m4": ("io", 'echo "AC_OUTPUT"\n', "AC_OUTPUT\n"),
}  # fmt: skip


@pytest.mark.parametrize("lang", sorted(_ENGINE_REST))
def test_batch_two_shield_in_the_engine_rest(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    family, in_string, in_code = _ENGINE_REST[lang]
    assert lang in se.LITERAL_SHIELD_LANGS
    assert _family_hits(lang, family, in_string) == 0
    assert _family_hits(lang, family, in_code) >= 1
    monkeypatch.setattr(ls, "shield_literals", lambda c, _lang: c)  # the blank-nothing mutant
    assert _family_hits(lang, family, in_string) >= 1


def test_every_shielded_language_has_an_engine_check() -> None:
    """A member of `LITERAL_SHIELD_LANGS` with no in-the-engine check could ship a shield the engine never calls. nix is an
    exception: its only rule is `calls_out`, which the default never reaches (traps and the oracle pin its shield). So is
    agc_assembly: Prism already strips a `#` remark from the code a rule reads (measured with the shield off: a keyword in
    a remark, a stray quote or `/*` in one, none changes a count), so no engine input tells the shield on from off; the
    spec is pinned by the traps and the `tests/test_string_mask_*_9640.py` probes."""
    checked = (
        set(_BRANCH)
        | set(_BRANCH_HELDBACK)
        | set(_BRANCH_BATCH2)
        | set(_ENGINE_B2)
        | set(_ENGINE_REST)
        | {"hlasm", "nix", "agc_assembly"}
    )
    assert set(se.LITERAL_SHIELD_LANGS) <= checked, sorted(set(se.LITERAL_SHIELD_LANGS) - checked)


# a called program's name is a string literal: the rule arm that reads it starts at CALL (code), so it still counts; the same
# name inside a message does not (cobol.py listeners / test / telemetry / events / panics_and_aborts, batch 2)
_COBOL_CALLS: list[tuple[str, str, str]] = [
    ("listeners", "       CALL 'MQGET' USING H O M.\n", "       DISPLAY 'MQGET FAILED'.\n"),
    ("listeners", '       CALL "MQGET" USING H.\n', '       DISPLAY "MQGET FAILED".\n'),
    ("test", "       CALL 'ZUNIT'.\n", "       DISPLAY 'RUN ZUNIT'.\n"),
    ("telemetry", '       CALL "CEEDUMP" USING A.\n', "       DISPLAY 'CEEDUMP X'.\n"),
    ("events", '       CALL "MQPUT" USING H.\n', "       DISPLAY 'MQPUT X'.\n"),
    ("panics_and_aborts", '       CALL "CEE3ABD" USING A B.\n', "       DISPLAY 'CALL CEE3ABD'.\n"),
]


@pytest.mark.parametrize(("family", "call", "message"), _COBOL_CALLS)
def test_cobol_a_called_program_name_counts_and_the_same_name_in_a_message_does_not(
    family: str, call: str, message: str
) -> None:
    assert _family_hits("cobol", family, call) == 1
    assert _family_hits("cobol", family, message) == 0


# hcl rules key on the resource TYPE, which sits in a quoted block label: a label is a name (`f_hcl_label`), a value is a string
@pytest.mark.parametrize(
    ("family", "label", "value"),
    [
        ("events", 'resource "aws_sns_topic" "alerts" {}\n', 'x = "aws_sns_topic"\n'),
        ("api", 'resource "aws_api_gateway_rest_api" "api" {}\n', 'description = "aws_api_gateway_rest_api"\n'),
    ],
)
def test_hcl_a_block_label_counts_and_the_same_name_in_a_value_does_not(family: str, label: str, value: str) -> None:
    assert _family_hits("hcl", family, label) == 1
    assert _family_hits("hcl", family, value) == 0


# rexx host commands keep their evidence; abap lock function modules are called by a quoted name (batch 2)
@pytest.mark.parametrize(
    ("lang", "family", "code", "message"),
    [
        ("rexx", "cleanup", 'If RC = 0 Then "FREE DD(X)"\n', "say 'free the file'\n"),
        # #12170: ENQUEUE_ is sync_locks' alone (ruling 2026-12-29)
        ("abap", "concurrency", "CALL FUNCTION 'JOB_SUBMIT'.\n", "lv = 'JOB_SUBMIT'.\n"),
        ("abap", "sync_locks", "CALL FUNCTION 'DEQUEUE_EZTAB'.\n", "lv = 'DEQUEUE_EZTAB'.\n"),
    ],
)
def test_batch_two_command_and_called_name_evidence_counts(lang: str, family: str, code: str, message: str) -> None:
    assert _family_hits(lang, family, code) >= 1
    assert _family_hits(lang, family, message) == 0


# #9894: a match opening on an f-string hole's `{` (or a literal `(` before the hole) swallowed the comprehension inside it
_PY_HOLE_COMPREHENSIONS = {
    "list in a hole": ('x = f"Bus {[hex(v) for v in d]}"\n', 1),
    "generator argument": ('x = f"{sum(v for v in d)}"\n', 1),
    "literal paren before the hole": ('x = f"n ({[v for v in d]})"\n', 1),
    "set nested in the hole": ('x = f"{ {v for v in d} }"\n', 1),
    "raw f-string": ('x = rf"{[v for v in d]}" + fr"{[v for v in d]}"\n', 2),
    "two holes": ('x = f"{[v for v in d]} and {[w for w in d]}"\n', 2),
    "outside a string": ("x = [v for v in d]\n", 1),
    "plain string": ('x = "{[v for v in d]}"\n', 0),
    "f-string literal text": ('x = f"[v for v in d] {d}"\n', 0),
    "escaped braces": ('x = f"{{[v for v in d]}}"\n', 0),
    "comment": ('x = 1  # f"{[v for v in d]}"\n', 0),
}


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize("shape", list(_PY_HOLE_COMPREHENSIONS))
def test_python_a_comprehension_in_an_f_string_hole_counts(lang: str, shape: str) -> None:
    code, expected = _PY_HOLE_COMPREHENSIONS[shape]
    assert _family_hits(lang, "comprehensions", "def f(d):\n    " + code) == expected


# #10753: perl defined-or `//` / `//=` leading a continuation line is an operator, not an empty regex
_PERL_DOR_CONT = {
    "after hash subscript": "my $x = $h{a}\n  // 'd';\n",
    "after variable": "my $x = $v\n  // 'd';\n",
    "after paren": "my $x = f($v)\n  // 'd';\n",
    "after method call": "my $x = $o->m()\n  // 'd';\n",
    "after identifier-ish bareword value": "my $x = $o->name\n  // 'd';\n",
    "assign-or after subscript": "$C{x}\n  //= new();\n",
    "blank line between": "my $x = $v\n\n  // 'd';\n",
}


@pytest.mark.parametrize("shape", list(_PERL_DOR_CONT))
def test_perl_defined_or_leading_a_continuation_line_stays_code(shape: str) -> None:
    code = _PERL_DOR_CONT[shape]
    mask = ls.literal_mask(code, "perl")
    at = code.index("//")
    assert mask is None or all(not mask[k] for k in range(at, at + 2)), shape


@pytest.mark.parametrize("code", ["my @p = split\n  //, $s;\n", "if ($s =~\n  //) { 1 }\n"])
def test_perl_regex_at_a_line_start_after_split_or_match_is_still_a_literal(code: str) -> None:
    mask = ls.literal_mask(code, "perl")
    at = code.index("//")
    assert mask is not None and any(mask[k] for k in range(at, at + 2))
