# ==============================================================================
# GitGalaxy Core: receiver typing for C++, Go, Rust, TypeScript/JavaScript and Zig (#8161, X3)
#
# PURPOSE:
# `x.m()` on a receiver the scan cannot type is at best the ambiguous `receiver`
# guess (call_resolver._visible_receiver). Python and Java already name a
# receiver's class from the calling function's own text (detector.py,
# `_python_receiver_types` / `_java_receiver_types`); this module does the same
# for four more languages, so the resolver's `typed` step can link `x.m()` to
# that class's method. The evidence, all lexical and all from one file:
#   - the function's parameters and locals with a written type
#     (`cfg: &Config`, `var y Config`, `const Config& cfg`, `let c: Config`);
#   - a local bound to a construction of a named type
#     (`T::new(..)`, `T { .. }`, `&T{..}`, `new(T)`, `new T(..)`, `T x;`,
#     `auto x = T(..)`, `std::make_unique<T>(..)`);
#   - the file's struct/class field declarations, for `self.x` / `this.x`
#     (and, in C++, a bare `x_` that no local declares: an implicit `this`).
# A name bound twice with different types, or also bound with no type the scan
# can read (`x, err := f()`, `for x in`, `auto x = f()`), maps to "": the
# resolver then neither guesses nor falls back to a field of that name. The
# answer is only a candidate: the resolver keeps it only when it names a class
# the repository defines (call_resolver._is_class), and links only when that
# class (or an ancestor) has the method. Every quantifier is bounded; the text
# is the literal-shielded unit (strings and comments blanked).
# ==============================================================================
import bisect
import itertools
import re
from collections.abc import Callable, Iterable, Iterator
from typing import NamedTuple

from gitgalaxy.core.return_types import extract_return_type
from gitgalaxy.standards.language_standards.identifiers import NAME

TYPED_LANGS = frozenset({"cpp", "go", "rust", "typescript", "javascript", "zig"})

_Found = dict[str, str | None]


def _note(found: _Found, name: str, cls: str | None) -> None:
    """Record `name: cls`; a second, different answer (or None) makes it None."""
    if name in found and found[name] != cls:
        found[name] = None
    else:
        found.setdefault(name, cls)


def _close(text: str, i: int, limit: int = 4000) -> int:
    """Index just past the bracket matching the opener at `text[i]`, or -1."""
    pairs = {"(": ")", "{": "}", "[": "]", "<": ">"}
    opener = text[i]
    closer = pairs[opener]
    depth = 0
    for k in range(i, min(len(text), i + limit)):
        ch = text[k]
        if ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return k + 1
    return -1


_BRACE_RE = re.compile(r"[{}]")
_PAREN_RE = re.compile(r"[()]")
_NON_NL_RE = re.compile(r"[^\n]+")


def _blank_non_nl(m: re.Match[str]) -> str:
    return " " * (m.end() - m.start())


def _brace_closes(text: str) -> dict[int, int]:
    """Every `{` -> the index just past its matching `}` (an unmatched `{` is absent), in one pass.

    The same answer as `_close(text, i)` with no limit for each `{`, but linear: a file of unclosed
    openers (`type T struct {` ... with no `}`) made per-opener scans quadratic.
    """
    out: dict[int, int] = {}
    stack: list[int] = []
    for m in _BRACE_RE.finditer(text):
        k = m.start()
        if text[k] == "{":
            stack.append(k)
        elif stack:
            out[stack.pop()] = k + 1
    return out


def _ends_statement(text: str, end: int, tails: re.Pattern[str]) -> bool:
    """Whether the expression ending at `end` is the whole initializer (`;`, or a language's harmless tail)."""
    return end > 0 and tails.match(text, end) is not None


def _blank_bodies(text: str, opens: re.Pattern[str]) -> str:
    """`text` with the brace body after each `opens` match blanked (newlines kept): what is left declares fields."""
    if "{" not in text:
        return text
    closes = _brace_closes(text)
    chunks: list[str] = []
    last = 0
    pos = 0
    while True:
        m = opens.search(text, pos)
        if m is None:
            break
        start = m.end() - 1
        end = closes.get(start, -1)
        if end < 0:
            break
        chunks.append(text[last : start + 1])
        chunks.append(_NON_NL_RE.sub(_blank_non_nl, text[start + 1 : end - 1]))
        last = end - 1
        pos = end
    if not chunks:
        return text
    chunks.append(text[last:])
    return "".join(chunks)


# ------------------------------------------------------------------------------ Rust
_RS_PATH = r"(?:(?:crate|self|super|[A-Za-z_]\w{0,63})::){0,6}"
# a written type: `&'a mut dyn path::Type<..>`; group `t` is the type's leaf, `g` its generic arguments
_RS_TYPE = (
    r"&?[ \t]*+(?:'\w{1,32}[ \t]+)?(?:mut[ \t]+)?(?:(?:dyn|impl)[ \t]+)?" + _RS_PATH + r"(?P<t>[A-Z]\w{0,127})"
    r"(?P<g><[^;=(){}]{0,200}?>)?"
)
_RS_PARAM = re.compile(
    r"(?<![\w.])(?:mut[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*+:[ \t]*+" + _RS_TYPE + r"[ \t\r\n]*(?=[,)=;]|\Z)"
)
# `s: &str`, `n: u32`: a primitive receiver, whose methods no struct of the repo declares
_RS_PRIMITIVE_NAMES = "str|bool|char|[iu](?:8|16|32|64|128|size)|f32|f64"
_RS_PRIMITIVE = re.compile(
    r"(?<![\w.:])(?:mut[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*+:(?!:)[ \t]*+(?:&[ \t]*+(?:'\w{1,32}[ \t]+)?(?:mut[ \t]+)?)?"
    r"(?P<t>" + _RS_PRIMITIVE_NAMES + r")\b[ \t\r\n]*(?=[,)=;|]|\Z)"
)
_RS_LET_TYPED = re.compile(
    r"\blet[ \t]+(?:mut[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*+:[ \t]*+" + _RS_TYPE + r"[ \t]*(?=[=;])"
)
_RS_LET = re.compile(
    r"\blet[ \t]+(?:mut[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*=[ \t]*&?(?:mut[ \t]+)?" + _RS_PATH + r"(?P<t>[A-Z]\w{0,127})"
    r"(?:::<[^;=(){}]{0,200}?>)?[ \t]*(?:::[ \t]*(?P<f>\w{1,64})[ \t]*(?P<call>\()|(?P<lit>[{(]))"
)
# `let x = <anything else>`: bound, with no type the scan reads
_RS_LET_ANY = re.compile(r"\blet[ \t]+(?:mut[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*(?:=|;)")
# #3641: possessive blanks after `for` (linear); the second branch is the one match a shorter run could add
_RS_FOR = re.compile(r"\bfor(?:[ \t]++|[ \t]+(?=[ \t]{2}in\b))(?P<p>[^{};]{1,200}?)[ \t]++in\b")
_RS_CLOSURE = re.compile(r"(?:^|[(,=]|move)[ \t]*\|(?P<p>[^|;{}]{0,200})\|")
# `name: &[T]` / `[T; N]` / `Vec<T>` / `VecDeque<T>`: a collection whose elements are `T`
_RS_ELEMENTS = re.compile(
    r"(?<![\w.:])(?:mut[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*+:(?!:)[ \t\r\n]*+&?[ \t]*+(?:'\w{1,32}[ \t]+)?(?:mut[ \t]+)?"
    r"(?:(?:" + _RS_PATH + r")(?:Vec|VecDeque)<|\[)[ \t]*+" + _RS_TYPE + r"[ \t\r\n]*+(?=[>\];])"
)
# `name: HashMap<K, T>` / `BTreeMap<K, T>`: a map whose values are `T`
_RS_MAP_VALUES = re.compile(
    r"(?<![\w.:])(?:mut[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*+:(?!:)[ \t\r\n]*+&?[ \t]*+(?:'\w{1,32}[ \t]+)?(?:mut[ \t]+)?"
    r"(?:" + _RS_PATH + r")(?:HashMap|BTreeMap)<[^<>;=(){}]{1,80}?,[ \t\r\n]*+" + _RS_TYPE + r"[ \t\r\n]*+(?=>)"
)
# `let xs = vec![T, ..]` / `[T::new(); 3]`: the first element names the type of all of them
_RS_LET_LITERAL = re.compile(
    r"\blet[ \t]+(?:mut[ \t]+)?[a-z_]\w{0,63}[ \t]*=[ \t\r\n]*+(?:&[ \t]*+)?(?:vec![ \t]*+)?\[[ \t\r\n]*+"
    + _RS_PATH
    + r"(?P<t>[A-Z]\w{1,127})"
    r"(?=[ \t\r\n]*(?:[,;\]{(]|::[ \t]*(?:new\w{0,40}|default|from\w{0,40}|with_\w{1,40})[ \t]*\())"
)
_RS_NOT_ELEMENTS = frozenset({"Some", "Ok", "Err", "None"})
# adapters that hand on an `Option` of the same value
_RS_VIEW = r"(?:[ \t\r\n]{0,80}\.(?:as_ref|as_mut|as_deref|as_deref_mut|take|clone|copied|cloned)\(\))?"
# a local, or a field of `self`
_RS_NAMED = r"(?<![\w.])(?P<x>(?:self\.)?[a-z_]\w{0,63})"
# the collection walked: named, or the one an `Option` / `Result` hands out (`xs.as_ref().unwrap()`, `xs?`)
_RS_COLLECTION = (
    _RS_NAMED + r"(?P<open>" + _RS_VIEW + r"[ \t\r\n]{0,80}(?:\.(?:unwrap\(\)|expect\([^()]{0,120}\))|\?))?"
)
_RS_ITER = _RS_VIEW + r"[ \t\r\n]{0,80}\.(?P<it>iter|iter_mut|into_iter|values|values_mut|into_values)\(\)"
# adapters that hand on the same elements
_RS_SAME = (
    r"(?:[ \t\r\n]{0,80}\.(?:(?:rev|copied|cloned|peekable|cycle)\(\)|(?:skip|take|step_by)\([^()|]{0,40}\))){0,4}"
)
# `.iter().flatten()`: the elements inside an `Option<Vec<T>>`, or of a `Vec<Option<T>>`
_RS_FLAT = r"(?P<flat>[ \t\r\n]{0,80}\.flatten\(\)" + _RS_SAME + r")?"
_RS_ENUMERATE = r"(?P<en>[ \t\r\n]{0,80}\.enumerate\(\))?"
# `x` / `&mut x`, or the `(i, x)` an `enumerate()` gives
_RS_BOUND = (
    r"(?:\([ \t]*[a-z_]\w{0,63}[ \t]*,[ \t]*(?:&[ \t]*)?(?:mut[ \t]+)?(?P<second>[a-z_]\w{0,63})[ \t]*\)"
    r"|(?:&[ \t]*){0,2}(?:mut[ \t]+)?(?P<one>[a-z_]\w{0,63}))"
)
# the name an adapter over `xs.iter()` gives its closure: one element of `xs`
_RS_ELEMENT_CLOSURE = re.compile(
    _RS_COLLECTION + _RS_ITER + _RS_SAME + _RS_FLAT + _RS_ENUMERATE + r"[ \t\r\n]{0,80}\."
    r"(?:for_each|try_for_each|map|filter|filter_map|flat_map|find|find_map|any|all|position|take_while|skip_while|inspect)"
    r"\([ \t\r\n]{0,80}(?:move[ \t]+)?(?P<bar>\|)[ \t]*" + _RS_BOUND + r"[ \t]*\|"
)
# `for x in &xs` / `for (i, x) in xs.iter().enumerate()`: one element of `xs`
_RS_ELEMENT_FOR = re.compile(
    r"\bfor[ \t]+(?P<p>"
    + _RS_BOUND
    + r")[ \t]+in[ \t]+(?:&[ \t]*(?:mut[ \t]+)?)?"
    + _RS_COLLECTION
    + r"(?:"
    + _RS_ITER
    + r")?"
    + _RS_SAME
    + _RS_FLAT
    + _RS_ENUMERATE
    + r"[ \t\r\n]{0,80}\{"
)
# the `Option` of one element: `xs.first()`, `m.get(&k)`, `xs.pop()`, `xs.iter().find(..)`
_RS_OPTION = (
    _RS_COLLECTION
    + r"(?:"
    + _RS_ITER
    + _RS_SAME
    + _RS_FLAT
    + r"[ \t\r\n]{0,80}\.(?:next\(\)|last\(\)|nth\([^()]{0,40}\)"
    r"|find\((?:[^()]|\([^()]{0,40}\)){0,120}\))"
    r"|[ \t\r\n]{0,80}\.(?:(?:first|last|front|back)(?:_mut)?\(\)|pop(?:_front|_back)?\(\)"
    r"|get(?:_mut)?\((?:(?!\.\.)[^()]){0,40}\)))"
)
# `xs.first().unwrap()` / `m.get(&k)?` / `xs.pop().expect(..)`: one element, taken out of its `Option`
_RS_ACCESS = _RS_OPTION + r"[ \t\r\n]{0,80}(?:\.(?:unwrap\(\)|expect\([^()]{0,120}\))|\?)"
_RS_ACCESS_END = re.compile(_RS_ACCESS + r"\Z")
_RS_LET_ACCESS = re.compile(
    r"\blet[ \t]+(?:mut[ \t]+)?[a-z_]\w{0,63}[ \t]*=[ \t\r\n]*+(?:&[ \t]*+)?(?:mut[ \t]++)?" + _RS_ACCESS + r"[ \t]*+;"
)
# `Some(x)` / `Ok(x)` / `Err(e)` as a pattern: after `let` (`if let`, `while let`, `let .. else`) or as a `match` arm
_RS_BOUND_NAME = r"\([ \t]*(?:&[ \t]*)?(?:(?:ref|mut)[ \t]+){0,2}(?P<n>[a-z_]\w{0,63})[ \t]*\)"
_RS_SOME = r"\b(?P<w>Some|Ok|Err)" + _RS_BOUND_NAME
_RS_LET_SOME = re.compile(r"\blet[ \t]+" + _RS_SOME + r"[ \t]*=(?!=)")
_RS_ARM_SOME = re.compile(_RS_SOME + r"(?=[ \t\r\n]*(?:if\b[^{};]{0,120}?)?=>)")
# `Message::Start(p)` / `Job::Pair(a, b)` / `Job::Run { pump, motor: m, .. }` as a pattern
_RS_VARIANT_OF = (
    r"\b(?P<e>[A-Z]\w{0,127})::(?P<v>[A-Z]\w{0,127})[ \t\r\n]{0,80}"
    r"(?:\((?P<tup>[^(){}]{0,200})\)|\{(?P<rec>[^(){}]{0,200})\})"
)
_RS_LET_VARIANT = re.compile(r"\blet[ \t]+(?:(?:Some|Ok)\([ \t]*)?" + _RS_PATH + _RS_VARIANT_OF + r"[ \t)]*=(?!=)")
_RS_ARM_VARIANT = re.compile(_RS_VARIANT_OF + r"(?=[ \t\r\n)]*+(?:if\b[^{};]{0,120}?)?=>)")
# one item of such a pattern: the name bound, after the field it is taken from in a `{..}` one
_RS_ITEM = re.compile(
    r"[ \t\r\n]*+(?:(?P<f>[a-z_]\w{0,63})[ \t]*+:[ \t\r\n]*+)?(?:&[ \t]*+)?(?:(?:ref|mut)[ \t]++){0,2}"
    r"(?P<n>[a-z_]\w{0,63})[ \t\r\n]*+\Z"
)
_RS_SOME_OF = re.compile(r"[ \t\r\n]*+(?:&[ \t]*+)?(?:mut[ \t]++)?" + _RS_OPTION + r"[ \t\r\n]*+(?=\{|else\b|&&)")
_RS_MATCH_OF = re.compile(r"\bmatch[ \t]++(?:&[ \t]*+)?(?:mut[ \t]++)?" + _RS_OPTION + r"[ \t\r\n]*+\{")
# `let xs = Vec::new()` / `HashMap::with_capacity(n)` / `vec![]`: what it holds is what is put in later
_RS_LET_EMPTY = re.compile(
    r"\blet[ \t]+(?:mut[ \t]+)?[a-z_]\w{0,63}[ \t]*=[ \t\r\n]*+(?:(?:std::collections::)?"
    r"(?P<c>Vec|VecDeque|HashMap|BTreeMap)(?:::<(?P<g>[^;=(){}]{1,80}?)>)?::"
    r"(?:new\(\)|default\(\)|with_capacity\([^;]{0,60}\))"
    r"|vec![ \t]*+\[[ \t\r\n]*+\])[ \t]*+;"
)
# ---- `Option<T>` / `Result<T, E>`: `name?` is the class of `T`, `name!` of `E`, `name?[]` of `T`'s elements
_RS_WRAPS = ("Option", "Result")
# the `T` of a written `<T>` / `<T, E>`, and the `E`
_RS_INNER = re.compile(r"<[ \t\r\n]*+" + _RS_TYPE + r"[ \t\r\n]*+(?:,[^;=(){}]{0,120})?>\Z")
_RS_ERROR = re.compile(r",[ \t\r\n]*+" + _RS_TYPE + r"[ \t\r\n]*+,?[ \t\r\n]*+>\Z")
# the element of a written `<Vec<T>>` / `<&[T], E>`
_RS_MANY = re.compile(
    r"<[ \t\r\n]*+(?:&[ \t]*+)?(?:'\w{1,32}[ \t]+)?(?:mut[ \t]+)?(?:"
    + _RS_PATH
    + r"(?:Vec|VecDeque)<|\[)[ \t]*+"
    + _RS_TYPE
    + r"[ \t\r\n]*+[>\]][ \t\r\n]*+(?:,[^;=(){}]{0,120})?>\Z"
)
# the value of a written `<HashMap<K, V>>` / `<BTreeMap<K, V>, E>`
_RS_MAPPED = re.compile(
    r"<[ \t\r\n]*+(?:&[ \t]*+)?(?:'\w{1,32}[ \t]+)?(?:mut[ \t]+)?(?:"
    + _RS_PATH
    + r"(?:HashMap|BTreeMap)<)[^<>;=(){}]{1,80}?,[ \t\r\n]*+"
    + _RS_TYPE
    + r"[ \t\r\n]*+>[ \t\r\n]*+(?:,[^;=(){}]{0,120})?>\Z"
)
_RS_MAYBE = _RS_NAMED + _RS_VIEW
# `Some(p) = &self.pump` / `match pump.as_ref() {`: the whole `Option` is what is matched
_RS_SOME_OF_MAYBE = re.compile(r"[ \t\r\n]*+(?:&[ \t]*+)?(?:mut[ \t]++)?" + _RS_MAYBE + r"[ \t\r\n]*+(?=\{|else\b|&&)")
_RS_MATCH_MAYBE = re.compile(r"\bmatch[ \t]++(?:&[ \t]*+)?(?:mut[ \t]++)?" + _RS_MAYBE + r"[ \t\r\n]*+\{")
# `pump.as_ref().unwrap()` / `self.pump?`
_RS_UNWRAP = _RS_MAYBE + r"[ \t\r\n]{0,80}(?:\.(?:unwrap\(\)|expect\([^()]{0,120}\))|\?)"
_RS_UNWRAP_END = re.compile(_RS_UNWRAP + r"\Z")
_RS_LET_UNWRAP = re.compile(
    r"\blet[ \t]+(?:mut[ \t]+)?[a-z_]\w{0,63}[ \t]*=[ \t\r\n]*+(?:&[ \t]*+)?(?:mut[ \t]++)?" + _RS_UNWRAP + r"[ \t]*+;"
)
# `r.unwrap_err()`: what a `Result` holds when it failed
_RS_UNWRAP_ERR_END = re.compile(_RS_MAYBE + r"[ \t\r\n]{0,80}\.(?:unwrap_err\(\)|expect_err\([^()]{0,120}\))\Z")
# `r.map_err(|e| ..)`: the closure is given the error
_RS_ERR_CLOSURE = re.compile(
    _RS_MAYBE + r"[ \t\r\n]{0,80}\.(?:map_err|inspect_err|is_err_and)"
    r"\([ \t\r\n]{0,80}(?:move[ \t]+)?(?P<bar>\|)[ \t]*+(?:&[ \t]*+)?(?:mut[ \t]+)?(?P<one>[a-z_]\w{0,63})[ \t]*+\|"
)
# `pump.as_ref().map(|p| ..)`: the closure is given the value inside
_RS_MAYBE_CLOSURE = re.compile(
    _RS_MAYBE + r"[ \t\r\n]{0,80}\.(?:map|and_then|inspect|filter|is_some_and|is_none_or)"
    r"\([ \t\r\n]{0,80}(?:move[ \t]+)?(?P<bar>\|)[ \t]*+(?:&[ \t]*+)?(?:mut[ \t]+)?(?P<one>[a-z_]\w{0,63})[ \t]*+\|"
)
# what only an `Option` answers: a name these are called on is not rebound to the value inside
_RS_OPTION_ONLY = (
    "as_ref|as_mut|as_deref|as_deref_mut|take|replace|map|map_or|map_or_else|and_then|is_some|is_none|is_some_and"
    "|unwrap|unwrap_or|unwrap_or_else|unwrap_or_default|expect|ok_or|ok_or_else|filter|or_else|iter|insert"
    "|get_or_insert_with|copied|cloned|clone|xor|zip"
    "|map_err|is_ok|is_err|is_ok_and|is_err_and|ok|err|unwrap_err"
)

# ---- collections filled from another one: `extend` / `append`, `collect()`
# adapters that keep a subset of the same elements (or copy the collection)
_RS_KEPT = (
    r"(?:[ \t\r\n]{0,80}\.(?:clone\(\)|(?:filter|take_while|skip_while)\((?:[^()]|\([^()]{0,40}\)){0,120}\))){0,3}"
)
_RS_SOURCE = (
    r"(?:&[ \t]*+(?:mut[ \t]++)?)?"
    + _RS_COLLECTION
    + _RS_KEPT
    + r"(?:[ \t\r\n]{0,80}\.(?:iter|into_iter|iter_mut|drain\(\.\.|values|into_values)(?:\(\)|\)))?"
    + _RS_SAME
    + _RS_KEPT
)
_RS_EXTEND = re.compile(
    r"(?<![\w.])(?P<n>[a-z_]\w{0,63})[ \t\r\n]{0,80}\.(?:extend|extend_from_slice|append)\([ \t\r\n]{0,80}"
)
_RS_EXTEND_FROM = re.compile(_RS_SOURCE + r"[ \t\r\n]*+\)")
_RS_EXTEND_LITERAL = re.compile(
    r"(?:&[ \t]*+)?(?:vec![ \t]*+)?\[[ \t\r\n]*+" + _RS_PATH + r"(?P<t>[A-Z]\w{1,127})"
    r"(?=[ \t\r\n]*(?:[,;\]{(]|::[ \t]*(?:new\w{0,40}|default|from\w{0,40}|with_\w{1,40})[ \t]*\())"
)
# `.collect()` into a sequence: the turbofish, when written, is not a map or a `Result`
_RS_COLLECT = (
    r"[ \t\r\n]{0,80}\.collect(?:::<[ \t]*+(?:std::collections::)?(?:Vec|VecDeque|HashSet|BTreeSet)\b[^;=(){}]{0,80}?>)?"
    r"\(\)[ \t\r\n]*+;"
)
_RS_LET_COLLECT_HEAD = (
    r"\blet[ \t]+(?:mut[ \t]+)?(?P<name>[a-z_]\w{0,63})[ \t]*+"
    r"(?::[ \t]*+(?:std::collections::)?(?:Vec|VecDeque|HashSet|BTreeSet)<[ \t]*+_[ \t]*+>[ \t]*+)?=[ \t\r\n]*+"
)
_RS_LET_COLLECT = re.compile(_RS_LET_COLLECT_HEAD + _RS_SOURCE + _RS_COLLECT)
# `(0..n).map(|i| Pump::new(i)).collect()`: the closure is one constructor, so that is what is collected
_RS_LET_COLLECT_MAP = re.compile(
    _RS_LET_COLLECT_HEAD + r"[^;{}=|]{0,160}?\.map(?P<paren>\()[ \t\r\n]*+(?:move[ \t]+)?\|[^|;{}]{0,80}\|[ \t\r\n]*+"
)
_RS_COLLECT_END = re.compile(_RS_COLLECT)

_RS_PUT = re.compile(
    r"(?<![\w.])(?P<n>[a-z_]\w{0,63})[ \t\r\n]{0,80}\.(?P<how>push|push_back|push_front|insert)\([ \t\r\n]{0,80}"
)
_RS_KEY = re.compile(r"[^,;()]{0,80}(?:\([^()]{0,40}\)[^,;()]{0,80}){0,3},[ \t\r\n]{0,80}")
# the value put in: `T`, `T::new(..)`, `T {..}`, `T(..)` (only modules before `T`, so no enum variant), or a name
_RS_VALUE = re.compile(
    r"&?[ \t]*+(?:mut[ \t]+)?(?:(?:[a-z_]\w{0,63}::){0,6}(?P<t>[A-Z]\w{1,127})"
    r"(?:(?:::[ \t]*(?P<f>\w{1,64}))?[ \t]*(?P<open>[{(]))?|(?P<v>[a-z_]\w{0,63}))"
)
_RS_NAME = re.compile(r"\b[a-z_]\w{0,63}\b")
# an associated function that returns its own type, by Rust convention
_RS_CTOR_FN = re.compile(r"\A(?:new|default|create|from|new_\w+|with_\w+|from_\w+)\Z")
_RS_TAILS = re.compile(r"[ \t\r\n]*+(?:\?[ \t\r\n]*+)?(?:\.(?:unwrap|expect)[ \t]*+\([^;]{0,200}\)[ \t\r\n]*+)?;")
# smart pointers that deref to their argument: methods of `T` are callable on them
_RS_DEREF_WRAPPERS = frozenset({"Box", "Rc", "Arc"})
_RS_STRUCT_OPEN = re.compile(r"\bstruct[ \t]+[A-Za-z_]\w{0,127}[^;{]{0,400}\{")
# a name that is no struct of its own: a generic parameter of the header, a `type X =` alias, a `use .. as X`
_RS_HEADER_PARAM = re.compile(r"[<,][ \t\r\n]*+([A-Z]\w{0,127})")
_RS_ALIAS = re.compile(r"\b(?:type|as)[ \t]+([A-Z]\w{0,127})")
_RS_ENUM_OPEN = re.compile(r"\benum[ \t]+(?P<name>[A-Za-z_]\w{0,127})[^;{]{0,400}\{")
# a variant that holds values: `Start(Box<Pump>)`, `Pair(Pump, Motor)`, `Run { pump: Pump }`
_RS_VARIANT = re.compile(
    r"(?:^|[{,])[ \t\r\n]*(?:#\[[^\]]{0,200}\][ \t\r\n]*){0,4}(?P<v>[A-Z]\w{0,127})[ \t\r\n]{0,80}(?P<open>[({])"
)
# one value such a variant declares: `#[from] Pump`, `pub pump: Box<Pump>`
_RS_HELD = re.compile(
    r"[ \t\r\n]*+(?:#\[[^\]]{0,200}\][ \t\r\n]*+){0,4}(?:pub(?:\([^)]{0,40}\))?[ \t]+)?"
    r"(?:(?P<n>[a-z_]\w{0,63})[ \t]*+:(?!:)[ \t\r\n]*+)?" + _RS_TYPE + r"[ \t\r\n]*+\Z"
)
_RS_FN_BODY_OPEN = re.compile(r"\bfn[ \t]+\w{1,128}[^;{]{0,800}\{")
_RS_FIELD = re.compile(
    r"(?:^|[{,])[ \t\r\n]*(?:#\[[^\]]{0,200}\][ \t\r\n]*){0,4}(?:pub(?:\([^)]{0,40}\))?[ \t]+)?(?P<n>[a-z_]\w{0,63})[ \t]*+:[ \t]*+"
    + _RS_TYPE
    + r"[ \t\r\n]*(?=[,}])"
)


def _rs_leaf(m: re.Match[str]) -> str:
    """The type a written Rust type names: a `Box<T>` / `Rc<T>` / `Arc<T>` is `T`."""
    t, g = m.group("t"), m.group("g")
    if t in _RS_DEREF_WRAPPERS and g:
        inner = re.match(r"<[ \t]*(?:dyn[ \t]+)?" + _RS_PATH + r"([A-Z]\w{0,127})[ \t]*>", g)
        return inner.group(1) if inner else ""
    return t


_RS_GENERIC_BOUND = re.compile(
    r"(?:[<,]|where)[ \t\r\n]*+(?P<tp>[A-Z])[ \t]*+:[ \t]*+(?:'\w{1,32}[ \t]*+\+[ \t]*+)?"
    r"(?P<p>" + _RS_PATH + r")(?P<tr_>[A-Z]\w{1,127})"
)


def _rust_bounds(text: str) -> dict[str, str]:
    """Single-letter generic type params -> their first trait bound (`<F: Float>`, `where V: de::Visitor<'de>`).

    A foreign path prefix (`de::Visitor`, `io::Write`) is kept, so it never collides with a same-named repo
    struct and is guarded as external; bare/crate/self/super bounds resolve.
    """
    bounds: dict[str, str] = {}
    header_end = text.find("{")
    header = text[:header_end] if 0 < header_end < 2000 else text[:600]
    for m in _RS_GENERIC_BOUND.finditer(header):
        p = m.group("p")
        tr_ = m.group("tr_")
        if p and not p.startswith(("crate::", "self::", "super::")):
            bounds.setdefault(m.group("tp"), f"{p}{tr_}")
        else:
            bounds.setdefault(m.group("tp"), tr_)
    return bounds


def _rust_named(text: str) -> tuple[_Found, set[int]]:
    """name -> type for the parameters and `let`s that say it, and where the constructor `let`s start."""
    found: _Found = {}
    bounds = _rust_bounds(text)
    for m in _RS_PARAM.finditer(text):
        if m.group("n") != "self":
            leaf = _rs_leaf(m)
            leaf = bounds.get(leaf, leaf) if len(leaf) == 1 else leaf
            _note(found, m.group("n"), leaf or None)
    for m in _RS_PRIMITIVE.finditer(text):
        _note(found, m.group("n"), m.group("t"))
    for m in _RS_LET_TYPED.finditer(text):
        leaf = _rs_leaf(m)
        leaf = bounds.get(leaf, leaf) if len(leaf) == 1 else leaf
        _note(found, m.group("n"), leaf or None)
    typed_lets = set()
    for m in _RS_LET.finditer(text):
        if m.group("call") is not None:
            ok = bool(_RS_CTOR_FN.match(m.group("f"))) and _ends_statement(
                text, _close(text, m.start("call")), _RS_TAILS
            )
        else:
            ok = _ends_statement(text, _close(text, m.start("lit")), _RS_TAILS)
        _note(found, m.group("n"), m.group("t") if ok else None)
        typed_lets.add(m.start())
    return found, typed_lets


def _rs_written(m: re.Match[str] | None, bounds: dict[str, str]) -> str | None:
    """The class a matched type argument names; None for an unbounded single-letter parameter."""
    if not m:
        return None
    leaf = _rs_leaf(m)
    leaf = bounds.get(leaf, leaf) if len(leaf) == 1 else leaf
    return leaf if len(leaf) > 1 else None


def _rs_arguments(text: str, start: int) -> str:
    """The balanced `<..>` at `start`: `g` of `_RS_TYPE` stops at the `>` before the `,` of `Result<Vec<T>, E>`."""
    depth = 0
    for i in range(start, min(len(text), start + 240)):
        if text[i] == "<":
            depth += 1
        elif text[i] == ">" and text[i - 1] != "-":
            depth -= 1
            if not depth:
                return text[start : i + 1]
    return ""


def _note_wrapped(found: _Found, name: str, m: re.Match[str], bounds: dict[str, str]) -> None:
    """For a name written as an `Option` or a `Result`, note what it holds."""
    wrapper = m.group("t")
    if wrapper not in _RS_WRAPS or not m.group("g"):
        return
    g = _rs_arguments(m.string, m.start("g"))
    _note(found, name + "?", _rs_written(_RS_INNER.match(g), bounds))
    _note(found, name + "?[]", _rs_written(_RS_MANY.match(g), bounds))
    _note(found, name + "?{}", _rs_written(_RS_MAPPED.match(g), bounds))
    if wrapper == "Result":
        _note(found, name + "!", _rs_written(_RS_ERROR.search(g), bounds))


def _rust_value(text: str, pos: int, named: _Found) -> str | None:
    """The class of the argument starting at `pos`, when the text says it."""
    m = _RS_VALUE.match(text, pos)
    if not m:
        return None
    end = m.end()
    if m.group("open"):
        if m.group("f") and not _RS_CTOR_FN.match(m.group("f")):
            return None
        end = _close(text, m.start("open"))
    if end < 0 or not text[end : end + 40].lstrip().startswith(")"):
        return None  # something is applied to it, so the value put in is another
    if m.group("v"):
        return named.get(m.group("v"))
    cls = m.group("t")
    return None if cls in _RS_NOT_ELEMENTS or cls in _RS_DEREF_WRAPPERS else cls


def _rust_filled(text: str, empties: dict[str, str], elements: _Found, fields: _Found) -> _Found:
    """For collections that start empty (name -> mark): the class every readable `push` / `insert` / `extend` agrees on."""
    found: _Found = {}
    if not empties:
        return found
    named = _rust_named(text)[0]
    for m in _RS_PUT.finditer(text):
        name, pos = m.group("n"), m.end()
        mark = empties.get(name)
        if mark is None or (mark == "{}") != (m.group("how") == "insert"):
            continue
        if mark == "{}":
            key = _RS_KEY.match(text, pos)
            if not key:
                continue
            pos = key.end()
        if cls := _rust_value(text, pos, named):
            _note(found, name + mark, cls)
    for m in _RS_EXTEND.finditer(text):
        name, pos = m.group("n"), m.end()
        if empties.get(name) != "[]":
            continue
        if literal := _RS_EXTEND_LITERAL.match(text, pos):
            if literal.group("t") not in _RS_NOT_ELEMENTS:
                _note(found, name + "[]", literal.group("t"))
        elif source := _RS_EXTEND_FROM.match(text, pos):
            known = {**elements, **found}
            if hit := _rust_element(_rs_x(source), None, known, fields):
                _note(found, name + "[]", hit[1])
    return found


def _rust_collected(text: str, elements: _Found, fields: _Found) -> None:
    """Type the `let`s that `collect()` a typed collection, or a `map` to one constructor, in text order."""
    lets = [(m.start(), m.group("name"), m) for m in _RS_LET_COLLECT.finditer(text)]
    lets += [(m.start(), m.group("name"), m) for m in _RS_LET_COLLECT_MAP.finditer(text)]
    for _, name, m in sorted(lets, key=lambda item: item[0]):
        cls = None
        if m.re is _RS_LET_COLLECT:
            hit = _rust_element(_rs_x(m), None, elements, fields)
            cls = hit[1] if hit else None
        else:
            end = _close(text, m.start("paren"))
            if end > 0 and _RS_COLLECT_END.match(text, end):
                cls = _rust_value(text, m.end(), {})
        if cls:
            # `""` is the mark the untyped-`let` pass left for this same binding
            if elements.get(name + "[]") == "":
                del elements[name + "[]"]
            _note(elements, name + "[]", cls)


def _rust_elements(text: str, fields: _Found | None = None) -> _Found:
    """`xs[]` -> the class of `xs`'s elements, `m{}` -> of `m`'s map values, `o?` -> of what `Option` `o` holds."""
    found: _Found = {}
    bounds = _rust_bounds(text)
    for pattern, mark in ((_RS_ELEMENTS, "[]"), (_RS_MAP_VALUES, "{}")):
        for m in pattern.finditer(text):
            leaf = _rs_leaf(m)
            leaf = bounds.get(leaf, leaf) if len(leaf) == 1 else leaf
            _note(found, m.group("n") + mark, leaf if len(leaf) > 1 else None)
            if mark == "[]":
                _note_wrapped(found, m.group("n") + mark, m, bounds)
    for pattern in (_RS_PARAM, _RS_LET_TYPED):
        for m in pattern.finditer(text):
            _note_wrapped(found, m.group("n"), m, bounds)
    empties: dict[str, str] = {}
    for m in _RS_LET_ANY.finditer(text):
        name = m.group("n")
        literal = _RS_LET_LITERAL.match(text, m.start())
        if literal and literal.group("t") not in _RS_NOT_ELEMENTS:
            _note(found, name + "[]", literal.group("t"))
        elif empty := _RS_LET_EMPTY.match(text, m.start()):
            mark = "{}" if (empty.group("c") or "").endswith("Map") else "[]"
            if written := empty.group("g"):
                leaf = written.rsplit(",", 1)[-1].strip().rsplit("::", 1)[-1]
                leaf = bounds.get(leaf, leaf)
                _note(found, name + mark, leaf if len(leaf) > 1 and leaf.isidentifier() else None)
            else:
                empties[name] = mark
        else:  # rebound to something whose elements the scan does not read
            found[name + "[]"] = found[name + "{}"] = found[name + "[]?"] = ""
            # an `Option` rebound to its own value (`let p = p.unwrap();`) is still that `Option` above it
            unwrapped = _RS_LET_UNWRAP.match(text, m.start())
            if not unwrapped:
                found[name + "?"] = found[name + "!"] = found[name + "?[]"] = found[name + "?{}"] = ""
            elif many := _rust_inner(unwrapped.group("x"), found, fields or {}, "?[]"):
                if found[name + "[]"] == "":
                    del found[name + "[]"]
                _note(found, name + "[]", many)
    for key, cls in _rust_filled(text, empties, found, fields or {}).items():
        _note(found, key, cls)
    _rust_collected(text, found, fields or {})
    _rust_unwrapped_collections(text, found, fields or {})
    return found


def _rust_unwrapped_collections(text: str, elements: _Found, fields: _Found) -> None:
    """`Some(xs)` / `Ok(xs)` bound out of an `Option` / `Result` of a collection: `xs[]` is its element."""
    for held, mark in (("?[]", "[]"), ("?{}", "{}")):
        for m in _RS_LET_SOME.finditer(text):
            of = _RS_SOME_OF_MAYBE.match(text, m.end())
            if of and m.group("w") != "Err" and (cls := _rust_inner(of.group("x"), elements, fields, held)):
                _note(elements, m.group("n") + mark, cls)
        for m in _RS_MATCH_MAYBE.finditer(text):
            end = _close(text, m.end() - 1)
            cls = _rust_inner(m.group("x"), elements, fields, held)
            if cls and end > 0:
                for arm in _RS_ARM_SOME.finditer(text, m.end(), end):
                    if arm.group("w") != "Err":
                        _note(elements, arm.group("n") + mark, cls)


def _rust_inner(x: str, elements: _Found, fields: _Found, mark: str = "?") -> str | None:
    """What the `Option` / `Result` written `x` holds, under `mark` (see `_RS_WRAPS`)."""
    table, name = (fields, x[5:]) if x.startswith("self.") else (elements, x)
    return table.get(name + mark) or None


def _rs_x(m: re.Match[str]) -> str:
    """The collection a `_RS_COLLECTION` match walks: `xs?` when it is the one inside `Option` `xs`."""
    return m.group("x") + ("?" if m.group("open") else "")


def _rust_element(
    x: str, iterator: str | None, elements: _Found, fields: _Found, flat: str | None = None
) -> tuple[str, str] | None:
    """(receiver name, class) for one element of the collection written `x` and walked by `iterator`, then `flat`."""
    table, name = (fields, x[5:]) if x.startswith("self.") else (elements, x)
    # `.values()` walks a map's values; `.iter()` of a map gives pairs; an index or `get` reads either
    marks = ("[]", "{}") if iterator is None else ("{}",) if "values" in iterator else ("[]",)
    if flat:
        marks = ("?[]", "[]?")
    for mark in marks:
        if cls := table.get(name + mark):
            return x + mark, cls
    return None


# #11127: a literal whose type is written in it. An unsuffixed number's is not (`{integer}`), so it is left out
_RS_LITERAL_END = re.compile(
    r"(?<![\w.'])(?:"
    r"(?:0x[0-9a-fA-F_]{1,32}+(?P<hex>u8|u16|u32|u64|u128|usize|i8|i16|i32|i64|i128|isize)"
    r"|(?:0[ob])?+[0-9][0-9_]{0,32}+(?:\.[0-9][0-9_]{0,32}+)?+(?:[eE][+-]?[0-9]{1,4}+)?+_?+"
    r"(?P<num>u8|u16|u32|u64|u128|usize|i8|i16|i32|i64|i128|isize|f32|f64))"
    r"|(?P<bool>true|false))\Z"
)


def _rust_literal_type(m: re.Match[str]) -> str:
    if suffix := m.group("hex") or m.group("num"):
        return suffix
    return "bool"


def rust_receiver(text: str, pos: int, typing_text: str, fields: _Found | None = None) -> str | None:
    """A name for the Rust receiver that is an expression, before the method name at `pos`, or None.

    `(*p).f(` / `(&p).f(` is `p`; `"s".f(` is `str`; `1u32.f(` and `(true).f(` are their primitive type; `xs[i].f(` and `xs.first().unwrap().f(` are `xs[]`, only
    when the elements of `xs` (or of the field `self.xs`, from `fields`) are typed.
    """
    j = pos
    while j > 0 and text[j - 1] in " \t\r\n" and pos - j < 80:
        j -= 1
    if j < 2 or text[j - 1] != ".":
        return None
    j -= 1
    while j > 0 and text[j - 1] in " \t\r\n" and pos - j < 160:
        j -= 1
    if access := _RS_ACCESS_END.search(text, max(0, j - 240), j):
        hit = _rust_element(
            _rs_x(access), access.group("it"), _rust_elements(typing_text, fields), fields or {}, access.group("flat")
        )
        return hit[0] if hit else None
    if unwrapped := _RS_UNWRAP_END.search(text, max(0, j - 240), j):
        x = unwrapped.group("x")
        return x + "?" if _rust_inner(x, _rust_elements(typing_text, fields), fields or {}) else None
    if failed := _RS_UNWRAP_ERR_END.search(text, max(0, j - 240), j):
        x = failed.group("x")
        return x + "!" if _rust_inner(x, _rust_elements(typing_text, fields), fields or {}, "!") else None
    closer = text[j - 1] if j > 0 else ""
    if closer == '"':
        start = text.rfind('"', max(0, j - 400), j - 1)
        k = start
        while k > 0 and (text[k - 1].isalnum() or text[k - 1] == "_") and start - k < 4:
            k -= 1
        return "str" if start >= 0 and text[k:start] in ("", "r") else None  # `b"..."` is bytes, not `str`
    if literal := _RS_LITERAL_END.search(text, max(0, j - 48), j):
        return _rust_literal_type(literal)
    if closer not in (")", "]"):
        return None
    opener = "(" if closer == ")" else "["
    depth = 0
    for p in range(j - 1, max(0, j - 200) - 1, -1):
        depth += (text[p] == closer) - (text[p] == opener)
        if depth == 0:
            break
    else:
        return None
    inner = text[p + 1 : j - 1]
    head = text[max(0, p - 80) : p]
    if closer == ")" and (literal := _RS_LITERAL_END.search(inner.strip(" \t\r\n-"))) and literal.start() == 0:
        before = head.rstrip()
        if not (before and (before[-1].isalnum() or before[-1] in "_)]!?>")):
            return _rust_literal_type(literal)  # `(1u32).f(`, not a call's argument `g(1u32).f(`
    if closer == "]":
        if ".." in inner:
            return None  # a range index is a slice, not an element
        m = re.search(_RS_COLLECTION + r"\Z", head)
        hit = _rust_element(_rs_x(m), None, _rust_elements(typing_text, fields), fields or {}) if m else None
        return hit[0] if hit else None
    before = head.rstrip()
    if before.endswith((")", "]", "!", "?")) or (before.endswith(">") and not before.endswith("=>")):
        return None
    if before and (before[-1].isalnum() or before[-1] == "_") and not before.endswith("return"):
        return None  # a call's argument list, not a parenthesised receiver
    m = re.fullmatch(
        r"[ \t]*+(?:(?:&[ \t]*+(?:mut[ \t]++)?|\*)[ \t]*+){1,4}+([a-z_]\w{0,63}+(?:\.[a-z_]\w{0,63}+){0,2})[ \t]*+",
        inner,
    )
    if not m or (m.group(1) == "self" and inner.count("*") > 1):
        return None  # `(**self)` in `impl .. for &mut T` is the `T` behind it, not the impl's own type
    return m.group(1)


def _rust_declared(text: str, fields: _Found | None = None) -> _Found:
    found, typed_lets = _rust_named(text)
    elements = _rust_elements(text, fields)
    for m in _RS_LET_ANY.finditer(text):
        if m.start() not in typed_lets and not _RS_LET_TYPED.match(text, m.start()):
            access = _RS_LET_ACCESS.match(text, m.start())
            hit = None
            if access:
                hit = _rust_element(_rs_x(access), access.group("it"), elements, fields or {}, access.group("flat"))
            unwrapped = None if hit else _RS_LET_UNWRAP.match(text, m.start())
            inner = _rust_inner(unwrapped.group("x"), elements, fields or {}) if unwrapped else None
            if unwrapped and inner and unwrapped.group("x") == m.group("n"):
                _rebind(text[: m.start()] + text[unwrapped.end() :], found, m.group("n"), inner)
            else:
                _note(found, m.group("n"), hit[1] if hit else inner)
    _rust_some(text, found, elements, fields or {})
    # a name a parameter or `let` also binds is shadowed somewhere: the scan is not scope-aware, so no element type
    shadowed = frozenset(found)
    # (where a binding's pattern starts, name) -> the element type it takes from the collection it walks
    from_for: dict[tuple[int, str], str] = {}
    from_closure: dict[tuple[int, str], str] = {}
    for pattern, out in ((_RS_ELEMENT_FOR, from_for), (_RS_ELEMENT_CLOSURE, from_closure)):
        for m in pattern.finditer(text):
            name = m.group("second") if m.group("en") else m.group("one")
            x, walked = _rs_x(m), m.group("it") or "iter"
            if m.group("second") and not m.group("en") and "values" not in walked:
                name, walked = m.group("second"), "values"  # `(k, v)` over a map: `v` is one of its values
            hit = _rust_element(x, walked, elements, fields or {}, m.group("flat"))
            if name and hit:
                at = m.start("p") if pattern is _RS_ELEMENT_FOR else m.end("bar")
                out[(at, name)] = hit[1]
    for pattern, mark in ((_RS_MAYBE_CLOSURE, "?"), (_RS_ERR_CLOSURE, "!")):
        for m in pattern.finditer(text):
            if cls := _rust_inner(m.group("x"), elements, fields or {}, mark):
                from_closure[(m.end("bar"), m.group("one"))] = cls
    for m in _RS_FOR.finditer(text):
        for n in _RS_NAME.findall(m.group("p")):
            _note(found, n, None if n in shadowed else from_for.get((m.start("p"), n)))
    for m in _RS_CLOSURE.finditer(text):
        for part in m.group("p").split(","):
            name = _RS_NAME.search(part)
            if name and ":" not in part:
                n = name.group(0)
                _note(found, n, None if n in shadowed else from_closure.get((m.start("p"), n)))
            elif typed := _RS_PARAM.search(part.strip()):
                _note(found, typed.group("n"), _rs_leaf(typed) or None)
    return found


def _rebind(text: str, found: _Found, name: str, cls: str) -> None:
    """`name`, an `Option` or a `Result`, is bound again to the value inside it: take that class if no `Option` method is used."""
    if found.get(name) in _RS_WRAPS and not re.search(
        r"(?<![\w.])" + name + r"[ \t\r\n]{0,80}\.(?:" + _RS_OPTION_ONLY + r")\(", text
    ):
        found[name] = cls
    else:
        _note(found, name, cls)


def _rust_some(text: str, found: _Found, elements: _Found, fields: _Found) -> None:
    """Note the names `Some(x)` / `Ok(x)` / `Err(e)` / `Enum::Variant(x)` patterns bind to a known class.

    `x` is one element of a typed collection, what a typed `Option` / `Result` holds, or a variant's payload.
    A name one such pattern types takes its other such bindings into account (the scan is not scope-aware);
    a name none of them types is left as it was.
    """
    bindings: dict[int, tuple[str, str | None]] = {}
    own: set[str] = set()  # `Some(p) = p`: the `Option` bound again under its own name
    for m in _RS_LET_SOME.finditer(text):
        cls = None
        if of := _RS_SOME_OF.match(text, m.end()):
            hit = _rust_element(_rs_x(of), of.group("it"), elements, fields, of.group("flat"))
            cls = hit[1] if hit else None
        elif of := _RS_SOME_OF_MAYBE.match(text, m.end()):
            cls = _rust_inner(of.group("x"), elements, fields, "!" if m.group("w") == "Err" else "?")
            if of.group("x") == m.group("n"):
                own.add(m.group("n"))
        bindings[m.start("n")] = (m.group("n"), cls)
    arms = {m.start("n"): (m.group("n"), m.start(), m.group("w")) for m in _RS_ARM_SOME.finditer(text)}
    for at, (name, _, _) in arms.items():
        bindings[at] = (name, None)
    for pattern in (_RS_LET_VARIANT, _RS_ARM_VARIANT):
        for m in pattern.finditer(text):
            for at, name, cls in _rs_variant_bindings(m, fields):
                bindings[at] = (name, cls)
    # (the match, what its `Some` / `Ok` arms bind, what its `Err` arm binds)
    matches: list[tuple[re.Match[str], str | None, str | None]] = []
    for m in _RS_MATCH_OF.finditer(text):
        hit = _rust_element(_rs_x(m), m.group("it"), elements, fields, m.group("flat"))
        matches.append((m, hit[1] if hit else None, None))
    for m in _RS_MATCH_MAYBE.finditer(text):
        held = _rust_inner(m.group("x"), elements, fields)
        matches.append((m, held, _rust_inner(m.group("x"), elements, fields, "!")))
    for m, held, error in matches:
        end = _close(text, m.end() - 1)
        if end < 0:
            continue
        for at, (name, start, word) in arms.items():
            cls = error if word == "Err" else held
            inside = m.end() <= start < end
            if (
                cls and inside and text.count("{", m.end(), start) == text.count("}", m.end(), start)
            ):  # not a nested one
                bindings[at] = (name, cls)
                if m.group("x") == name:
                    own.add(name)
    typed = {name for name, cls in bindings.values() if cls}
    for name, cls in bindings.values():
        if name in typed and cls and name in own:
            _rebind(text, found, name, cls)
        elif name in typed:
            _note(found, name, cls)


def _rust_fields(code: str) -> _Found:
    found: _Found = {}
    text = _blank_bodies(code, _RS_FN_BODY_OPEN)
    closes = _brace_closes(text)
    for m in _RS_STRUCT_OPEN.finditer(text):
        start = m.end() - 1
        end = closes.get(start, -1)
        if end < 0:
            continue
        body = text[start:end]
        depth_ok = _depth_one_spans(body)
        for f in _RS_FIELD.finditer(body):
            if depth_ok(f.start("n")):
                _note(found, f.group("n"), _rs_leaf(f) or None)
                _note_wrapped(found, f.group("n"), f, {})
        for pattern, mark in ((_RS_ELEMENTS, "[]"), (_RS_MAP_VALUES, "{}")):
            for f in pattern.finditer(body):
                if depth_ok(f.start("n")):
                    leaf = _rs_leaf(f)
                    _note(found, f.group("n") + mark, leaf if len(leaf) > 1 else None)
                    if mark == "[]":
                        _note_wrapped(found, f.group("n") + mark, f, {})
    for m in _RS_ENUM_OPEN.finditer(text):
        start = m.end() - 1
        end = closes.get(start, -1)
        if end < 0:
            continue
        body = text[start:end]
        depth_ok = _depth_one_spans(body)
        for v in _RS_VARIANT.finditer(body):
            if depth_ok(v.start("v")):
                for slot, cls in _rs_variant_values(body, v.start("open")):
                    # `::V` answers a `Self::V` pattern, and is None when two enums of the file disagree
                    for enum in (m.group("name"), ""):
                        _note(found, enum + "::" + v.group("v") + "." + slot, cls)
    return found


def rust_struct_field_types(code: str) -> dict[str, dict[str, str]]:
    """#11127: struct name -> field -> declared type, for `db.users.save()` through a typed struct field.

    A generic or aliased type names no struct, and a name two structs of the file share keeps no fields.
    """
    text = _blank_bodies(code, _RS_FN_BODY_OPEN)
    closes, aliases = _brace_closes(text), set(_RS_ALIAS.findall(text))
    found: dict[str, dict[str, str]] = {}
    for m in _RS_STRUCT_OPEN.finditer(text):
        end = closes.get(m.end() - 1, -1)
        if end < 0:
            continue
        body = text[m.end() - 1 : end]
        depth_ok = _depth_one_spans(body)
        skip = aliases.union(_RS_HEADER_PARAM.findall(m.group()))
        name = m.group()[len("struct") :].split(None, 1)[0].split("<")[0].split("(")[0].rstrip("{")
        fields = {
            f.group("n"): leaf
            for f in _RS_FIELD.finditer(body)
            if depth_ok(f.start("n")) and (leaf := _rs_leaf(f)) and leaf not in skip
        }
        found[name] = {} if name in found else fields
    return found


def _rs_variant_values(body: str, opened: int) -> Iterator[tuple[str, str | None]]:
    """(position or field name, class) for each value the variant whose `(` / `{` is at `opened` holds."""
    depth, at, position = 0, opened + 1, 0
    for k in range(opened, len(body)):
        ch = body[k]
        if ch in "{([<":
            depth += 1
        elif ch in "})]>" and body[k - 1 : k + 1] != "->":
            depth -= 1
        if depth and not (depth == 1 and ch == ","):
            continue
        if held := _RS_HELD.match(body[at:k]):
            yield held.group("n") or str(position), _rs_written(held, {})
        if not depth:
            return
        at, position = k + 1, position + 1


def _rs_variant_bindings(m: re.Match[str], fields: _Found) -> Iterator[tuple[int, str, str | None]]:
    """(where it starts, name, class) for each name the variant pattern `m` binds."""
    enum = "" if m.group("e") == "Self" else m.group("e")
    part = "tup" if m.group("tup") is not None else "rec"
    at = m.start(part)
    for position, item in enumerate(m.group(part).split(",")):
        if item.strip() == "..":
            return  # what follows it in a tuple pattern counts from the end
        bound = _RS_ITEM.match(item)
        if bound and bound.group("n") != "_" and (part == "rec" or not bound.group("f")):
            slot = str(position) if part == "tup" else bound.group("f") or bound.group("n")
            yield at + bound.start("n"), bound.group("n"), fields.get(enum + "::" + m.group("v") + "." + slot)
        at += len(item) + 1


def _depth_one_spans(body: str) -> Callable[[int], bool]:
    """For a `{..}` body: a predicate telling whether an offset sits directly inside the outer braces."""
    depth_at = [0] * (len(body) + 1)
    depth = 0
    for k, ch in enumerate(body):
        if ch in "{([<":
            depth += 1
        elif ch in "})]>":
            depth -= 1
        depth_at[k + 1] = depth
    return lambda i: depth_at[i] == 1


# ------------------------------------------------------------------------------ Go
_GO_IDENT = r"[A-Za-z_]\w{0,127}"
# a written Go type: `*pkg.T`, `T[int]`; `q` the package qualifier, `t` the type name
_GO_TYPE = r"\*?[ \t]*(?:(?P<q>[a-z_]\w{0,63})\.)?(?P<t>" + _GO_IDENT + r")(?:\[[^\]\n]{0,120}\])?"
_GO_TYPE_RE = re.compile(r"[ \t]*" + _GO_TYPE + r"[ \t]*\Z")
_GO_FUNC_PARAMS = re.compile(
    r"\bfunc\b[ \t]*+(?:\([^()]{0,300}\)[ \t]*+)?(?:" + _GO_IDENT + r"+[ \t]*+)?(?:\[[^\]]{0,200}\][ \t]*+)?\("
)
_GO_VAR = re.compile(
    r"\bvar[ \t]+(?P<n>" + _GO_IDENT + r"(?:[ \t]*,[ \t]*" + _GO_IDENT + r"){0,8})[ \t]+(?P<rest>[^\n;]{1,300})"
)
_GO_SHORT = re.compile(
    r"(?P<n>" + _GO_IDENT + r"(?:[ \t]*,[ \t]*" + _GO_IDENT + r"){0,8})[ \t]*:=[ \t]*(?P<rest>[^\n;]{0,300})"
)
# the right-hand side of a binding that constructs a named type: `&T{`, `T{`, `new(T)`
_GO_CTOR = re.compile(
    r"(?:&[ \t]*)?(?:(?P<q>[a-z_]\w{0,63})\.)?(?P<t>" + _GO_IDENT + r")(?:\[[^\]\n]{0,120}\])?[ \t]*(?P<lit>\{)"
    r"|new\([ \t]*\*?(?:(?P<nq>[a-z_]\w{0,63})\.)?(?P<nt>" + _GO_IDENT + r")[ \t]*\)"
)
_GO_TAILS = re.compile(r"[ \t]*+(?:$|;|\)|,|//)", re.M)
_GO_STRUCT_OPEN = re.compile(r"\btype[ \t]+" + _GO_IDENT + r"(?:\[[^\]]{0,200}\])?[ \t]+struct[ \t]*\{")
_GO_FIELD = re.compile(
    r"[ \t]*(?P<n>" + _GO_IDENT + r"(?:[ \t]*,[ \t]*" + _GO_IDENT + r"){0,8})[ \t]+(?P<t>[^`;\n\"]{1,200}?)[ \t]*"
    r"(?:`[^`\n]{0,400}`|\"[^\"\n]{0,400}\")?[ \t;]*\Z"
)
_GO_KEYWORDS = frozenset({"func", "map", "chan", "interface", "struct", "range", "go", "select"})


def _go_type_name(written: str) -> str | None:
    """`*pkg.T` -> `pkg.T`, `T` -> `T`; None for a slice, map, channel, function or interface type."""
    m = _GO_TYPE_RE.match(written)
    if m is None or m.group("t") in _GO_KEYWORDS:
        return None
    return f"{m.group('q')}.{m.group('t')}" if m.group("q") else m.group("t")


def _go_params(params: str) -> list[tuple[str, str | None]]:
    """`a, b *T, c pkg.U` -> [(a, T), (b, T), (c, pkg.U)]: a name with no type takes the next one's."""
    items: list[str] = []
    depth = 0
    cur: list[str] = []
    for ch in params:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            items.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    items.append("".join(cur))
    out: list[tuple[str, str | None]] = []
    pending: list[str] = []
    for item in (i.strip() for i in items):
        if not item:
            continue
        parts = item.split(None, 1)
        if len(parts) == 1:
            pending.append(parts[0])
            continue
        typ = _go_type_name(parts[1])
        out.extend((n, typ) for n in (*pending, parts[0]))
        pending = []
    return out


def _go_declared(text: str) -> _Found:
    found: _Found = {}
    for m in _GO_FUNC_PARAMS.finditer(text):
        end = _close(text, m.end() - 1)
        if end < 0:
            continue
        for n, typ in _go_params(text[m.end() : end - 1]):
            if re.fullmatch(_GO_IDENT, n):
                _note(found, n, typ)
    for m in _GO_VAR.finditer(text):
        names = [n.strip() for n in m.group("n").split(",")]
        rest = m.group("rest")
        if "=" in rest:
            typ_part, rhs = rest.split("=", 1)
            typ = _go_type_name(typ_part) if typ_part.strip() else _go_rhs_type(rhs)
        else:
            typ = _go_type_name(rest)
        for n in names:
            _note(found, n, typ if len(names) == 1 or "=" not in rest else None)
    for m in _GO_SHORT.finditer(text):
        names = [n.strip() for n in m.group("n").split(",")]
        typ = _go_rhs_type(m.group("rest")) if len(names) == 1 else None
        for n in names:
            if n != "_":
                _note(found, n, typ)
    return found


def _go_rhs_type(rhs: str) -> str | None:
    """The type an initializer constructs (`&T{..}`, `T{}`, `new(T)`), when it is the whole initializer."""
    m = _GO_CTOR.match(rhs.lstrip())
    if m is None:
        return None
    body = rhs.lstrip()
    if m.group("lit") is not None:
        end = _close(body, m.start("lit"))
        if end < 0 or not _GO_TAILS.match(body, end):
            return None
        q, t = m.group("q"), m.group("t")
    else:
        if not _GO_TAILS.match(body, m.end()):
            return None
        q, t = m.group("nq"), m.group("nt")
    if t in _GO_KEYWORDS:
        return None
    return f"{q}.{t}" if q else t


def _go_fields(code: str) -> _Found:
    found: _Found = {}
    closes = _brace_closes(code)
    for m in _GO_STRUCT_OPEN.finditer(code):
        start = m.end() - 1
        end = closes.get(start, -1)
        if end < 0:
            continue
        for line in code[start + 1 : end - 1].split("\n"):
            f = _GO_FIELD.match(line)
            if f is None:
                continue  # blank, an embedded type, or a nested struct's line
            for n in f.group("n").split(","):
                _note(found, n.strip(), _go_type_name(f.group("t")))
    return found


def go_struct_field_types(code: str) -> dict[str, dict[str, str]]:
    """#11127: struct name -> field -> written type (`T`, `pkg.T`), for the structs `code` declares; a nested
    anonymous struct's lines are not the outer struct's fields, and a name declared twice is left out."""
    out: dict[str, dict[str, str]] = {}
    repeated: set[str] = set()
    closes = _brace_closes(code)
    for m in _GO_STRUCT_OPEN.finditer(code):
        start = m.end() - 1
        end = closes.get(start, -1)
        if end < 0:
            continue
        name = m.group(0).split()[1].partition("[")[0]
        if name in out:
            repeated.add(name)
        fields = out[name] = {}
        depth = 0
        for line in code[start + 1 : end - 1].split("\n"):
            inside, depth = depth, depth + line.count("{") - line.count("}")
            f = _GO_FIELD.match(line) if not inside else None
            if f is not None and (typ := _go_type_name(f.group("t"))):
                fields.update({n.strip(): typ for n in f.group("n").split(",")})
            elif not inside and (typ := _go_type_name(line.strip())) and "." not in typ:
                fields["*" + typ] = typ  # embedded: its fields are promoted to this struct
    return {n: f for n, f in out.items() if f and n not in repeated}


# ------------------------------------------------------------------------------ TypeScript / JavaScript
_TS_IDENT = r"[A-Za-z_$][\w$]{0,127}"
# a written type: `ns.T<..>`, optionally `| undefined | null`; group `t` is the leaf
_TS_TYPE = (
    r"(?:" + _TS_IDENT + r"\.){0,4}(?P<t>[A-Z][\w$]{0,127})(?:<[^;=(){}]{0,200}?>)?"
    r"(?:[ \t]*\|[ \t]*(?:undefined|null))*"
)
# a parameter starts after `(` or `,` or at a line's start, blanks between (`_ts_params` checks that lead: a
# leading `[ \t\r\n]*` in the pattern rescanned a long blank run from every line start, quadratically)
_TS_PARAM = re.compile(
    r"(?<![\w$.#])(?:(?:private|public|protected|readonly|override)[ \t]+){0,3}"
    r"(?P<n>" + _TS_IDENT + r")[ \t]*+[?!]?[ \t]*+:[ \t]*+" + _TS_TYPE + r"[ \t\r\n]*+(?=[,)=])"
)
_TS_BLANKS = " \t\r\n"


def _ts_params(text: str) -> Iterator[re.Match[str]]:
    """`_TS_PARAM` matches whose lead (the text back to the last non-blank) is `(`, `,` or a line start."""
    for m in _TS_PARAM.finditer(text):
        j = m.start() - 1
        while j >= 0 and text[j] in _TS_BLANKS:
            j -= 1
        if j < 0 or text[j] in "(," or "\n" in text[j + 1 : m.start()]:
            yield m


_TS_DECL_TYPED = re.compile(
    r"\b(?:let|const|var)[ \t]++(?P<n>" + _TS_IDENT + r")[ \t]*+(?:![ \t]*+)?:[ \t]*+" + _TS_TYPE + r"[ \t]*(?=[=;\n])"
)
_TS_NEW = re.compile(
    r"(?:\b(?:let|const|var)[ \t]+|(?P<this>\bthis\.))?(?P<n>" + _TS_IDENT + r")[ \t]*(?::[^=;\n]{1,200})?=[ \t]*"
    r"new[ \t]+(?:" + _TS_IDENT + r"\.){0,4}(?P<t>[A-Z][\w$]{0,127})[ \t]*(?:<[^;=(){}]{0,200}?>)?[ \t]*(?P<call>\()"
)
_TS_DECL_ANY = re.compile(r"\b(?:let|const|var)[ \t]+(?P<n>" + _TS_IDENT + r")[ \t]*(?=[=;\n])")
# #3641: possessive blanks (linear); the second branch is the one match a shorter run after the keyword could add
_TS_FOR = re.compile(
    r"\bfor[ \t]*+\([ \t]*+(?:let|const|var)(?:[ \t]++|[ \t]+(?=[ \t]{2}(?:of|in)\b))(?P<p>[^;)]{1,200}?)[ \t]++(?:of|in)\b"
)
_TS_TAILS = re.compile(r"[ \t]*+(?:;|$|\)|,|\})", re.M)
_TS_CLASS_OPEN = re.compile(r"\bclass[ \t]+" + _TS_IDENT + r"[^{;]{0,400}\{")
# a member's declared type at class level: `private cfg: Config;`, `cfg?: Config = ...`
_TS_FIELD = re.compile(
    r"^[ \t]*+(?:(?:private|public|protected|readonly|static|declare|override|#)[ \t]*+){0,4}"
    r"(?P<n>#?" + _TS_IDENT + r")[ \t]*+(?:[?!][ \t]*+)?:[ \t]*+" + _TS_TYPE + r"[ \t]*(?=[;=\n])",
    re.M,
)
# #11127: a field declared as an array (`items: number[]`) holds the built-in Array
_TS_ARRAY_FIELD = re.compile(
    r"^[ \t]*+(?:(?:private|public|protected|readonly|static|declare|override|#)[ \t]*+){0,4}"
    r"(?P<n>#?" + _TS_IDENT + r")[ \t]*+(?:[?!][ \t]*+)?:[ \t]*+(?:readonly[ \t]++)?[\w$]{1,128}(?P<t>\[\])"
    r"[ \t]*(?=[;=\n])",
    re.M,
)
_TS_METHOD_OPEN = re.compile(r"\)[ \t\r\n]*(?::[^{;]{0,300})?\{|=>[ \t\r\n]*\{")


def _ts_declared(text: str) -> _Found:
    found: _Found = {}
    for m in _ts_params(text):
        _note(found, m.group("n"), m.group("t"))
    for m in _TS_DECL_TYPED.finditer(text):
        _note(found, m.group("n"), m.group("t"))
    newed = set()
    for m in _TS_NEW.finditer(text):
        if m.group("this"):
            continue
        ok = _ends_statement(text, _close(text, m.start("call")), _TS_TAILS)
        _note(found, m.group("n"), m.group("t") if ok else None)
        newed.add(m.start("n"))
    for m in _TS_DECL_ANY.finditer(text):
        if m.start("n") not in newed:
            _note(found, m.group("n"), None)
    for m in _TS_FOR.finditer(text):
        for n in re.findall(_TS_IDENT, m.group("p")):
            _note(found, n, None)
    return found


def _ts_field_matches(code: str) -> Iterator[re.Match[str]]:
    """Every match that types a class field (groups `n` and `t`)."""
    closes = _brace_closes(code)
    for m in _TS_CLASS_OPEN.finditer(code):
        start = m.end() - 1
        end = closes.get(start, -1)
        if end < 0:
            continue
        body = code[start + 1 : end - 1]
        members = _blank_bodies(body, _TS_METHOD_OPEN)
        yield from _TS_FIELD.finditer(members)
        yield from _TS_ARRAY_FIELD.finditer(members)
        for f in _TS_NEW.finditer(members):
            if not f.group("this") and _ends_statement(members, _close(members, f.start("call")), _TS_TAILS):
                yield f
        # constructor parameter properties (`constructor(private readonly cfg: Config)`) and `this.x = new T(..)`
        for f in _ts_params(body):
            if re.match(r"[ \t\r\n]*+(?:private|public|protected|readonly)\b", body[f.start() : f.start("n")]):
                yield f
        for f in _TS_NEW.finditer(body):
            if f.group("this") and _ends_statement(body, _close(body, f.start("call")), _TS_TAILS):
                yield f


def _ts_fields(code: str) -> _Found:
    found: _Found = {}
    for f in _ts_field_matches(code):
        _note(found, f.group("n"), _ts_field_type(f))
    return found


def _ts_field_type(f: re.Match[str]) -> str:
    return "Array" if f.group("t") == "[]" else f.group("t")


# the dotted prefix in front of a written type, read backwards from it: `net.` in `: net.Socket`
_TS_PREFIX = re.compile(r"(?<![\w$.])(" + _TS_IDENT + r")\.(?:" + _TS_IDENT + r"\.){0,3}$")


def js_field_namespaces(code: str) -> dict[str, str]:
    """Field name -> the namespace its class was written under (`private s: net.Socket` -> `net`), when every
    typing of the name in the file's classes agrees on it."""
    found: dict[str, set[str]] = {}
    for f in _ts_field_matches(code):
        at = f.start("t")
        m = _TS_PREFIX.search(f.string, max(0, at - 200), at)
        found.setdefault(f.group("n"), set()).add(m.group(1) if m else "")
    return {n: next(iter(q)) for n, q in found.items() if len(q) == 1 and "" not in q}


def ts_fields_and_namespaces(code: str) -> tuple[dict[str, str | None], dict[str, str]]:
    """Both `file_field_types('typescript', code)` and `js_field_namespaces(code)` in one `_ts_field_matches` pass."""
    fields: _Found = {}
    ns_found: dict[str, set[str]] = {}
    for f in _ts_field_matches(code):
        name = f.group("n")
        _note(fields, name, _ts_field_type(f))
        at = f.start("t")
        m = _TS_PREFIX.search(f.string, max(0, at - 200), at)
        ns_found.setdefault(name, set()).add(m.group(1) if m else "")
    return (
        fields,
        {n: next(iter(q)) for n, q in ns_found.items() if len(q) == 1 and "" not in q},
    )


# ------------------------------------------------------------------------------ C++
_CPP_IDENT = r"[A-Za-z_]\w{0,127}"
# Blank runs are possessive (`*+`) and an optional part owns the blanks before it: two adjacent
# backtracking blank runs (`[ \t]*(?:<..>)?[ \t]*`) split a long run every way, which is quadratic
# (#3772's linear-time test).
_CPP_SCOPE = (
    r"(?:(?:"
    + _CPP_IDENT
    + r")?[ \t]*+::[ \t]*+(?:template[ \t]++)?(?:"
    + _CPP_IDENT
    + r"(?:[ \t]*+<[^;(){}]{0,200}?>)?[ \t]*+::[ \t]*+){0,6})?"
)
# `const ns::T<..> *& name` followed by `;` `=` `,` `)` `(` `{`; group `t` the leaf, `g` its arguments, `n` the name
_CPP_DECL = re.compile(
    # a declaration starts at a word or `::`, so a blank never starts a (failing) scan of the blanks after it
    r"(?<![\w.:>])(?=[A-Za-z_:])"
    r"(?:(?:const|static|volatile|mutable|constexpr|thread_local|struct|class|typename)[ \t]++){0,4}"
    + _CPP_SCOPE
    + r"(?P<t>"
    + _CPP_IDENT
    + r")(?:[ \t]*+(?P<g><[^;(){}]{0,200}?>))?"
    r"(?P<m>[ \t\r\n]*+(?:const[ \t]++)?[*&]{1,2}[ \t\r\n]*+(?:const[ \t]++)?|[ \t\r\n]++)"
    r"(?P<n>" + _CPP_IDENT + r")[ \t]*+(?P<after>\[|[;=,)({]|:(?!:))"
)
_CPP_AUTO = re.compile(
    r"\bauto[ \t]*+[*&]{0,2}+[ \t]*+(?P<n>" + _CPP_IDENT + r")[ \t]*+(?:=[ \t]*(?P<rhs>[^;]{1,300})|[({])"
)
_CPP_RHS = re.compile(
    r"(?:new[ \t]+)?"
    + _CPP_SCOPE
    + r"(?:make_unique|make_shared)[ \t]*<[ \t]*"
    + _CPP_SCOPE
    + r"(?P<mt>"
    + _CPP_IDENT
    + r")[ \t]*>[ \t]*\("
    r"|(?:new[ \t]+)?" + _CPP_SCOPE + r"(?P<t>" + _CPP_IDENT + r")[ \t]*(?:<[^;(){}]{0,200}?>)?[ \t]*[({]"
)
# smart pointers whose `->` reaches their argument's methods
_CPP_POINTER_WRAPPERS = frozenset({"unique_ptr", "shared_ptr", "scoped_ptr", "intrusive_ptr", "Ref", "RefPtr"})
# words that stand where a declaration's type would but declare nothing
_CPP_NOT_TYPES = frozenset(
    {"return", "else", "new", "delete", "throw", "case", "goto", "co_return", "co_await", "co_yield",
     "sizeof", "alignof", "typedef", "using", "operator", "do", "not", "and", "or", "xor", "template",
     "namespace", "public", "private", "protected", "friend", "virtual", "explicit", "default", "if",
     "while", "for", "switch", "auto", "decltype", "static_cast", "const_cast", "reinterpret_cast",
     "dynamic_cast", "noexcept", "override", "final", "inline", "extern", "enum", "union", "void"}
)  # fmt: skip
# #3641: a match always ends at the first `{` (no item crosses `{` or `;`), so only whether one exists matters. The
# lookahead drops a `)` whose `{` is past `;` or further than 40 items can reach; an arrow item that reaches the `{`
# within its 200 is the final item, taken whole; only a longer one keeps the old backtracking. Was exponential.
_CPP_BODY_OPEN = re.compile(
    r"\)(?=[^{;]{0,8080}\{)(?:[ \t\r\n]|const|noexcept|override|final|volatile|&&?+"
    r"|->(?:[^{;]{0,200}+(?=\{)|(?=[^{;]{201})[^{;]{0,200})){0,40}\{"
)
_CPP_FOR_AUTO = re.compile(
    r"\bfor[ \t]*+\([ \t]*+(?:const[ \t]++)?auto[ \t]*+[*&]{0,2}+[ \t]*+(?P<n>" + _CPP_IDENT + r")[ \t]*+:(?!:)"
)
_CPP_CONST_AUTO = re.compile(r"\bconst[ \t]++auto[ \t]*+[*&]{0,2}+[ \t]*+(?P<n>" + _CPP_IDENT + r")\b")
_CPP_CONST_WORD = re.compile(r"\bconst\b")


def cpp_const_receivers(text: str, receivers: Iterable[str]) -> list[str]:
    """Return sorted receiver variable names declared `const` in a C++ function's header/body."""
    wanted = {r for r in receivers if r and "." not in r}
    if not wanted:
        return []
    const_names: set[str] = set()
    for m in _CPP_DECL.finditer(text):
        n = m.group("n")
        if n not in wanted:
            continue
        t = m.group("t")
        if t in _CPP_NOT_TYPES or n in _CPP_NOT_TYPES or t[0].isdigit():
            continue
        prefix = m.group(0)[: m.start("t") - m.start()]
        if _CPP_CONST_WORD.search(prefix) or _CPP_CONST_WORD.search(m.group("m")):
            const_names.add(n)
    for m in _CPP_CONST_AUTO.finditer(text):
        n = m.group("n")
        if n in wanted:
            const_names.add(n)
    return sorted(const_names)


_CPP_STD_NS = re.compile(r"\bstd[ \t]*::")


def _cpp_decl_type(m: re.Match[str]) -> str | None:
    """The class a declaration's object is (or points to); None for an array.

    Explicit `std::` namespace qualification is preserved (`std::string_view`, `std::string`) so the resolver
    does not confuse stdlib types with same-named repository classes (e.g. `fmt::string_view`).
    """
    if m.group("after") == "[":
        return None
    t, g = m.group("t"), m.group("g")
    if t in _CPP_POINTER_WRAPPERS and g:
        inner = re.match(r"<[ \t]*(?:const[ \t]+)?" + _CPP_SCOPE + r"(" + _CPP_IDENT + r")[ \t]*>", g)
        if not inner:
            return None
        inner_t = inner.group(1)
        if _CPP_STD_NS.search(g[: inner.start(1)]):
            return f"std::{inner_t}"
        return inner_t
    prefix = m.group(0)[: m.start("t") - m.start()]
    if _CPP_STD_NS.search(prefix):
        return f"std::{t}"
    return t


def _cpp_scan(text: str, found: _Found) -> None:
    for m in _CPP_DECL.finditer(text):
        t, n = m.group("t"), m.group("n")
        if t in _CPP_NOT_TYPES or n in _CPP_NOT_TYPES or t[0].isdigit():
            continue
        _note(found, n, _cpp_decl_type(m))


def _cpp_declared(text: str) -> _Found:
    found: _Found = {}
    _cpp_scan(text, found)
    for m in _CPP_AUTO.finditer(text):
        rhs = m.group("rhs")
        typ = None
        if rhs is not None:
            r = _CPP_RHS.match(rhs.strip())
            if r is not None:
                opener = r.end() - 1
                body = rhs.strip()
                end = _close(body, opener)
                if end > 0 and not body[end:].strip():
                    typ = r.group("mt") or r.group("t")
        _note(found, m.group("n"), typ if typ not in _CPP_NOT_TYPES else None)
    for m in _CPP_FOR_AUTO.finditer(text):
        _note(found, m.group("n"), None)
    return found


def _blank_parens(text: str) -> str:
    """`text` with every parenthesised list's contents blanked (newlines kept): a declaration's parameters."""
    if "(" not in text:
        return text
    chunks: list[str] = []
    last = 0
    depth = 0
    span_start = 0
    for m in _PAREN_RE.finditer(text):
        k = m.start()
        if text[k] == "(":
            if depth == 0:
                span_start = k + 1
            depth += 1
        elif depth > 0:
            depth -= 1
            if depth == 0:
                chunks.append(text[last:span_start])
                chunks.append(_NON_NL_RE.sub(_blank_non_nl, text[span_start:k]))
                last = k
    if depth > 0:
        chunks.append(text[last:span_start])
        chunks.append(_NON_NL_RE.sub(_blank_non_nl, text[span_start:]))
        last = len(text)
    if not chunks:
        return text
    chunks.append(text[last:])
    return "".join(chunks)


def _cpp_fields(code: str) -> _Found:
    found: _Found = {}
    _cpp_scan(_blank_parens(_blank_bodies(code, _CPP_BODY_OPEN)), found)
    return found


# ------------------------------------------------------------------------------ Zig
# #10126: a standard-library type is answered as the receiver's type (`std.Io.Group`). #11127: a repo receiver is
# answered only under its own two keys, for the two spellings the resolver can follow: a type named by a bare const
# (`ZIG_TYPE_PREFIX`, which the resolver looks up in the file's `@import` consts) and a type function's result
# (`ZIG_MADE_PREFIX`, `const IntBox = Box(i32);`). Every other receiver is left out and resolves as before.
ZIG_TYPE_PREFIX = "@zigtype:"
ZIG_MADE_PREFIX = "@zigmade:"
# #10711: the receiver's type is the file itself (a file-struct): its methods are the file's top-level functions
ZIG_FILE_PREFIX = "@zigfile:"
# a top-level (column 0) `const N = Box(` / `lib.Box(`: N is the type that PascalCase function builds
_ZIG_MADE = re.compile(
    r"(?m)^(?:pub[ \t]++)?const[ \t]++(?P<n>[A-Za-z_]\w{0,127})[ \t]*+=[ \t]*+"
    r"(?P<t>(?:[A-Za-z_]\w{0,127}\.){0,8}[A-Z]\w{0,127})(?=\()"
)
_ZIG_NAME = r"[A-Za-z_]\w{0,127}"
_ZIG_PATH = _ZIG_NAME + r"(?:\." + _ZIG_NAME + r"){0,8}"
# `name: ?*const T`; group `t` is the written type's path (absent for a type this cannot read, `[]T`, `struct {`)
_ZIG_ANNOTATED = re.compile(
    r"(?<![\w.@])(?P<n>" + _ZIG_NAME + r")[ \t]*+:[ \t\r\n]*+"
    r"(?:(?:\?|\*|const[ \t]++|volatile[ \t]++)[ \t]*+){0,6}+(?P<t>@This\(\)|" + _ZIG_PATH + r")?"
)
_ZIG_BOUND = re.compile(
    r"\b(?:const|var)[ \t]++(?P<n>" + _ZIG_NAME + r")[ \t\r\n]*+=[ \t\r\n]*+(?:try[ \t]++)?(?P<t>" + _ZIG_PATH + r")?"
)
_ZIG_CAPTURE = re.compile(r"\|[ \t]*+\*?(" + _ZIG_NAME + r")(?:[ \t]*+,[ \t]*+\*?(" + _ZIG_NAME + r"))?[ \t]*+\|")
# decl literals and constructors that return their own type
_ZIG_CTOR = re.compile(r"\.(?:(?:empty|init)(?=[ \t]*+;)|init\w{0,64}[ \t]*+(?=\())")
_ZIG_THIS = re.compile(r"\bconst[ \t]++(" + _ZIG_NAME + r")[ \t]*+=[ \t]*+@This\(\)")
# a column-0 one names the file's struct; an indented one names a nested struct
_ZIG_FILE_THIS = re.compile(r"(?m)^(?:pub[ \t]++)?const[ \t]++([A-Za-z_]\w{0,127})[ \t]*+=[ \t]*+@This\(\)[ \t]*+;")
_ZIG_FN_BODY_OPEN = re.compile(r"\bfn\b[^;{]{0,800}\{")
_ZIG_FIELD = re.compile(
    r"(?m)(?:^|[{,])[ \t]*+(?P<n>" + _ZIG_NAME + r")[ \t]*+:[ \t\r\n]*+"
    r"(?:(?:\?|\*|const[ \t]++)[ \t]*+){0,6}+(?P<t>" + _ZIG_PATH + r")?"
)


def _zig_constructed(text: str, m: re.Match[str]) -> str | None:
    """The type `const x = <path>...;` constructs: `T{..}`, `T.init..(..)`, `T(..).empty`; else None."""
    parts = (m.group("t") or "").split(".")
    # the last capitalised segment: `std.Io.Group` is `Group`, not `Io`
    cap = next((k for k in reversed(range(len(parts))) if parts[k][:1].isupper()), None)
    if cap is None:
        return None
    name = ".".join(parts[: cap + 1])
    i = m.start("t") + len(name)
    if text.startswith("(", i):
        i = _close(text, i, 1000)
    if i < 0:
        return None
    ctor = _ZIG_CTOR.match(text, i)
    if ctor:
        i = ctor.end()
    if text.startswith(("(", "{"), i):
        i = _close(text, i, 1000)
    elif not ctor:
        return None
    # the construction is the whole initializer: `T.init(a).pop()` is something else
    return name if i > 0 and text[i : i + 200].lstrip().startswith((";", "catch")) else None


def _zig_declared(text: str) -> _Found:
    found: _Found = {}
    for m in _ZIG_ANNOTATED.finditer(text):
        _note(found, m.group("n"), m.group("t"))
    for m in _ZIG_BOUND.finditer(text):
        _note(found, m.group("n"), _zig_constructed(text, m))
    for m in _ZIG_CAPTURE.finditer(text):
        for n in m.groups():
            if n:
                _note(found, n, None)
    return found


def _zig_std(path: str | None, aliases: dict[str, str]) -> str:
    """`path` spelled from the standard library (through a file alias), or ""."""
    head, dot, rest = (path or "").partition(".")
    full = f"{aliases[head]}{dot}{rest}" if head in aliases else path or ""
    # `std.meta.Child(T)` and friends name the caller's own type
    return full if full.startswith("std.") and not full.startswith("std.meta.") else ""


def _zig_fields(code: str) -> _Found:
    """The file's struct fields, plus `@alias:N` (`const N = std.A.B;`), `@this:N` (`const N = @This();`; `@file:N`
    at column 0) and `@made:N` (`const N = Box(i32);`)."""
    found: _Found = {}
    aliases: dict[str, str] = {}
    for m in _ZIG_BOUND.finditer(code):
        path = m.group("t") or ""
        head, _, rest = path.partition(".")
        base = "std" if head == "std" else aliases.get(head)
        whole = base and code[m.end() : m.end() + 40].lstrip().startswith(";")
        target = (f"{base}.{rest}" if rest else base) if whole else None
        _note(found, "@alias:" + m.group("n"), target)
        if target:
            aliases[m.group("n")] = target
    for m in _ZIG_THIS.finditer(code):
        found["@this:" + m.group(1)] = "1"
    for m in _ZIG_FILE_THIS.finditer(code):
        found["@file:" + m.group(1)] = "1"
    for m in _ZIG_MADE.finditer(code):
        end = _close(code, m.end(), 1000)
        if end > 0 and code[end : end + 40].lstrip().startswith(";"):
            _note(found, "@made:" + m.group("n"), m.group("t"))
    for m in _ZIG_FIELD.finditer(_blank_parens(_blank_bodies(code, _ZIG_FN_BODY_OPEN))):
        _note(found, m.group("n"), m.group("t"))
    return found


# #12614: the last file's `fields` with its aliases and own type names. Every function of a file asks with the same dict, and
# re-reading it per function was functions x fields on generated bindings. Holding the dict keeps the identity test safe.
_zig_last_file: tuple[_Found, dict[str, str], set[str]] | None = None


def _zig_file_names(fields: _Found) -> tuple[dict[str, str], set[str]]:
    """The file's std aliases, and the names of its own type."""
    global _zig_last_file
    if _zig_last_file is None or _zig_last_file[0] is not fields:
        aliases = {k[len("@alias:") :]: v for k, v in fields.items() if k.startswith("@alias:") and v}
        own_types = {"@This()"} | {k[len("@this:") :] for k in fields if k.startswith("@this:")}
        _zig_last_file = (fields, aliases, own_types)
    return _zig_last_file[1], _zig_last_file[2]


def _zig_receiver_types(text: str, receivers: Iterable[str], fields: _Found) -> dict[str, str]:
    local = _zig_declared(text)
    aliases, own_types = _zig_file_names(fields)
    out: dict[str, str] = {}
    for r in receivers:
        head, _, rest = r.partition(".")
        written = None  # the type as written, when the receiver is a value of one
        if not rest and head in local:
            written = local[head]
            cls = _zig_std(written, aliases)
        elif head == "self" or head in local:
            # a field of the file's own type: `self.group`, `server.group` where `server: *Server`
            mine = head == "self" or local[head] in own_types
            written = fields.get(rest) if mine and "." not in rest else None
            cls = _zig_std(written, aliases)
        else:
            cls = _zig_std(r, aliases) if head in aliases else ""
            written = r  # no value of that name: the receiver is itself the type
        if cls:
            out[r] = cls
        elif written and "@file:" + written in fields:
            out[ZIG_FILE_PREFIX + r] = written
        elif written and (made := fields.get("@made:" + written)):
            out[ZIG_MADE_PREFIX + r] = made
        elif written and written != r and "." not in written and written not in own_types:
            out[ZIG_TYPE_PREFIX + r] = written
    return out


# ------------------------------------------------------------------------------ entry points
_DECLARED: dict[str, Callable[[str], _Found]] = {
    "rust": _rust_declared,
    "go": _go_declared,
    "typescript": _ts_declared,
    "javascript": _ts_declared,
    "cpp": _cpp_declared,
    "zig": _zig_declared,
}
_FIELDS: dict[str, Callable[[str], _Found]] = {
    "rust": _rust_fields,
    "go": _go_fields,
    "typescript": _ts_fields,
    "javascript": _ts_fields,
    "cpp": _cpp_fields,
    "zig": _zig_fields,
}
# the receiver prefix that names the caller's own object (`self.cfg`, `this.cfg_`; Go's receiver var is `self`)
_OWN_PREFIXES = ("self.", "this.")
# languages where a bare name no local declares is a field of the caller's own object
_IMPLICIT_THIS_LANGS = frozenset({"cpp"})


# a Java / C# field or property; a dotted type (`org.lib.Repo`) or an array types nothing
_MEMBER_DECL = re.compile(
    r"(?<![\w$.])(?P<t>[A-Z]\w{0,127})(?:[ \t]*+<[^;=(){}]{0,200}>)?(?:[ \t]*+\?)?[ \t\r\n]++"
    r"(?P<n>[A-Za-z_$][\w$]{0,127})[ \t\r\n]*+(?=[=;,{])"
)
_MEMBER_TOKEN = re.compile(r"[{}()]")


def member_field_types(code: str) -> dict[str, str]:
    """#11127: field / property -> declared type for one Java or C# class (`code`: literal-shielded, name on).

    Only the class's own members: method and accessor bodies, nested classes and parameter lists are dropped.
    """
    found: _Found = {}
    for d in _MEMBER_DECL.finditer(_member_text(code)):
        _note(found, d.group("n"), d.group("t"))
    return {k: v for k, v in found.items() if v}


def _member_text(code: str) -> str:
    """A class's own member declarations: bodies, nested classes and parenthesised text blanked."""
    kept: list[str] = []
    depth = parens = last = 0
    for m in _MEMBER_TOKEN.finditer(code):
        kept.append(code[last : m.start()] if depth == 1 and not parens else " ")
        last, mark = m.end(), m.group()
        if mark == "{":
            depth += 1
        elif mark == "}":
            depth -= 1
        elif depth == 1:
            parens = parens + 1 if mark == "(" else max(parens - 1, 0)
        if depth <= 2:
            kept.append(mark)
    return "".join(kept)


# #11127: Swift. A type is one bare capitalised name, optionally `?` / `!`; `[T]`, `A.B`, `(..) -> T` type nothing.
_SW_TYPE = r"(?P<t>[A-Z]\w{0,127})(?:<[^<>=(){}\n]{0,200}>)?[?!]{0,2}(?![\w.])"
# `let` / `var` name, then `: T` or `= T(..)` / `= T.init(..)` as the whole initializer
_SW_BOUND = re.compile(r"\b(?:let|var)[ \t]{1,40}+(?P<n>[a-z_]\w{0,127})[ \t]{0,40}+(?P<rest>[:=])?")
_SW_ANNOTATED = re.compile(r"[ \t\r\n]{0,80}+" + _SW_TYPE + r"(?![ \t]{0,40}+(?:&|->))")
# `[T]` / `[K: V]`, or a literal: the standard library's collection, whatever it holds
_SW_COLLECTION = re.compile(r"[ \t\r\n]{0,80}+\[")
# the type parameters of `func f<T: P, U>` / `struct S<T>`: what they stand for is not in the name
# `var copy = self`
_SW_SELF_VALUE = re.compile(r"[ \t]{0,80}+self(?![\w.(\[?!])")
_SW_GENERICS = re.compile(
    r"\b(?:func|init|subscript|class|struct|enum|actor)\b[^<({\n]{0,128}+<(?P<g>[^(){}]{1,300}?)>"
)
_SW_GENERIC_NAME = re.compile(r"(?:\A|,)[ \t\r\n]{0,80}+(?P<n>[A-Z]\w{0,127})")
_SW_BUILT = re.compile(r"[ \t\r\n]{0,80}+(?P<t>[A-Z]\w{0,127})(?:<[^<>=(){}\n]{0,200}>)?(?:\.init)?\(")
# `if let h`, `guard let h = self.h`: the unwrapped name keeps the type it had
_SW_UNWRAP = re.compile(r"[ \t]{0,40}+(?:self\.)?(?P<src>\w{1,128})[ \t]{0,40}+(?=,|\{|else\b|$)", re.M)
# a parameter: `name: T`, `label name: inout T`, `_ name: @escaping T`
_SW_PARAM = re.compile(
    r"[(,][ \t\r\n]{0,80}+(?:\w{1,128}[ \t\r\n]{1,80}+)?(?P<n>[a-z_]\w{0,127})[ \t]{0,40}+:[ \t\r\n]{0,80}+"
    r"(?:(?:inout|borrowing|consuming|sending|any|some|@\w{1,40})[ \t]{1,40}+){0,3}"
)
# names bound with no type to read: closure parameters, `for x in`, a pattern's `let x`
_SW_UNTYPED = (
    re.compile(
        r"\{[ \t]{0,40}+(?:\[[^\]\n]{0,120}+\][ \t]{0,40}+)?+\(?+"
        r"(?P<n>(?:[a-z_]\w{0,63}+[ \t]{0,4}+,[ \t]{0,4}+){0,6}+[a-z_]\w{0,63}+)\)?+[ \t]{1,4}+in\b"
    ),
    re.compile(r"\bfor[ \t]{1,4}+(?P<n>[a-z_]\w{0,127}+)[ \t]{1,4}+in\b"),
)


def _swift_value(text: str, m: re.Match[str]) -> str | None:
    """The class one `let` / `var` match binds: "" unknown, None when the binding keeps the old type."""
    name, rest, i = m.group("n"), m.group("rest"), m.end()
    if rest == "=" and _SW_SELF_VALUE.match(text, i):
        return "Self"
    if rest and (opened := _SW_COLLECTION.match(text, i)):
        end = _close(text, opened.end() - 1, 1000)
        tail = text[end : end + 200] if end > 0 else "."
        # `[a, b].first` / `[x][0]` is something else, as is `[T].Element`
        return "Array" if not tail.lstrip().startswith((".", "[")) else ""
    if rest == ":":
        typed = _SW_ANNOTATED.match(text, i)
        return typed.group("t") if typed else ""
    if rest == "=":
        built = _SW_BUILT.match(text, i)
        if built:
            end = _close(text, built.end() - 1, 1000)
            tail = text[end : end + 200] if end > 0 else "."
            # `T(..).make()` / `T() ?? x` is something else; the next line may chain too
            return built.group("t") if not tail.lstrip().startswith((".", "?", "!", "[", "(")) else ""
        same = _SW_UNWRAP.match(text, i)
        return None if same and same.group("src") == name else ""
    return None


def swift_receiver_types(text: str, receivers: Iterable[str]) -> dict[str, str]:
    """#11127: receiver -> class for the parameters and locals one Swift unit declares (literal-shielded `text`).

    A name the unit binds with no readable type maps to "", so no field of that name answers for it. A name it
    never declares is left out: the resolver reads it as a field of the caller's class (`self` is implicit).
    """
    head = text[: text.find("{") + 1] or text
    found: _Found = {}
    for m in _SW_PARAM.finditer(head):
        typed = _SW_ANNOTATED.match(head, m.end())
        collection = "Array" if _SW_COLLECTION.match(head, m.end()) else ""
        _note(found, m.group("n"), typed.group("t") if typed else collection)
    for m in _SW_BOUND.finditer(text):
        value = _swift_value(text, m)
        if value is not None:
            _note(found, m.group("n"), value)
    for pattern in _SW_UNTYPED:
        for m in pattern.finditer(text):
            for n in m.group("n").split(","):
                _note(found, n.strip(), "")
    generics = _swift_generics(head)
    out = {r: "" if found[r] in generics else found[r] or "" for r in receivers if r in found}
    out.update(dict.fromkeys(generics.intersection(receivers), ""))  # `T.make()`: a parameter, no type of that name
    return out


def _swift_generics(head: str) -> set[str]:
    return {n for m in _SW_GENERICS.finditer(head) for n in _SW_GENERIC_NAME.findall(m.group("g"))}


def swift_type_parameters(code: str) -> set[str]:
    """#11127: the type parameters one Swift type declares (`code`: its source from the name on)."""
    return _swift_generics("class " + code[: code.find("{") + 1])


# #11127: the file's type names no class row carries: `typealias`, `associatedtype` and a type's parameters
_SW_LITERAL = re.compile(r'''"""(?:[^"]|"(?!""))*+(?:""")?|"(?:\\[^\n]|[^"\\\n])*+"?''')
_SW_ID = r"[A-Z_]\w{0,127}+"
_SW_DECLARED = re.compile(
    r"(?P<brace>[{}])"
    r"|\b(?P<kind>class|struct|enum|actor|protocol|extension)[ \t]{1,40}+(?P<type>(?:"
    + _SW_ID
    + r"\.){0,8}+"
    + _SW_ID
    + r")"
    r"(?:<(?P<g>[^(){}]{1,300}?)>)?"
    r"|\btypealias[ \t]{1,40}+(?P<alias>" + _SW_ID + r")(?:<[^<>(){}=\n]{0,200}+>)?[ \t]{0,40}+=[ \t\r\n]{0,80}+"
    r"(?P<to>(?:"
    + _SW_ID
    + r"\.){0,8}+"
    + _SW_ID
    + r")(?:<[^<>=(){}\n]{0,200}+>)?[?!]{0,2}+(?![\w.])(?![ \t]{0,40}+(?:&|->))"
    r"|\bassociatedtype[ \t]{1,40}+(?P<assoc>" + _SW_ID + r")"
)
# the parameters the standard library's types give an extension of them, which no repo file declares
_SW_LIBRARY_PARAMETERS = {
    "Array": ("Element",),
    "Set": ("Element",),
    "Sequence": ("Element",),
    "Collection": ("Element",),
    "Dictionary": ("Key", "Value"),
    "Optional": ("Wrapped",),
    "Result": ("Success", "Failure"),
}


def swift_type_names(code: str) -> dict[tuple[str, str], str]:
    """#11127: (enclosing type or "", name) -> the type a `typealias` names, "" for a type parameter.

    A nested type also sees what the types around it declare. `code` is the file's comment-free source.
    """
    found: dict[tuple[str, str], str] = {}
    scopes: list[tuple[str, dict[str, str]]] = [("", {})]  # open braces: (type, the names it and its hosts declare)
    pending: tuple[str, tuple[str, ...]] | None = None
    for m in _SW_DECLARED.finditer(_SW_LITERAL.sub('""', code)):
        scope, seen = scopes[-1]
        if m.group("brace") == "{":
            if pending:
                scope, params = pending
                # the file-level aliases are looked up on their own, not copied into every type
                seen = {**(seen if len(scopes) > 1 else {}), **dict.fromkeys(params, "")}
                found.update({(scope, name): to for name, to in seen.items()})
                pending = None
            scopes.append((scope, dict(seen)))
        elif m.group("brace"):
            if len(scopes) > 1:
                scopes.pop()
        elif kind := m.group("kind"):
            name = m.group("type").rsplit(".", 1)[-1]
            params = tuple(_SW_GENERIC_NAME.findall(m.group("g") or ""))
            if kind == "extension":
                params = _SW_LIBRARY_PARAMETERS.get(name, ())
            pending = (name, params)
        else:
            name = m.group("alias") or m.group("assoc")
            seen[name] = found[(scope, name)] = m.group("to") or ""
    return found


def swift_member_field_types(code: str) -> dict[str, str]:
    """#11127: stored / computed property -> class for one Swift type body (`code`: literal-shielded, name on)."""
    text = _member_text(code)
    found: _Found = {}
    for m in _SW_BOUND.finditer(text):
        if m.group("rest"):
            _note(found, m.group("n"), _swift_value(text, m) or "")
    generics = swift_type_parameters(code)
    return {k: v for k, v in found.items() if v and v not in generics}


def file_field_types(lang: str, code: str) -> _Found | None:
    """Every field the file's struct/class declarations type -> its class name (None when two disagree)."""
    fn = _FIELDS.get(lang)
    return fn(code) if fn else None


def receiver_types(lang: str, text: str, receivers: Iterable[str], fields: _Found | None) -> dict[str, str]:
    """Receiver -> class name for the receivers in `receivers` (one unit's literal-shielded `text`).

    The unit's own declarations win; `self.x` / `this.x` (and a C++ bare name no local declares) is a field,
    typed by `fields` (`file_field_types`). A receiver with no single known class maps to "", which hides any
    other answer for it. Go keeps a package qualifier (`pkg.T`) for the resolver to follow.
    """
    if lang == "zig":
        return _zig_receiver_types(text, receivers, fields or {})
    local = _rust_declared(text, fields) if lang == "rust" else _DECLARED[lang](text)
    out: dict[str, str] = {}
    if lang == "rust" and any(r.endswith(("[]", "{}", "?", "!")) for r in receivers):
        local.update(_rust_elements(text, fields))
    for r in receivers:
        own = next((p for p in _OWN_PREFIXES if r.startswith(p)), None)
        name = r[len(own) :] if own else r
        if not name or "." in name:
            continue
        scopes: tuple[_Found, ...]
        if own:
            scopes = (fields or {},)
        elif lang in _IMPLICIT_THIS_LANGS:
            scopes = (local, fields or {})
        else:
            scopes = (local,)
        for scope in scopes:
            if name in scope:
                out[r] = scope[name] or ""
                break
    return out


# ------------------------------------------------------------------------------ JS/TS parameter scopes (#10709, #10711)
_JS_SCOPE_TOKEN = re.compile(r"[()\[\]{}]|=>|\bfunction\b")
_JS_CLOSERS = {")": "(", "]": "[", "}": "{"}
# `(a, b) =>`, `(a): Promise<T> =>`: the `)` ending an arrow's parameter list, with its optional return type
_JS_ARROW_HEAD = re.compile(r"\)[ \t\r\n]{0,40}(?::[^()=;{}]{0,200})?$")
_JS_ARROW_NAME = re.compile(r"(?<![\w$.])([A-Za-z_$][\w$]{0,127})[ \t\r\n]{0,40}$")
# the head of the call whose argument list opens here: `http.request(` -> `http`, `each(` -> `each`
_JS_CALL_HEAD = re.compile(
    r"(?<![\w$.])([A-Za-z_$][\w$]{0,127})(?:\.[A-Za-z_$][\w$]{0,127}){0,4}(?:<[^<>()]{0,100}>)?[ \t\r\n]{0,40}$"
)
_JS_PARAM_NAME = re.compile(
    r"(?:(?:public|private|protected|readonly)[ \t\r\n]{1,20}){0,3}(?:\.\.\.)?([A-Za-z_$][\w$]{0,127})"
)
_JS_PATTERN_NAME = re.compile(r"(?<![\w$])([A-Za-z_$][\w$]{0,127})(?![\w$])(?![ \t\r\n]{0,40}:)")

# parameter names, scope start, scope end, the head of the call the function is an argument of ("")
_JsScope = tuple[frozenset[str], int, int, str]


def _js_param_names(params: str) -> frozenset[str]:
    """The names a JS/TS parameter list binds (a destructuring pattern binds each name it spells)."""
    names: set[str] = set()
    depth = start = 0
    for i, ch in enumerate(params + ","):
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>" and params[i - 1 : i] != "=":
            depth -= 1
        elif ch == "," and depth <= 0:
            part, start = params[start:i].strip(), i + 1
            if part.startswith(("{", "[")):
                end = max(part.rfind("}"), part.rfind("]"))
                names.update(_JS_PATTERN_NAME.findall(part[: end + 1]))
            elif m := _JS_PARAM_NAME.match(part):
                names.add(m.group(1))
    return frozenset(names)


def js_param_scopes(code: str) -> list[_JsScope]:
    """Every parameter scope in one unit's literal-shielded `code`: arrows, `function`s and the unit's own method
    header. One pass over the brackets, so a long unit stays linear."""
    match: dict[int, int] = {}
    stack: list[int] = []
    arrows: list[tuple[int, int]] = []  # (offset of `=>`, the open bracket around the arrow or -1)
    functions: list[int] = []
    for token in _JS_SCOPE_TOKEN.finditer(code):
        tok, at = token.group(), token.start()
        if tok in "([{":
            stack.append(at)
        elif tok in _JS_CLOSERS:
            if stack and code[stack[-1]] == _JS_CLOSERS[tok]:
                top = stack.pop()
                match[top], match[at] = at, top
        elif tok == "=>":
            arrows.append((at, stack[-1] if stack else -1))
        else:
            functions.append(at)

    def body_end(at: int) -> int:
        while at < len(code) and code[at] in " \t\r\n":
            at += 1
        if code[at : at + 1] == "{":
            return match.get(at, len(code))
        while at < len(code):  # an expression body ends at the first `,` / `;` / closer outside its own brackets
            if code[at] in "([{":
                at = match.get(at, len(code))
            elif code[at] in ",;)]}":
                return at
            at += 1
        return at

    scopes: list[_JsScope] = []

    def add(names: frozenset[str], start: int, end: int, around: int) -> None:
        head = ""
        if around >= 0 and code[around] == "(":
            m = _JS_CALL_HEAD.search(code, max(0, around - 200), around)
            head = m.group(1) if m else ""
        if names:
            scopes.append((names, start, end, head))

    for at, around in arrows:
        lo = max(0, at - 260)
        before = code[lo:at].rstrip()
        if m := _JS_ARROW_HEAD.search(before):
            close = lo + m.start()
            if (opened := match.get(close)) is not None:
                add(_js_param_names(code[opened + 1 : close]), at, body_end(at + 2), around)
        elif m := _JS_ARROW_NAME.search(before):
            add(frozenset({m.group(1)}), at, body_end(at + 2), around)
    for at in functions:
        opened = code.find("(", at, at + 200)
        if opened < 0 or opened not in match:
            continue
        brace = code.find("{", match[opened])
        if brace >= 0 and brace in match:
            add(_js_param_names(code[opened + 1 : match[opened]]), brace, match[brace], -1)
    # the unit's own method header, `run(resolve) {`: its parameters hold in the whole unit
    opened = code.find("(")
    if opened >= 0 and opened in match:
        brace = code.find("{", match[opened])
        if brace >= 0 and "=>" not in code[match[opened] : brace] and ";" not in code[match[opened] : brace]:
            add(_js_param_names(code[opened + 1 : match[opened]]), brace, len(code), -1)
    return scopes


def js_parameter_calls(code: str, names: Iterable[str], scopes: list[_JsScope]) -> set[str]:
    """The `names` whose every bare `name(` in `code` is inside a scope that binds `name` as a parameter: such a call
    runs what the caller passed (`new Promise(resolve => resolve(1))`), never a repo function of that name."""
    out: set[str] = set()
    for name in names:
        spans = [(start, end) for bound, start, end, _ in scopes if name in bound]
        if not spans:
            continue
        sites = [m.start() for m in re.finditer(r"(?<![\w$.])" + re.escape(name) + r"[ \t]{0,40}(?:\?\.)?\(", code)]
        if sites and all(any(start <= at <= end for start, end in spans) for at in sites):
            out.add(name)
    return out


def js_shadowed_heads(code: str, heads: Iterable[str], scopes: list[_JsScope]) -> set[str]:
    """#11127: the receiver `heads` whose every `head.` in `code` is inside a scope that binds the name: a parameter
    or a local hides the import of that name."""
    out: set[str] = set()
    for head in heads:
        spans = [(start, end) for bound, start, end, _ in scopes if head in bound]
        if not spans:
            continue
        sites = [m.start() for m in re.finditer(r"(?<![\w$.])" + re.escape(head) + r"[ \t]{0,40}\??\.", code)]
        if sites and all(any(start <= at <= end for start, end in spans) for at in sites):
            out.add(head)
    return out


def js_callback_receivers(receivers: Iterable[str], scopes: list[_JsScope]) -> dict[str, str]:
    """Receiver -> the head of the call it is a callback parameter of (`http.get(u, res => res.on())` -> `http`).
    The innermost scope binding the name answers; "" when it is no call's callback."""
    out: dict[str, str] = {}
    for r in receivers:
        heads = [(start, head) for bound, start, _, head in scopes if r in bound]
        # a name two callbacks bind from different calls has no single origin
        if heads and len({head for _, head in heads}) == 1 and heads[0][1]:
            out[r] = heads[0][1]
    return out


# ------------------------------------------------------------------------------ Objective-C (#10706)
# A pointer declarator the unit writes: a local or ivar-style `Helper *h = ...;`, `Helper *h;`, a parameter
# `(Helper *)h` or `Helper *h,`. `Type<Proto> *x` and `id` carry no class and are not read; qualifiers between the star
# and the name (`const`, `__weak`, `__strong`, `_Nonnull`) are skipped.
_OC_QUAL = r"(?:(?:const|__weak|__strong|__unsafe_unretained|__autoreleasing|_Nonnull|_Nullable|restrict)[ \t]+){0,3}"
_OC_DECL = re.compile(
    r"\b(?P<t>[A-Z][A-Za-z0-9_]{0,127})[ \t]*\*[ \t]*" + _OC_QUAL + r"(?P<n>[A-Za-z_]\w{0,127})[ \t]*(?=[=;,)])"
)
_OC_PARAM = re.compile(
    r"\([ \t]*(?:const[ \t]+)?(?P<t>[A-Z][A-Za-z0-9_]{0,127})[ \t]*\*[ \t]*\)[ \t]*(?P<n>[A-Za-z_]\w{0,127})"
)
_OC_ANY_DECL = re.compile(
    r"\b(?:id[ \t]+|[A-Za-z_]\w{0,127}(?:[ \t]*\*[ \t]*|[ \t]+))(?P<n>[A-Za-z_]\w{0,127})[ \t]*(?=[=;])"
)


def objc_receiver_types(text: str, receivers: Iterable[str]) -> dict[str, str]:
    """Receiver name -> the class an Objective-C local or parameter is declared as (`Helper *h`, `(Helper *)h`).

    A name declared twice with different types maps to "", so the resolver neither guesses nor falls back to the
    selector's only definer. `id h` binds the name with no class: "" too. The resolver keeps the answer only when it
    names a class the repository defines."""
    wanted = set(receivers)
    found: _Found = {}
    for rx in (_OC_PARAM, _OC_DECL):
        for m in rx.finditer(text):
            if m.group("n") in wanted:
                _note(found, m.group("n"), m.group("t"))
    for m in _OC_ANY_DECL.finditer(text):
        n = m.group("n")
        if n in wanted and n not in found:
            found[n] = None
    return {n: (c or "") for n, c in found.items()}


# `[await] f(..)` / `head.make(..)`, the value after a `=`
_JS_CALL_VALUE = (
    r"[ \t]{0,40}(?:await[ \t]{1,40})?"
    r"(?P<head>" + _TS_IDENT + r")(?:\??\." + _TS_IDENT + r"){0,4}(?:<[^<>()]{0,100}>)?(?P<call>\()"
)
# `const x = f(..)`: a local bound to what a call returns
_JS_CALL_RESULT = re.compile(
    r"(?<![\w$.])(?:const|let|var)[ \t]{1,40}(?P<n>" + _TS_IDENT + r")[ \t]{0,40}=" + _JS_CALL_VALUE
)
_JS_ANY_DECL = re.compile(r"(?<![\w$.])(?:const|let|var|function)[ \t]{1,40}(" + _TS_IDENT + r")")
# `const { a } = ..`, `const [a, b] = ..`
_JS_PATTERN_DECL = re.compile(r"(?<![\w$.])(?:const|let|var)[ \t]{1,40}(?=[{\[])")
_JS_PATTERN_CALL = re.compile(r"[ \t]{0,40}(?::[^=;\n]{0,200})?=" + _JS_CALL_VALUE)
# `let x;`, `let x: T;`: the value arrives later
_JS_LATE_DECL = re.compile(
    r"(?<![\w$.])(?:let|var)[ \t]{1,40}(?P<n>" + _TS_IDENT + r")[ \t]{0,40}!?(?::[^=;\n(){}]{0,200}+)?"
    r"[ \t]{0,40}(?=;|\r?\n|$)"
)
# `let a, b;`: several names, none with a value yet
_JS_LATE_LIST = re.compile(
    r"(?<![\w$.])(?:let|var)[ \t]{1,40}(?P<names>"
    + _TS_IDENT
    + r"[ \t]{0,40}+(?::[^=;,\n(){}<>]{0,200}+)?(?:,[ \t\r\n]{0,40}+"
    + _TS_IDENT
    + r"[ \t]{0,40}+(?::[^=;,\n(){}<>]{0,200}+)?){1,16}+)(?=;|\r?\n|$)"
)
_JS_ASSIGN = re.compile(r"(?<![\w$.])(?P<n>" + _TS_IDENT + r")[ \t]{0,40}(?P<op>\|\||&&|\?\?)?=(?![=>])")
_JS_CALL_AT = re.compile(_JS_CALL_VALUE)
_JS_NOTHING_AT = re.compile(r"[ \t]{0,40}(?:null|undefined)(?![\w$])")
# a picked value: names, members and subscripts joined by `||` `??` `&&` `?:`, with no call and no literal
_JS_OPERAND = (
    r"!{0,2}+[A-Za-z_$][\w$]{0,127}+(?:!?+\??+\.[A-Za-z_$][\w$]{0,127}+|(?:\?\.)?+\[[^\[\]\n]{0,100}+\]){0,8}+!?+"
)
_JS_PICKED = (
    r"[ \t]{0,40}+(?P<value>"
    + _JS_OPERAND
    + r"(?:[ \t\r\n]{0,40}+(?:\|\||\?\?|&&|\?(?!\.)|:)[ \t\r\n]{0,40}+"
    + _JS_OPERAND
    + r"){0,8}+)"
    r"[ \t]{0,40}+(?=[;,)}\]]|\r?\n(?![ \t\r\n]{0,40}[.?(\[|&+*/:=-])|$)"
)
# the same choice where an operand may also be a call or a literal (`a || make()`). It needs an operator: a lone
# `make().pick` or `x.bind(this)` is not a choice
_JS_TERM = (
    r"(?:(?:new[ \t]{1,8}+)?+"
    + _JS_OPERAND
    + r"(?:\((?:[^()\n]|\([^()\n]{0,100}+\)){0,200}+\))?+"
    + r"|[0-9][\w.]{0,40}+|'[^'\n]{0,200}+'|\"[^\"\n]{0,200}+\"|\[[ \t]{0,8}+\]|\{[ \t]{0,8}+\})"
)
_JS_OP = r"[ \t\r\n]{0,40}+(?:\|\||\?\?|&&|\?(?!\.)|:)[ \t\r\n]{0,40}+"
_JS_END = r"[ \t]{0,40}+(?=[;,)}\]]|\r?\n(?![ \t\r\n]{0,40}[.?(\[|&+*/:=-])|$)"
_JS_CHOICE = r"[ \t]{0,40}+(?P<value>" + _JS_TERM + r"(?:" + _JS_OP + _JS_TERM + r"){1,8}+)" + _JS_END
_JS_PICKED_AT = re.compile(_JS_PICKED)
_JS_CHOICE_AT = re.compile(_JS_CHOICE)
_JS_DECL_HEAD = r"(?<![\w$.])(?:const|let|var)[ \t]{1,40}(?P<n>" + _TS_IDENT + r")[ \t]{0,40}(?::[^=;\n]{0,200}+)?="
_JS_CHAIN_DECL = re.compile(_JS_DECL_HEAD)
_JS_PICKED_DECL = re.compile(_JS_DECL_HEAD + _JS_PICKED)
_JS_CHOICE_DECL = re.compile(_JS_DECL_HEAD + _JS_CHOICE)
# `const { a } = this.props` / `= props`: the source chain, read to the end of the statement
_JS_PATTERN_CHAIN = re.compile(
    r"[ \t]{0,40}+(?::[^=;\n]{0,200}+)?=[ \t]{0,40}+(?P<root>"
    + _TS_IDENT
    + r")(?P<chain>(?:\??\."
    + _TS_IDENT
    + r"){0,8}+)"
    + _JS_END
)


def _whole_call(code: str, opened: int) -> int:
    """Index past the call whose argument list opens at `opened`, when that call is the whole value, else -1."""
    end = _close(code, opened)
    if end < 0:
        return -1
    rest = code[end : end + 200]
    tail = rest.lstrip(" \t")
    # a chain (`f().then`), also on the next line, is another call's value
    if tail[:1] not in ("", ";", ",", "\r", "\n") or rest.lstrip()[:1] in (".", "?", "(", "["):
        return -1
    return end


def _module_or_bound(m: re.Match[str]) -> bool:
    """`require` / `import` name a module, `.bind` an existing function: neither is a returned value here."""
    value = m.group(0)[m.group(0).rindex("=") + 1 :].lower()
    return ".bind" in value or "require" in value or "import" in value


def _js_matches(pattern: re.Pattern[str], code: str, at: list[int] | None) -> Iterable[re.Match[str]]:
    """`pattern`'s matches: all of them, or (`at`) only those that start at one of these offsets."""
    if at is None:
        return pattern.finditer(code)
    return (m for i in at if (m := pattern.match(code, i)))


def _js_call_results(code: str, at: list[int] | None = None) -> Iterator[tuple[re.Match[str], str]]:
    """Each declaration whose whole initializer is one call, with that call's argument text."""
    for m in _js_matches(_JS_CALL_RESULT, code, at):
        if not _module_or_bound(m) and (end := _whole_call(code, m.start("call"))) >= 0:
            yield m, code[m.start("call") : end]


def _function_literal(text: str) -> bool:
    return "=>" in text or bool(re.search(r"(?<![\w$.])function\b", text))


def _names(text: str, name: str) -> bool:
    return bool(re.search(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])", text))


def _own_pick(value: str, name: str) -> bool:
    """Whether the picked `value` of local `name` is its own: it does not name the local (`x || util.done`), bind or
    load an existing function, or hold a function literal (the unit may be that literal under the local's name)."""
    loads = any(w in value for w in (".bind", "require(", "import("))
    return not (loads or _names(value, name) or _function_literal(value))


def _js_late_decls(code: str) -> tuple[list[tuple[str, int]], list[str]]:
    """((name, offset past its statement) of each local declared with no value, the names only a list declares)."""
    late = [(m.group("n"), m.end()) for m in _JS_LATE_DECL.finditer(code)]
    listed: list[str] = []
    for m in _JS_LATE_LIST.finditer(code):
        names = [part.partition(":")[0].strip() for part in m.group("names").split(",")]
        late.extend((n, m.end()) for n in names)
        listed.extend(names[1:])  # `_JS_ANY_DECL` reads the first
    return late, listed


def _js_late_locals(code: str) -> dict[str, list[int]]:
    """Local declared once, with no value -> the offsets just past each `=` that assigns it (-1: a compound one)."""
    declared = _JS_ANY_DECL.findall(code)
    late, listed = _js_late_decls(code)
    declared += listed
    if not late:
        return {}
    count: dict[str, int] = {}
    for n in declared:
        count[n] = count.get(n, 0) + 1
    out: dict[str, list[int]] = {n: [] for n, _ in late if count.get(n) == 1}
    for m in _JS_ASSIGN.finditer(code):
        if m.group("n") in out:
            out[m.group("n")].append(-1 if m.group("op") else m.end())
    return out


_JS_FACTORY_HEAD = re.compile(
    r"^([ \t]*+)(?:export[ \t]+)?(?:default[ \t]+)?(?:async[ \t]+)?(?:function\*?|const|let|var)[ \t]+"
    r"([A-Za-z_$][\w$]{0,127})",
    re.MULTILINE,
)


def js_factory_lookup(code: str) -> Callable[[str], frozenset[str]]:
    """factory name -> the names declared inside the body of `code`'s own `factory`. Destructured back out of it, they
    are those defs (`const { add } = createAdder()`, where `createAdder` returns its nested `add`), so their calls
    keep edges. The heads are indexed once and each asked-for body is read once."""
    heads: dict[str, tuple[str, int]] = {}
    found: dict[str, frozenset[str]] = {}
    indexed = False

    def declares(factory: str) -> frozenset[str]:
        nonlocal indexed
        if not indexed:
            indexed = True
            for m in _JS_FACTORY_HEAD.finditer(code):
                heads.setdefault(m.group(2), (m.group(1), m.end()))
        if factory not in found:
            found[factory] = frozenset()
            if factory in heads:
                indent, at = heads[factory]
                close = re.compile(r"^" + indent + r"\}[ \t]*+;?[ \t]*+\r?$", re.MULTILINE).search(code, at)
                if close:
                    found[factory] = frozenset(_JS_ANY_DECL.findall(code, at, close.start()))
        return found[factory]

    return declares


def _js_param_lookup(code: str) -> Callable[[str, int], bool]:
    """(name, offset) -> whether a parameter of the name is in scope there, in one indexed pass over `code`."""
    spans: dict[str, list[tuple[int, int]]] = {}
    for bound, start, end, _ in js_param_scopes(code):
        for name in bound:
            spans.setdefault(name, []).append((start, end))
    starts: dict[str, list[int]] = {}
    reach: dict[str, list[int]] = {}  # the furthest end of any span that starts at or before this one
    for name, found in spans.items():
        found.sort()
        starts[name] = [start for start, _ in found]
        reach[name] = list(itertools.accumulate((end for _, end in found), max))

    def is_param(name: str, at: int) -> bool:
        i = bisect.bisect_right(starts.get(name, []), at)
        return i > 0 and reach[name][i - 1] >= at

    return is_param


# `make` / `this.make` / `builder.make`: a factory the resolver can look up
_JS_FACTORY_EXPR = re.compile(r"(?:(?:this|" + _TS_IDENT + r")\.)?" + _TS_IDENT)


def _js_call_is_all(code: str, close: int) -> bool:
    """Whether the statement ends at the `)` at `close`: no `.x`, `[i]`, `|| y` or `.then(..)` picks from what the
    factory returned."""
    rest = code[close + 1 : close + 240].lstrip(" \t")
    if not rest or rest[0] == ";":
        return True
    return rest[0] in "\r\n" and rest.lstrip()[:1] not in tuple(".?[(|&+")


# one member of a flat object pattern: `add` or `add: plus`
_JS_FLAT_MEMBER = re.compile(r"(?P<key>" + _TS_IDENT + r")(?:\s{0,40}:\s{0,40}(?P<local>" + _TS_IDENT + r"))?")


def _js_member_renames(pattern: str) -> dict[str, str] | None:
    """local -> member name of the renamed members of a flat object pattern, or None when the pattern is not one (an
    array pattern, a rest, a nested pattern, a quoted or computed key)."""
    text = pattern.strip()
    if not text.startswith("{") or not text.endswith("}"):
        return None
    renamed: dict[str, str] = {}
    for item in text[1:-1].split(","):
        if not (item := item.strip()):
            continue
        member = _JS_FLAT_MEMBER.fullmatch(item)
        if not member:
            return None
        if member.group("local") and member.group("local") != member.group("key"):
            renamed[member.group("local")] = member.group("key")
    return renamed


def _js_array_slots(pattern: str) -> dict[str, str] | None:
    """local -> position of a flat array pattern's names (`[add, , sub]` -> add 0, sub 2), or None when the pattern is
    not one (an object pattern, a rest, a nested pattern)."""
    text = pattern.strip()
    if not text.startswith("[") or not text.endswith("]"):
        return None
    items = [item.strip() for item in text[1:-1].split(",")]
    if any((item and not _JS_PARAM_NAME.fullmatch(item)) or item.startswith(".") for item in items):
        return None
    return {item: str(i) for i, item in enumerate(items) if item}


# `return [add, sub];` / `return [add] as const`: a flat array of names
_JS_RETURN_ARRAY = re.compile(
    r"(?<![\w$.])return[ \t]{1,40}\[(?P<items>[\w$, \t\r\n]{1,400})\](?:[ \t]{1,8}as[ \t]{1,8}const)?"
    r"(?=[ \t]{0,40}(?:;|\}|\r?\n|$))"
)
# `return;` / `return null`: a guard return, which hands no element to a destructure
_JS_EMPTY_RETURN = re.compile(r"return(?:[ \t]{1,40}(?:null|undefined))?(?=[ \t]{0,40}(?:;|\}|\r?\n|$))")


def js_returned_names(code: str) -> str:
    """ "add,,sub": by position, the names declared inside unit `code` that its own `return [..]` hands back ("" for an
    element that is not one of them). Empty when the unit's body has no such return, when its own returns are not all
    that one array or empty (`return null`), or when none of the elements is declared inside."""
    opened = code.find("{")
    if opened < 0:
        return ""
    depth = 0
    own: list[int] = []
    for m in re.finditer(r"[{}]|(?<![\w$.])return(?![\w$])", code[opened:]):
        if m.group(0) == "{":
            depth += 1
        elif m.group(0) == "}":
            depth -= 1
        elif depth == 1:
            own.append(opened + m.start())
    arrays: set[tuple[str, ...]] = set()
    first = 0
    for at in own:
        if found := _JS_RETURN_ARRAY.match(code, at):
            arrays.add(tuple(item.strip() for item in found.group("items").split(",")))
            first = first or at
        elif not _JS_EMPTY_RETURN.match(code, at):
            return ""
    if len(arrays) != 1:
        return ""
    declared = set(_JS_ANY_DECL.findall(code, opened, first))
    names = arrays.pop()
    kept = [name if name in declared else "" for name in names]
    return ",".join(kept) if any(kept) else ""


# #11127: `= new B(..)`, `= (new B(..))`: the construction a chain starts from, and each `.m(..)` after it
_JS_CHAIN_HEAD = re.compile(
    r"[ \t]{0,40}(?:await[ \t]{1,40})?(?P<paren>\([ \t]{0,8})?new[ \t]{1,8}"
    r"(?P<head>" + _TS_IDENT + r"(?:\??\." + _TS_IDENT + r"){0,4})(?:<[^<>()]{0,100}>)?(?P<call>\()"
)
_JS_CHAIN_LINK = re.compile(
    r"\s{0,80}\??\.(?P<method>" + _TS_IDENT + r"(?:\??\." + _TS_IDENT + r"){0,4})(?:<[^<>()]{0,100}>)?(?P<call>\()"
)
_JS_VALUE_EQUALS = re.compile(r"[ \t]{0,40}(?::[^=;\n]{0,200})?=")


def _js_chained_call(code: str, at: int) -> str | None:
    """#11127: for a value written at `at` that is a method chain on a construction (`new B().make()`), the factory the
    resolver can look up (`B.make`: one method on a written `new B()`), else "". None when the value is no such chain:
    a lone call, a value that goes on after the last call, a `.bind` or a module load."""
    head = _JS_CHAIN_HEAD.match(code, at)
    if not head or (end := _close(code, head.start("call"))) < 0:
        return None
    if head.group("paren"):
        close = end + len(code[end : end + 80]) - len(code[end : end + 80].lstrip())
        if code[close : close + 1] != ")":
            return None
        end = close + 1
    links: list[re.Match[str]] = []
    while len(links) < 16 and (link := _JS_CHAIN_LINK.match(code, end)):
        if (end := _close(code, link.start("call"))) < 0:
            return None
        links.append(link)
    if not links or _whole_call(code, links[-1].start("call")) < 0:
        return None
    value = code[at:end].lower()
    if ".bind" in value or "require" in value or "import" in value:
        return None
    names = (head.group("head"), links[0].group("method"))
    if len(links) != 1 or not _js_call_is_all(code, end - 1) or "." in "".join(names):
        return ""
    return ".".join(names)


def _js_factory_expr(code: str, call: re.Match[str]) -> str:
    """The factory a flat object destructure's names come from, or "" when the value is not the call itself or the
    resolver cannot look the call up."""
    depth, opened = 0, call.start("call")
    for at in range(opened, min(len(code), opened + 2000)):
        depth += (code[at] == "(") - (code[at] == ")")
        if not depth:
            break
    if depth or not _js_call_is_all(code, at):
        return ""
    head = call.group(0)[call.start("head") - call.start() : call.start("call") - call.start()]
    head = head.partition("<")[0].replace("?", "")
    return head if _JS_FACTORY_EXPR.fullmatch(head) else ""


def _js_bound_values(
    code: str, declares: Callable[[str], frozenset[str]], starts: list[int] | None = None
) -> Iterator[tuple[frozenset[str], int, str]]:
    """(names, offset of the binding, the factory they are destructured from or "", `factory#member` for a renamed
    member and `factory#position` for an array element) of each local that holds a value of its own: a call's result (also
    destructured), a field or parameter destructured, a picked value, or a call's result or pick assigned later. A function literal is left out (the unit may
    be that literal under the local's name), and so is a value that names the local (`const done = util.done`).
    `starts` reads only the declarations at these offsets, and no parameter or later assignment."""
    for m, args in _js_call_results(code, starts):
        if not _function_literal(args):
            yield frozenset({m.group("n")}), m.end(), ""
    for m in _js_matches(_JS_CHAIN_DECL, code, starts):
        if _js_chained_call(code, m.end()) is not None:
            yield frozenset({m.group("n")}), m.end(), ""
    is_param: Callable[[str, int], bool] | None = None
    for m in _js_matches(_JS_PATTERN_DECL, code, starts):
        end = _close(code, m.end())
        if end < 0:
            continue
        factory = ""
        chain = None
        if (equals := _JS_VALUE_EQUALS.match(code, end)) and (made := _js_chained_call(code, equals.end())) is not None:
            call, chain, factory = None, made, made
        elif call := _JS_PATTERN_CALL.match(code, end):
            if _module_or_bound(call) or _whole_call(code, call.start("call")) < 0:
                continue
            factory = call.group(0)[call.start("head") - call.start() : call.start("call") - call.start()]
        elif source := _JS_PATTERN_CHAIN.match(code, end):
            # only a field (`this.props`) or what the caller passed: `= util` or `= this` hands back repo functions
            root = source.group("root")
            if starts is not None:
                continue
            if root == "this":
                if not source.group("chain"):
                    continue
            else:
                is_param = is_param or _js_param_lookup(code)
                if not is_param(root, end):
                    continue
        else:
            continue
        # a default (`{ cb = noop }`) is read, not bound
        pattern = re.sub(r"=[^,{}\[\]]*+", "", code[m.end() : end])
        names = frozenset(_JS_PATTERN_NAME.findall(pattern))
        calls = call is not None or chain is not None
        members = _js_member_renames(pattern) if calls else None
        if calls and members is None:
            # an array element is the factory's by position, never by the local's name
            members = _js_array_slots(pattern)
        source_call = ""
        if members is not None:
            source_call = chain if chain is not None else _js_factory_expr(code, call) if call else ""
        renamed = {local: key for local, key in (members or {}).items() if local in names}
        # a renamed local is not the factory's own declaration, whatever it is called
        own = names - renamed.keys()
        yield own - declares(factory) if factory else own, end, source_call
        for local, key in renamed.items():
            yield frozenset({local}), end, f"{source_call}#{key}" if source_call else ""
    for decl in (_JS_PICKED_DECL, _JS_CHOICE_DECL):
        for m in _js_matches(decl, code, starts):
            if _own_pick(m.group("value"), m.group("n")):
                yield frozenset({m.group("n")}), m.end(), ""
    if starts is not None:
        return
    late = _js_late_locals(code)
    for n, declared_at in _js_late_decls(code)[0]:
        values = late.get(n)
        if not values or -1 in values:
            continue
        for at in values:
            if call := _JS_CALL_AT.match(code, at):
                end = _whole_call(code, call.start("call"))
                if (end < 0 and _js_chained_call(code, at) is None) or (
                    end >= 0 and _function_literal(code[call.start("call") : end])
                ):
                    break
            elif _js_chained_call(code, at) is None and not _JS_NOTHING_AT.match(code, at):
                picked = _JS_PICKED_AT.match(code, at) or _JS_CHOICE_AT.match(code, at)
                if not picked or not _own_pick(picked.group("value"), n):
                    break
        else:
            yield frozenset({n}), declared_at, ""


def js_local_value_scopes(code: str, declares: Callable[[str], frozenset[str]] | None = None) -> list[_JsScope]:
    """Scopes, shaped as `js_param_scopes`, of the locals that hold a value of their own (`_js_bound_values`): a
    bare `done()` in the declaring block runs that value, never a repo function of the name. `declares` is the whole
    file's `js_factory_lookup` when `code` is one unit of it. Names destructured from a factory carry `=factory` as
    their scope's head (`js_factory_of`)."""
    blocks = sorted(_brace_closes(code).items())
    around: list[int] = []  # closing offsets of the blocks open at the declaration, innermost last
    opened = 0
    out: list[_JsScope] = []
    values = _js_bound_values(code, declares or js_factory_lookup(code))
    for names, at, factory in sorted(values, key=lambda v: v[1]):
        while opened < len(blocks) and blocks[opened][0] < at:
            while around and around[-1] <= blocks[opened][0]:
                around.pop()
            around.append(blocks[opened][1])
            opened += 1
        # blocks nest: whatever closed before the declaration sits above every block still around it
        while around and around[-1] <= at:
            around.pop()
        end = around[-1] if around else len(code)
        out.append((names, at, end, "=" + factory if factory else ""))
    return out


def js_factory_of(code: str, name: str, scopes: list[_JsScope]) -> str:
    """The factory whose destructure binds `name` at every bare `name(` in `code` (the innermost scope answers), or
    "": a parameter, another value or two factories."""
    spans = [(start, end, head) for bound, start, end, head in scopes if name in bound]
    heads: set[str] = set()
    for m in re.finditer(r"(?<![\w$.])" + re.escape(name) + r"[ \t]{0,40}(?:\?\.)?\(", code):
        covering = [(start, head) for start, end, head in spans if start <= m.start() <= end]
        if not covering:
            return ""
        heads.add(max(covering)[1])
    head = heads.pop() if len(heads) == 1 else ""
    return head[1:] if head.startswith("=") else ""


# a declaration written at column 0, which no block holds
_JS_MODULE_DECL = re.compile(r"^(?:export[ \t]{1,8}+)?+(?=(?:const|let|var)[ \t])", re.MULTILINE)


def js_module_values(code: str, declares: Callable[[str], frozenset[str]] | None = None) -> dict[str, str]:
    """name -> the factory it is destructured from (or ""), for the names a whole file declares at module level (column 0) with a value of their own (`const done = a || b`):
    a bare `done()` in any of the file's units runs that value, unless the file also has a function of the name.
    Only those declarations are read, so the pass costs no more than one scan of the file."""
    starts = [m.end() for m in _JS_MODULE_DECL.finditer(code)]
    values = _js_bound_values(code, declares or js_factory_lookup(code), starts)
    return {name: factory for names, _, factory in values for name in names}


# `this.s = `: a field assignment
_JS_FIELD_ASSIGN = re.compile(r"(?<![\w$.])this\.(?P<n>" + _TS_IDENT + r")[ \t]{0,40}+(?P<op>\|\||&&|\?\?)?=(?![=>])")


def js_field_call_heads(code: str) -> dict[str, str]:
    """Field name -> the head of the call that makes it (`this.s = net.connect(80)` -> `net`), when every
    `this.s =` in the file is such a call with one head, or `null` / `undefined`."""
    made: dict[str, set[str]] = {}
    for m in _JS_FIELD_ASSIGN.finditer(code):
        heads = made.setdefault(m.group("n"), set())
        call = None if m.group("op") else _JS_CALL_AT.match(code, m.end())
        if call and _whole_call(code, call.start("call")) >= 0:
            heads.add(call.group("head"))
        elif m.group("op") or not _JS_NOTHING_AT.match(code, m.end()):
            heads.add("")
    return {n: next(iter(q)) for n, q in made.items() if len(q) == 1 and "" not in q}


def js_call_result_heads(code: str, receivers: Iterable[str]) -> dict[str, str]:
    """Receiver -> the head of the call that made it (`const s = net.connect(80)` -> `net`), when every declaration
    of the name in the unit is such a call with one head, or its one `let s;` is only ever assigned such calls."""
    heads: dict[str, list[str]] = {}
    for m, _args in _js_call_results(code):
        heads.setdefault(m.group("n"), []).append(m.group("head"))
    declared = _JS_ANY_DECL.findall(code)
    out = {
        r: heads[r][0]
        for r in receivers
        if r in heads and len(set(heads[r])) == 1 and declared.count(r) == len(heads[r])
    }
    late = _js_late_locals(code)
    for r in receivers:
        made: set[str] = set()
        for at in late.get(r, ()):
            call = _JS_CALL_AT.match(code, at) if at >= 0 else None
            if call and _whole_call(code, call.start("call")) >= 0:
                made.add(call.group("head"))
            elif at < 0 or not _JS_NOTHING_AT.match(code, at):
                made.add("")
        if len(made) == 1 and "" not in made:
            out[r] = next(iter(made))
    return out


# `s: net.Socket`, `s = new net.Socket(`: the namespace in front of a written type
_TS_QUALIFIED = re.compile(
    r"(?<![\w$.])(?P<n>" + _TS_IDENT + r")[ \t]{0,40}[?!]?[ \t]{0,40}"
    r"(?::[ \t]{0,40}|=[ \t]{0,40}new[ \t]{1,40})(?P<q>" + _TS_IDENT + r")\."
    r"(?:" + _TS_IDENT + r"\.){0,3}(?P<t>[A-Z][\w$]{0,127})"
)


def js_type_namespaces(code: str, typed: dict[str, str]) -> dict[str, str]:
    """Receiver -> the namespace its class in `typed` was written under (`new net.Socket()` -> `net`)."""
    return {m.group("n"): m.group("q") for m in _TS_QUALIFIED.finditer(code) if typed.get(m.group("n")) == m.group("t")}


# ------------------------------------------------------------------------------
# #11127: Scala. A unit's own parameters and bindings, then the members of the class around it
# ------------------------------------------------------------------------------
_SCALA_HEAD = re.compile(r"(?<![\w.$`])(?P<k>class|trait|object|enum)[ \t]{1,40}(?P<n>" + NAME + r")")
_SCALA_ANNOTATION = r"(?:@[\w.]{1,100}(?:\([^()\n]{0,200}\))?[ \t\n]{1,40}){0,4}"
_SCALA_MODIFIERS = (
    r"(?:(?:private|protected|final|override|implicit|using|lazy|inline)(?:\[[\w.]{1,100}\])?[ \t\n]{1,40}){0,5}"
)
_SCALA_HEAD_WORD = re.compile(r"@[\w.]{1,100}|(?:private|protected)(?:\[[\w.]{1,100}\])?")
_SCALA_CLAUSE = re.compile(r"(?:extends|with|derives)\b|,")
_SCALA_PARAM = re.compile(
    r"(?<=[(,])\s{0,200}"
    + _SCALA_ANNOTATION
    + _SCALA_MODIFIERS
    + r"(?:va[lr][ \t\n]{1,40})?(?P<n>"
    + NAME
    + r")\s{0,40}:"
)
_SCALA_MEMBER = re.compile(
    r"(?<![^ \t\n{])" + _SCALA_ANNOTATION + _SCALA_MODIFIERS + r"va[lr][ \t]{1,40}(?P<n>" + NAME + r")[ \t]{0,40}"
)
# `T`, `E2`: a type variable by convention (call_resolver._TYPE_PARAMETER)
_SCALA_TYPE_VARIABLE = re.compile(r"[A-Z][0-9]?\Z")
_SCALA_TYPE = re.compile(r"\s{0,200}(?:=>[ \t\n]{0,40})?(?P<t>" + NAME + r"(?:\." + NAME + r"){0,8})")
_SCALA_NEW = re.compile(r"\s{0,200}=\s{0,200}new[ \t]{1,40}")
_SCALA_ANNOTATED = re.compile(r"(?<![\w.$`])(?P<case>case[ \t]{1,40})?(?P<n>" + NAME + r")[ \t]{0,40}:(?![:=])")
_SCALA_VAL = re.compile(r"(?<![\w.$`])va[lr][ \t]{1,40}(?P<n>" + NAME + r")(?![\w$])(?![ \t]{0,40}:)")
# names a lambda, a generator or a pattern binds without a written type
_SCALA_ARROW = re.compile(r"(?<![\w.$`])(?P<n>" + NAME + r")[ \t]{0,40}(?:=>|<-)")
_SCALA_TUPLE_ARROW = re.compile(r"\((?P<in>[^()\n]{0,200})\)[ \t]{0,40}(?:=>|<-)")
_SCALA_CASE = re.compile(r"(?<![\w.$`])case[ \t](?P<in>[^\n=]{0,200})=>")
_SCALA_WORD = re.compile(r"(?<![\w.$`:])(?P<n>" + NAME + r")(?![\w$])(?![ \t]{0,40}[:(.])")
_SCALA_ALIAS = re.compile(r"(?<![\w.$`])type[ \t]{1,40}(?P<n>" + NAME + r")")
_SCALA_IMPLICIT = re.compile(r"(?<![\w.$`])implicit[ \t]{1,40}(?:final[ \t]{1,40})?\Z")
_SCALA_EXTENSION = re.compile(r"^[ \t]{0,200}extension(?=[ \t]{0,40}[\[(])", re.M)


class ScalaClass(NamedTuple):
    start: int
    end: int
    name: str
    kind: str
    fields: dict[str, str]  # member -> written class, "" where the scan cannot name one
    type_names: frozenset[str]


class ScalaIndex(NamedTuple):
    classes: list[ScalaClass]
    enrichments: list[tuple[int, int]]  # `implicit class` bodies and `extension` blocks
    aliases: frozenset[str]


def _scala_type(text: str, pos: int, hidden: frozenset[str], pattern: bool = False) -> str:
    """The class a type written at `pos` names, or "" (function, vararg, qualified or a type variable).

    A by-name `=> T` parameter is a `T` where it is used."""
    m = _SCALA_TYPE.match(text, pos)
    if m is None:
        return ""
    name, end = m.group("t"), m.end()
    if text[end : end + 1] == "[" and (end := _close(text, end)) < 0:
        return ""
    after = text[end : end + 40].lstrip(" \t")
    if after.startswith(("*", "#", "?=>")) or (after.startswith("=>") and not pattern):
        return ""
    if "." in name or name in hidden or _SCALA_TYPE_VARIABLE.match(name):
        return ""
    return name


def _scala_constructed(text: str, pos: int, hidden: frozenset[str]) -> str:
    """`T` for `= new T[..](..)` at `pos` with nothing called on the new object, else ""."""
    made = _SCALA_NEW.match(text, pos)
    m = _SCALA_TYPE.match(text, made.end()) if made else None
    if m is None or "." in m.group("t") or m.group("t") in hidden:
        return ""
    end = m.end()
    while text[end : end + 1] in ("[", "("):
        if (end := _close(text, end)) < 0:
            return ""
    return "" if text[end : end + 40].lstrip().startswith(".") else m.group("t")


def _scala_block_end(text: str, start: int) -> int:
    """Where the indented block under the line holding `start` ends."""
    bol = text.rfind("\n", 0, start) + 1
    base = len(text[bol : start + 1]) - len(text[bol : start + 1].lstrip(" \t"))
    pos = text.find("\n", start)
    for _ in range(4000):
        if pos < 0:
            break
        end = text.find("\n", pos + 1)
        line = text[pos + 1 : end if end >= 0 else len(text)]
        if line.strip() and len(line) - len(line.lstrip(" \t")) <= base:
            return pos + 1
        pos = end
    return len(text)


def _scala_body(text: str, pos: int, closes: dict[int, int]) -> tuple[int, int]:
    """(start, end) of the body after a class header's parameters at `pos`, `extends` clause read; (-1, -1) for none."""
    k, limit = pos, min(len(text), pos + 2000)
    while k < limit:
        ch = text[k]
        if ch in "([":
            if (k := _close(text, k)) < 0:
                break
            continue
        if ch == "{":
            return (k + 1, closes[k] - 1) if k in closes else (-1, -1)
        if ch == ":" and not text[k + 1 : k + 40].split("\n", 1)[0].strip():
            return k + 1, _scala_block_end(text, k)
        if ch in ";}=":
            break
        if ch == "\n":
            rest = text[k : k + 200].lstrip()
            if not (
                rest.startswith("{")
                or _SCALA_CLAUSE.match(rest)
                or text[:k].rstrip().endswith((",", "extends", "with"))
            ):
                break
        k += 1
    return -1, -1


def _scala_members(text: str, lo: int, hi: int, hidden: frozenset[str]) -> _Found:
    """The `val` / `var` members written directly in the body `text[lo:hi]`, not in a method or a nested class."""
    found: _Found = {}
    depth, indent, pos = 0, -1, lo
    for line in text[lo:hi].split("\n"):
        code = line.lstrip(" \t")
        width = len(line) - len(code)
        opening = pos == lo  # `class A { val x: T }`: on the brace's own line
        if code and not opening and indent < 0 and depth == 0:
            indent = width
        if depth == 0 and (opening or width == indent) and (m := _SCALA_MEMBER.match(text, pos + width, hi)):
            if text[m.end() : m.end() + 1] == ":":
                _note(found, m.group("n"), _scala_type(text, m.end() + 1, hidden))
            else:
                _note(found, m.group("n"), _scala_constructed(text, m.end(), hidden))
        depth += line.count("{") - line.count("}")
        pos += len(line) + 1
    return found


def index_scala_file(text: str) -> ScalaIndex:
    """#11127: one masked file's classes with their parameters and members, and where its enrichments are."""
    closes = _brace_closes(text)
    aliases = frozenset(m.group("n") for m in _SCALA_ALIAS.finditer(text))
    classes: list[ScalaClass] = []
    enrichments: list[tuple[int, int]] = []
    for m in _SCALA_HEAD.finditer(text):
        pos, params, type_names = m.end(), [], set(aliases)
        while True:
            at = pos
            while at < len(text) and text[at] in " \t\r\n":
                at += 1
            opener = text[at : at + 1]
            if opener in ("[", "("):
                if (end := _close(text, at)) < 0:
                    break
                if opener == "(":
                    params.append((at + 1, end - 1))
                else:
                    type_names.update(re.findall(r"(?:\[|,)\s{0,40}[+-]?(" + NAME + r")", text[at:end]))
                pos = end
            elif word := _SCALA_HEAD_WORD.match(text, at):
                pos = word.end()
            else:
                break
        lo, hi = _scala_body(text, pos, closes)
        hidden = frozenset(type_names)
        found: _Found = {}
        for start, stop in params:
            depth, part = 0, start
            for k in range(start, stop + 1):
                ch = text[k] if k < stop else ","
                depth += ch in "([{"
                depth -= ch in ")]}"
                if ch == "," and depth <= 0:
                    if param := _SCALA_PARAM.match(text, part, k):
                        _note(found, param.group("n"), _scala_type(text[:k], param.end(), hidden))
                    part = k + 1
        if lo >= 0:
            for name, cls in _scala_members(text, lo, hi, hidden).items():
                _note(found, name, cls)
        end = max(hi, pos)
        fields = {n: c or "" for n, c in found.items()}
        classes.append(ScalaClass(m.start(), end, m.group("n"), m.group("k"), fields, hidden))
        if _SCALA_IMPLICIT.search(text, max(0, m.start() - 40), m.start()):
            enrichments.append((m.start(), end))
    for m in _SCALA_EXTENSION.finditer(text):
        brace = text.find("{", m.end(), text.find("\n", m.end()) + 1 or len(text))
        enrichments.append((m.start(), closes.get(brace) or _scala_block_end(text, m.end())))
    return ScalaIndex(classes, enrichments, aliases)


def scala_class_field_types(index: ScalaIndex) -> dict[str, dict[str, str]]:
    """Class / trait name -> member -> class, for names one class of the file has (a companion `object` is another)."""
    out: dict[str, dict[str, str]] = {}
    repeated: set[str] = set()
    for c in index.classes:
        if c.kind == "object":
            continue
        if c.name in out:
            repeated.add(c.name)
        out[c.name] = {n: t for n, t in c.fields.items() if t}
    return {n: f for n, f in out.items() if f and n not in repeated}


def scala_receiver_types(text: str, receivers: set[str], index: ScalaIndex, start: int) -> dict[str, str]:
    """#11127: receiver -> class for the unit `text` (masked) beginning at `start` of the indexed file.

    The unit's own parameters and bindings win, a name it binds with no readable type maps to "", and any other
    name (or `this.x`) is a member of a class around the unit."""
    around = sorted((c for c in index.classes if c.start <= start < c.end), key=lambda c: -c.start)
    hidden = index.aliases.union(*(c.type_names for c in around))
    if m := re.match(r"[^(=\n]{0,300}\[", text):
        head = text[m.end() - 1 : _close(text, m.end() - 1)]
        hidden |= frozenset(re.findall(r"(?:\[|,)\s{0,40}[+-]?(" + NAME + r")", head))
    local: _Found = {}
    for m in _SCALA_ANNOTATED.finditer(text):
        if m.group("n") in receivers:
            _note(local, m.group("n"), _scala_type(text, m.end(), hidden, pattern=bool(m.group("case"))))
    for m in _SCALA_VAL.finditer(text):
        if m.group("n") in receivers:
            _note(local, m.group("n"), _scala_constructed(text, m.end(), hidden))
    bare = {m.group("n") for m in _SCALA_ARROW.finditer(text)}
    for pattern in (_SCALA_TUPLE_ARROW, _SCALA_CASE):
        for m in pattern.finditer(text):
            bare.update(w.group("n") for w in _SCALA_WORD.finditer(m.group("in")))
    for name in bare & receivers:
        if name[:1].islower():
            local.setdefault(name, "")
    out: dict[str, str] = {}
    for r in receivers:
        if r.startswith("this."):
            if around and r[5:] in around[0].fields:
                out[r] = around[0].fields[r[5:]]
        elif r in local:
            out[r] = local[r] or ""
        else:
            for c in around:
                if r in c.fields:
                    out[r] = c.fields[r]
                    break
    return out


# ------------------------------------------------------------------------------
# #11127: Dart. A parameter, local, field or getter written `Repo x`, or a `final x = Repo(..);` construction.
# The text is comment-stripped and literal-shielded, so offsets match the file's.
_DART_GENERIC = r"(?:<[^;{}()=]{0,200}>)?"
_DART_DECLARED = re.compile(
    r"(?<![\w$.])(?P<t>(?:" + NAME + r"\.){0,2}" + NAME + r")" + _DART_GENERIC + r"\??[ \t\r\n]{1,40}"
    r"(?:get[ \t]{1,20})?(?P<n>" + NAME + r")(?=[ \t\r\n]{0,40}(?:[;=,)\]}:{]|in\b|when\b))"
)
_DART_BOUND = re.compile(
    r"\b(?:var|final|const)[ \t\r\n]{1,40}(?P<n>" + NAME + r")(?=[ \t\r\n]{0,40}(?P<next>[=;,)]|in\b))"
)
_DART_CONSTRUCTED = re.compile(
    r"[ \t\r\n]{0,40}=[ \t\r\n]{0,40}(?:(?:new|const)[ \t\r\n]{1,40})?(?P<t>" + NAME + r")" + _DART_GENERIC + r"\("
)
_DART_CLOSURE = re.compile(r"\((?P<in>[^()]{0,300})\)[ \t\r\n]{0,40}(?:(?:async|sync)\*?[ \t\r\n]{0,40})?(?:=>|\{)")
_DART_STATEMENT_HEAD = re.compile(r"(?<![\w$])(?:if|while|switch|for)[ \t\r\n]{0,8}\Z")
_DART_CLASS = re.compile(
    r"(?<![\w$.])(?:mixin[ \t\r\n]{1,40}class|class|mixin|enum|extension[ \t\r\n]{1,40}type(?:[ \t]{1,8}const)?)"
    r"[ \t\r\n]{1,40}(?P<n>" + NAME + r")(?P<head>[^;{=]{0,400})\{"
)
_DART_EXTENSION = re.compile(r"(?<![\w$.])extension(?![ \t\r\n]{1,40}type\b)\b[^;{=]{0,300}\{")
_DART_TYPEDEF = re.compile(r"(?<![\w$.])typedef[ \t\r\n]{1,40}(?P<n>" + NAME + r")(?=[ \t\r\n<=])")
_DART_TYPE_PARAMS = re.compile(r"(?:<|,)[ \t\r\n]{0,40}(?P<n>" + NAME + r")")
# The core types no repo declares: a value of one is a library object
_DART_CORE_TYPES = frozenset({"int", "double", "num", "bool"})


class DartClass(NamedTuple):
    name: str
    start: int
    end: int
    fields: dict[str, str]  # member -> its class, "" when the text does not say
    hidden: frozenset[str]  # type parameters


class DartIndex(NamedTuple):
    classes: list[DartClass]
    extensions: list[tuple[int, int]]  # `extension .. on T {}` bodies
    aliases: frozenset[str]  # typedef names


def _dart_type(written: str, hidden: frozenset[str]) -> str | None:
    """The class a written type names; "" when it names none the walk can use; None when it is no type at all."""
    if "." in written:
        return ""  # an import prefix: which library's class is not read
    if written in _DART_CORE_TYPES:
        return written
    bare = written.lstrip("_")
    if not bare[:1].isupper():
        return None  # `return x;`, `else y = 1;`
    if len(bare) == 1 or written in hidden or written in ("Object", "Function", "FutureOr"):
        return ""
    return written


def _dart_constructed(text: str, pos: int, hidden: frozenset[str]) -> str:
    """The class of `= Repo(..);` after the name ending at `pos`, else ""."""
    m = _DART_CONSTRUCTED.match(text, pos)
    if not m:
        return ""
    end = _close(text, m.end() - 1)
    if end < 0 or not text[end : end + 40].lstrip().startswith((";", "..")):
        return ""  # `Repo().users`: the value is a member's
    return _dart_type(m.group("t"), hidden) or ""


def _dart_bindings(text: str, hidden: frozenset[str], wanted: set[str] | None) -> _Found:
    found: _Found = {}
    for m in _DART_DECLARED.finditer(text):
        name = m.group("n")
        if wanted is None or name in wanted:
            cls = _dart_type(m.group("t"), hidden)
            if cls is not None:
                _note(found, name, cls)
    for m in _DART_BOUND.finditer(text):
        name = m.group("n")
        if wanted is None or name in wanted:
            if m.group("next") == "=":
                _note(found, name, _dart_constructed(text, m.end("n"), hidden))
            else:
                found.setdefault(name, "")
    return found


def _dart_members(text: str, start: int, end: int) -> str:
    """A class body with method bodies and parenthesised text blanked: what is left declares its members."""
    out: list[str] = []
    braces = parens = 0
    for ch in text[start:end]:
        if ch == "}":
            braces -= 1
        elif ch == ")":
            parens -= 1
        out.append(ch if braces <= 0 and parens <= 0 else " ")
        if ch == "{":
            braces += 1
        elif ch == "(":
            parens += 1
    return "".join(out)


def index_dart_file(text: str) -> DartIndex:
    """Every class of one file with its members, and where its extensions are."""
    closes = _brace_closes(text)
    aliases = frozenset(m.group("n") for m in _DART_TYPEDEF.finditer(text))
    classes: list[DartClass] = []
    done = 0
    for m in _DART_CLASS.finditer(text):
        end = closes.get(m.end() - 1)
        if end is None or m.start() < done:  # Dart nests no class: skipping one inside keeps the pass linear
            continue
        done = end
        head = m.group("head").lstrip()
        params = head[: _close(head, 0)] if head.startswith("<") else ""
        hidden = aliases | frozenset(p.group("n") for p in _DART_TYPE_PARAMS.finditer(params))
        found = _dart_bindings(_dart_members(text, m.end(), end - 1), hidden, None)
        classes.append(DartClass(m.group("n"), m.start(), end, {n: t or "" for n, t in found.items()}, hidden))
    extensions = [(m.start(), closes[m.end() - 1]) for m in _DART_EXTENSION.finditer(text) if m.end() - 1 in closes]
    return DartIndex(classes, extensions, aliases)


def dart_class_field_types(index: DartIndex) -> dict[str, dict[str, str]]:
    """Class name -> member -> class."""
    out = {c.name: {n: t for n, t in c.fields.items() if t} for c in index.classes}
    return {n: f for n, f in out.items() if f}


def dart_receiver_types(text: str, receivers: set[str], index: DartIndex, start: int) -> dict[str, str]:
    """#11127: receiver -> class for the unit `text` (shielded) beginning at `start` of the indexed file.

    The unit's own parameters and locals win, a name it binds with no readable type maps to "", and any other
    name (or `this.x`) is a member of the class around the unit."""
    around = next((c for c in index.classes if c.start <= start < c.end), None)
    hidden = index.aliases | (around.hidden if around else frozenset())
    local = _dart_bindings(text, hidden, receivers)
    for m in _DART_CLOSURE.finditer(text):
        if _DART_STATEMENT_HEAD.search(text, max(0, m.start() - 16), m.start()):
            continue
        for part in m.group("in").split(","):
            name = part.strip()
            if name in receivers:
                local.setdefault(name, "")  # an untyped closure parameter or `catch (e)`
    out: dict[str, str] = {}
    for r in receivers:
        if r.startswith("this."):
            if around and r[5:] in around.fields:
                out[r] = around.fields[r[5:]]
        elif r in local:
            out[r] = local[r] or ""
        elif around and r in around.fields:
            out[r] = around.fields[r]
    return out


# #11127: PHP. A variable has no declared type, so a receiver is what its unit's parameters, `new` expressions and
# `catch` clauses say; `$this->x` / `self::$x` is what the class around the unit declares, promotes or constructs.
_PHP_USE = re.compile(r"^[ \t]{0,40}use[ \t]{1,8}(?!function\b|const\b)(?P<body>[^;(\s][^;(]{0,600});", re.M)
_PHP_SIGNATURE = re.compile(r"\b(?:function\b[^(){};$]{0,200}|fn[ \t]{0,8}&?[ \t]{0,8})\(")
_PHP_MODIFIERS = re.compile(r"\b(?:public|protected|private|readonly|static|final|var)\b(?:\(set\))?")
_PHP_VARIABLE = re.compile(r"\$(?P<n>\w+)")
_PHP_CATCH = re.compile(r"\bcatch[ \t]{0,8}\((?P<t>[^()$]{1,300})\$(?P<n>\w+)")
_PHP_ASSIGNED = re.compile(r"(?<![\w>:$])\$(?P<n>\w+)\s{0,40}(?:\?\?|[-+*/.%|&^])?=(?![=>])")
_PHP_FIELD_ASSIGNED = re.compile(r"\$this\s{0,8}->\s{0,8}(?P<n>\w+)\s{0,40}(?:\?\?|[-+*/.%|&^])?=(?![=>])")
_PHP_CONSTRUCTED = re.compile(r"\s{0,40}new\s{1,8}(?P<t>\\?[A-Za-z_][\w\\]{0,200})\s{0,8}(?P<open>\()?")
_PHP_NULL = re.compile(r"\s{0,40}null\s{0,8}[;,)]", re.I)
_PHP_FORWARDED = re.compile(r"\s{0,40}\$(?P<n>\w+)\s{0,8};")
# names bound with no readable type: `foreach (.. as $k => $v)`, `global $x`, `static $x`, `[$a, $b] = ..`
_PHP_LOOPED = re.compile(
    r"\bas\s{1,8}(?:&?\$\w+\s{0,8}=>\s{0,8})?&?\$(?P<n>\w+)|\b(?:global|static)\s{1,8}\$(?P<m>\w+)"
)
_PHP_DESTRUCTURED = re.compile(r"(?:\blist\s{0,8}\(|(?<![\w\])>])\[)(?P<in>[^\[\]();]{0,300})[\])]\s{0,8}=(?![=>])")
_PHP_CLASS = re.compile(r"(?<![:>$\w])(?:class|trait|interface|enum)\b(?:\s{1,8}(?P<n>\w+))?[^{};]{0,500}\{")
_PHP_PROPERTY = re.compile(
    r"\b(?:public|protected|private|readonly|static|final|var)\b(?P<t>[^;=(){}$,]{0,200})\$(?P<n>\w+)"
)
_PHP_NO_CLASS = frozenset(
    "array bool callable false float int iterable mixed never null object parent resource string true void".split()  # noqa: SIM905
)


# `@var T`, `@var T $x` in a comment: the type is written for a name that carries none
_PHP_VAR_DOC = re.compile(
    r"(?:/\*|^[ \t]{0,80}\*)[^\n]{0,200}?@var[ \t]{1,8}(?P<t>[^\s*$<]{1,200}(?:<[^\n<>$*]{0,150}>(?:\|[^\s*$<]{1,100})?)?)"
    r"(?:[ \t]{1,8}&?\$(?P<n>\w+))?",
    re.M,
)
# `@param T $x` / `@param T ...$x`, and `@return T`, of the docblock above a function
_PHP_PARAM_DOC = re.compile(
    r"@param[ \t]{1,8}(?P<t>[^\s*$<]{1,200}(?:<[^\n<>$*]{0,150}>(?:\|[^\s*$<]{1,100})?)?)[ \t]{1,8}&?(?P<dots>\.\.\.)?\$(?P<n>\w+)"
)
_PHP_RETURN_DOC = re.compile(
    r"@return[ \t]{1,8}(?P<t>\$this\b|[^\s*$<]{1,200}(?:<[^\n<>$*]{0,150}>(?:\|[^\s*$<]{1,100})?)?)"
)
# a docblock's own names (`@template T`, `@phpstan-type Row`) are no classes
_PHP_TEMPLATE = re.compile(
    r"@(?:phpstan-|psalm-)?(?:template(?:-covariant|-contravariant)?|type|import-type)[ \t]{1,8}(?P<n>\w+)"
)
_PHP_GENERIC = re.compile(r"\\?(?P<name>[\w\\-]{1,200})<(?P<args>[^<>]{1,150})>")
# the generics a `foreach` walks by value, with any `*Collection`; another generic says nothing about its elements
_PHP_ITERABLES = frozenset(
    "array list non-empty-array non-empty-list iterable Traversable Iterator IteratorAggregate ArrayIterator "  # noqa: SIM905
    "ArrayObject Enumerable".split()
)
_PHP_DOC_HEADER = re.compile(r"\bfunction[ \t\r\n]{1,8}&?[ \t]{0,8}(?P<n>\w+)[ \t\r\n]{0,8}\(")
_PHP_BETWEEN = re.compile(r"#\[[^\n#]{0,300}\]|\b(?:public|protected|private|static|final|abstract)\b")
# `foreach ($xs as $x)` / `foreach ($this->xs as $k => $x)` / `foreach ($this->xs() as $x)`: the element of a
# collection whose element is written
_PHP_FOREACH = re.compile(
    r"\bforeach[ \t\r\n]{0,8}\([ \t\r\n]{0,8}(?:(?:\$this[ \t]{0,8}->|self::\$|static::\$)[ \t]{0,8}"
    r"(?P<prop>\w+)|(?:\$this[ \t]{0,8}->|self::|static::)[ \t]{0,8}(?P<call>\w+)\([^()\n]{0,200}\)|\$(?P<src>\w+))[ \t\r\n]{1,8}as[ \t\r\n]{1,8}(?:&?\$\w+[ \t]{0,8}=>[ \t]{0,8})?&?\$(?P<v>\w+)"
)
# a variable, `$this->x` or `self::$x` under an `instanceof`
_PHP_INSTANCEOF = re.compile(
    r"\$(?P<n>(?:this[ \t]{0,8}->[ \t]{0,8})?\w+)[ \t\r\n]{1,8}instanceof[ \t\r\n]{1,8}(?P<t>\\?[A-Za-z_][\w\\]{0,200})"
)
_PHP_STATIC_PREFIX = re.compile(r"(?:self|static)::\Z")
# `match (true) {` / `switch (true) {`: each arm is its own condition
_PHP_ARMS = re.compile(
    r"\b(?P<kind>match|switch)[ \t\r\n]{0,8}\([ \t\r\n]{0,8}true[ \t\r\n]{0,8}\)[ \t\r\n]{0,8}\{", re.I
)
_PHP_NEXT_CASE = re.compile(r"\b(?:case|default)\b")
_PHP_CONDITION = re.compile(r"\b(?:if|elseif|while|assert)[ \t\r\n]{0,8}\(")
_PHP_LEAVES = re.compile(r"(?:\A|[;{}])\s{0,200}(?:return|throw|continue|break|exit|die)\b[^;{}]{0,500};\s{0,200}\Z")
# a property assigned a call on the class itself: its type is that method's return type
_PHP_OWN_FACTORY = re.compile(r"(?:\$this->|self::|static::)(?P<n>\w+)\(")
# a property assigned another class's static call: the resolver reads that method's return type
_PHP_STATIC_FACTORY = re.compile(r"\s{0,40}(?P<c>\\?[A-Za-z_][\w\\]{0,200})::(?P<m>\w+)\(")
# what a docblock with no name is written for: the property or the local after it
_PHP_ATTRIBUTE = re.compile(r"\s{0,200}#\[[^\n#]{0,300}\]")  # skipped one at a time: a repeated group times ReDoS out
_PHP_DOCUMENTED = re.compile(
    r"\s{0,200}(?P<mod>(?:(?:public|protected|private|readonly|static|final|var)\b"
    r"(?:\(set\))?\s{0,8}){0,4})(?:[?\\\w|]{1,200}\s{1,8})?&?\$(?:this\s{0,8}->\s{0,8}(?P<prop>\w+)|(?P<n>\w+))"
)
_PHP_DOC_NO_CLASS = frozenset("boolean class-string double integer list number numeric real scalar".split())  # noqa: SIM905
# `(new X(..))->m()`, and PHP 8.4's `new X(..)->m()`
_PHP_NEW_NAME = re.compile(r"new\s{1,8}(?P<t>\\?[A-Za-z_][\w\\]{0,200})\s{0,8}(?=\(|\Z)")


class PhpClass(NamedTuple):
    name: str
    start: int
    end: int
    fields: dict[str, str]  # property -> `Class` / `Class|use\Path`, "" when the text does not say
    elements: dict[str, str]  # collection property (or `method()` returning one) -> the class of its elements


class PhpIndex(NamedTuple):
    classes: list[PhpClass]
    uses: dict[str, str]  # local class name -> the path its `use` line writes
    templates: frozenset[str]


def _php_uses(text: str) -> dict[str, str]:
    uses: dict[str, str] = {}
    for m in _PHP_USE.finditer(text):
        body = m.group("body")
        prefix, brace, inside = body.partition("{")
        if not brace:
            prefix, inside = "", body
        for item in inside.rstrip(" \t\r\n}").split(","):
            words = item.split()
            if not words or words[0] in ("function", "const"):
                continue
            path = (prefix.strip() + words[0]).lstrip("\\")
            if "\\" in path:  # a one-part `use T;` in a class body is a trait, not an import
                uses[words[-1] if len(words) == 3 else path.rsplit("\\", 1)[-1]] = path
    return uses


def _php_type(written: str, owner: str, uses: dict[str, str]) -> str:
    """`Class` (or `Class|use\\Path`) a written type names, else "" (a union, a scalar, a qualified path)."""
    parts = [p.strip() for p in written.strip().lstrip("?").split("|") if p.strip().lower() != "null"]
    if len(parts) != 1 or not parts[0]:
        return ""
    name = parts[0]
    if name.lower() in ("self", "static"):
        return owner
    if name.lower() in _PHP_NO_CLASS or "&" in name or "(" in name:
        return ""
    if "\\" in name:
        # `\A\B` is written in full, `\DateTime` is the global class; a relative `Sub\Name` is not read
        if not name.startswith("\\"):
            return ""
        path = name[1:]
        return f"{path.rsplit(chr(92), 1)[-1]}|{path}" if "\\" in path else path
    used = uses.get(name)
    return f"{used.rsplit(chr(92), 1)[-1]}|{used}" if used else name


def _php_union(written: str) -> list[str]:
    """The `|` members of a docblock type outside its `<..>`, without `null`."""
    parts, depth, last = [], 0, 0
    for i, c in enumerate(written):
        depth += (c == "<") - (c == ">")
        if c == "|" and not depth:
            parts.append(written[last:i])
            last = i + 1
    parts.append(written[last:])
    return [p for p in parts if p.lower() != "null"]


def _php_wrapper(name: str) -> bool:
    leaf = name.rsplit("\\", 1)[-1]
    return leaf in _PHP_ITERABLES or leaf == "Generator" or leaf.endswith("Collection")


def _php_element(written: str) -> str:
    """The element type a docblock writes for a collection (`T[]`, `array<K, T>`, `Collection<int, T>`,
    `Collection|T[]`), else "". Every member of a union is a collection, and those that name an element agree."""
    found = set()
    for part in _php_union(written.lstrip("?")):
        generic = _PHP_GENERIC.fullmatch(part)
        if part.endswith("[]"):
            inner = part[:-2]
        elif generic and _php_wrapper(generic.group("name")):
            args = [a.strip() for a in generic.group("args").split(",")]
            if generic.group("name").rsplit("\\", 1)[-1] == "Generator":
                inner = args[1] if 1 < len(args) <= 4 else ""  # `Generator<K, V, S, R>` yields `V`
            else:
                inner = args[-1] if len(args) <= 2 else ""
            if not inner:
                return ""
        elif _php_wrapper(part):
            continue
        else:
            return ""
        found.add(inner)
    inner = found.pop() if len(found) == 1 else ""
    return "" if any(c in inner for c in "<>[]{}()") or inner.lower() in _PHP_DOC_NO_CLASS else inner


def _php_scalar(written: str, owner: str, uses: dict[str, str]) -> str:
    """The class of a docblock type that names one object, else ""."""
    if any(c in written for c in "<[{(") or written.lower() in _PHP_DOC_NO_CLASS:
        return ""
    return _php_type(written, owner, uses)


def php_docblock(raw: str, name: str, start: int = 0) -> str:
    """The `/** .. */` written above the first `function <name>` at or after `start`, else ""."""
    for m in _PHP_DOC_HEADER.finditer(raw, start):
        if m.group("n") != name:
            continue
        return _php_doc_above(raw, m.start())
    return ""


def _php_doc_above(raw: str, at: int) -> str:
    head = raw[max(0, at - 4000) : at]
    close = head.rfind("*/")
    if close < 0 or _PHP_BETWEEN.sub("", head[close + 2 :]).strip():
        return ""
    opened = head.rfind("/**", 0, close)
    return head[opened : close + 2] if opened >= 0 else ""


def _php_method_elements(raw: str, owner: str, uses: dict[str, str]) -> dict[str, str]:
    """`method()` -> the element class its `@return` names, "" for a method that names none."""
    found: _Found = {}
    for m in _PHP_DOC_HEADER.finditer(raw):
        returned = _PHP_RETURN_DOC.search(_php_doc_above(raw, m.start()))
        element = _php_type(_php_element(returned.group("t")), owner, uses) if returned else ""
        _note(found, m.group("n") + "()", element)
    return {n: t or "" for n, t in found.items()}


def php_doc_return(doc: str, templates: frozenset[str] = frozenset()) -> str:
    """The one class a docblock's `@return` names (`self` for `self` / `static` / `$this`), else ""."""
    m = _PHP_RETURN_DOC.search(doc)
    if not m:
        return ""
    written = "self" if m.group("t") == "$this" else m.group("t")
    name = _php_scalar(written, "self", {}).rsplit("\\", 1)[-1]
    return "" if name in templates else name


def _php_doc_params(doc: str, owner: str, uses: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """(param -> class, param -> element class) of a docblock's `@param` lines."""
    scalars: dict[str, str] = {}
    elements: dict[str, str] = {}
    for m in _PHP_PARAM_DOC.finditer(doc):
        written, name = m.group("t"), m.group("n")
        if m.group("dots"):
            element = _php_scalar(written, owner, uses)
        else:
            scalars[name] = _php_scalar(written, owner, uses)
            element = _php_type(_php_element(written), owner, uses)
        if element:
            elements[name] = element
    return scalars, elements


def _php_params(
    text: str, opened: int, owner: str, uses: dict[str, str]
) -> Iterator[tuple[str, str, bool, str | None]]:
    """(name, class, promoted, variadic element class or None) for each parameter of the list at `opened`."""
    end = _close(text, opened)
    if end < 0:
        return
    depth, last = 0, opened + 1
    for i in range(opened + 1, end):
        ch = text[i]
        depth += 1 if ch in "([{" else -1 if ch in ")]}" else 0
        if (ch == "," and depth == 0) or i == end - 1:
            part = text[last : i + 1].rstrip(",)")
            last = i + 1
            v = _PHP_VARIABLE.search(part)
            if v:
                head = part[: v.start()]
                written = _PHP_MODIFIERS.sub(" ", head).strip()
                variadic = written.endswith("...")
                written = written.rstrip(".& \t\r\n")
                cls = _php_type(written.rstrip(".& \t\r\n"), owner, uses)
                yield (
                    v.group("n"),
                    "" if variadic else cls,
                    bool(_PHP_MODIFIERS.search(head)),
                    cls if variadic else None,
                )


def _php_value(text: str, pos: int, owner: str, uses: dict[str, str]) -> str | None:
    """The class of the value assigned at `pos`: `new T(..)` alone, else "". None for `null`, which names none."""
    if _PHP_NULL.match(text, pos):
        return None
    m = _PHP_CONSTRUCTED.match(text, pos)
    if not m:
        return ""
    end = _close(text, m.start("open")) if m.group("open") else m.end("t")
    if end < 0 or not text[end : end + 40].lstrip().startswith((";", ")", ",")):
        return ""  # `new Repo()->users`: the value is a member's
    return _php_type(m.group("t"), owner, uses)


def _php_factory(body: str, pos: int, owner: str, uses: dict[str, str], raw: str) -> str:
    """The class `$this->make(..)` / `self::make(..)` at `pos` returns, by `make`'s own declaration, else ""."""
    ahead = body[pos : pos + 200]
    pos += len(ahead) - len(ahead.lstrip())
    call = _PHP_OWN_FACTORY.match(body, pos)
    if not call:
        return ""
    end = _close(body, call.end() - 1)
    if end < 0 or not body[end : end + 40].lstrip().startswith(";"):
        return ""  # `$this->make()->users`: the value is a member's
    header = re.search(rf"\bfunction[ \t\r\n]{{1,8}}&?[ \t]{{0,8}}{call.group('n')}[ \t\r\n]{{0,8}}\(", body)
    if not header:
        return ""  # an inherited or magic method
    closed = _close(body, header.end() - 1)
    opened = body.find("{", closed) if closed >= 0 else -1
    stop = _close(body, opened, limit=20000) if opened >= 0 else -1
    method = body[header.start() : stop if stop >= 0 else closed + 200]
    made = extract_return_type("php", method, owner) or php_doc_return(php_docblock(raw, call.group("n")))
    return _php_type(made, owner, uses) if made else ""


def _php_static_factory(body: str, pos: int, owner: str, uses: dict[str, str]) -> str:
    """`Class.make()` (or `Class.make()|use\\Path`) for `Class::make(..)` assigned at `pos`, else "". The class is
    another file's, so the resolver reads `make`'s return type."""
    call = _PHP_STATIC_FACTORY.match(body, pos)
    if not call or call.group("c").lower() in ("self", "static", "parent"):
        return ""
    end = _close(body, call.end() - 1)
    if end < 0 or not body[end : end + 40].lstrip().startswith(";"):
        return ""  # `Repo::make()->users`: the value is a member's
    cls, _, path = _php_type(call.group("c"), owner, uses).partition("|")
    if not cls or "\\" in cls:
        return ""
    return f"{cls}.{call.group('m')}()" + (f"|{path}" if path else "")


def _php_doc_vars(
    raw: str, owner: str, uses: dict[str, str], elements: bool = False
) -> Iterator[tuple[bool, str, str]]:
    """(is a property, name, class) for each `@var` of `raw` naming one class, or with `elements` a collection of one.

    A generic, an array or a shape names no object of the written class, only (perhaps) its elements'."""
    for m in _PHP_VAR_DOC.finditer(raw):
        written = m.group("t")
        cls = _php_type(_php_element(written), owner, uses) if elements else _php_scalar(written, owner, uses)
        close = raw.find("*/", m.end(), m.end() + 2000)
        pos = close + 2
        for _ in range(8 if close >= 0 else 0):
            attribute = _PHP_ATTRIBUTE.match(raw, pos)
            if not attribute:
                break
            pos = attribute.end()
        after = _PHP_DOCUMENTED.match(raw, pos) if close >= 0 else None
        name, held = m.group("n"), (after.group("prop") or after.group("n")) if after else None
        if cls and (name or held):
            is_prop = bool(after and held == (name or held) and (after.group("prop") or after.group("mod")))
            yield is_prop, name or str(held), cls


def php_new_receiver(text: str, pos: int) -> str:
    """#11127: `new X` when the call name at `pos` is written on `(new X(..))->` or `new X(..)->`, else ""."""
    head = text[max(0, pos - 600) : pos].rstrip()
    if not head.endswith("->"):
        return ""
    head = head[:-2].removesuffix("?").rstrip()
    if not head.endswith(")"):
        return ""
    depth = 0
    for i in range(len(head) - 1, -1, -1):
        depth += 1 if head[i] == ")" else -1 if head[i] == "(" else 0
        if depth == 0:
            break
    else:
        return ""
    inside, before = head[i + 1 : -1].strip(), head[:i].rstrip()
    if found := _PHP_NEW_NAME.match(inside):
        end = found.end()
        if end < len(inside) and _close(inside, end) != len(inside):
            return ""  # `(new X() ?: $y)->`, `(new X)->y()`: the value is not the new object
    else:
        start = before.rfind("new")
        found = _PHP_NEW_NAME.match(before, start) if start >= 0 else None
        if (
            not found
            or found.end() != len(before)
            or (start and (before[start - 1].isalnum() or before[start - 1] in "_$>"))
        ):
            return ""
    return "" if found.group("t") == "class" else "new " + found.group("t")


def php_class_field_types(index: PhpIndex) -> dict[str, dict[str, str]]:
    """#11127: class -> property -> type, for the subclasses, trait users and field chains that read it.
    `<property>[]` is the element type of a collection property, `<method>()[]` of what a method returns."""
    found: dict[str, dict[str, str]] = {}
    for c in index.classes:
        elements = {f"{n}[]": t for n, t in c.elements.items() if t and t.partition("|")[0] not in index.templates}
        if c.name and (c.fields or elements):
            found[c.name] = {**c.fields, **elements}
    return found


def index_php_file(text: str, raw: str = "") -> PhpIndex:
    """Every class of one file with its properties, and the file's `use` names. `raw` is the source with its
    comments (line for line with `text`), where `@var` types are written."""
    raw_lines = raw.split("\n")
    uses = _php_uses(text)
    closes = _brace_closes(text)
    classes: list[PhpClass] = []
    for m in _PHP_CLASS.finditer(text):
        end = closes.get(m.end() - 1)
        if end is None:
            continue
        name = m.group("n") or ""
        body = text[m.end() : end - 1]
        members = _dart_members(text, m.end(), end - 1)
        declared = {
            p.group("n"): _php_type(_PHP_MODIFIERS.sub(" ", p.group("t")), name, uses)
            for p in _PHP_PROPERTY.finditer(members)
        }
        first = text.count("\n", 0, m.start())
        written = "\n".join(raw_lines[first : first + text.count("\n", m.start(), end) + 1]) if raw else ""
        ctor, ctor_span = {}, range(0)
        ctor_elements: dict[str, str] = {}
        elements: dict[str, str] = {}
        for s in _PHP_SIGNATURE.finditer(body):
            if "__construct" in s.group(0):
                docs, doc_elements = _php_doc_params(php_docblock(written, "__construct"), name, uses)
                for param, cls, promoted, variadic in _php_params(body, s.end() - 1, name, uses):
                    ctor[param] = cls or ("" if variadic is not None else docs.get(param, ""))
                    element = variadic or doc_elements.get(param, "")
                    if element:
                        ctor_elements[param] = element
                    if promoted:
                        declared[param] = cls
                        if not cls and ctor[param]:
                            declared[param] = ctor[param]
                        if element:
                            elements[param] = element
                opened = body.find("{", s.end())
                ctor_span = range(opened, closes.get(m.end() + opened, 0) - m.end())
                break
        assigned: _Found = {}
        value: str | None
        for a in _PHP_FIELD_ASSIGNED.finditer(body):
            forwarded = _PHP_FORWARDED.match(body, a.end())
            if forwarded and a.start() in ctor_span and forwarded.group("n") in ctor:
                value = ctor[forwarded.group("n")]
                if forwarded.group("n") in ctor_elements:
                    elements[a.group("n")] = ctor_elements[forwarded.group("n")]
            else:
                value = _php_value(body, a.end(), name, uses)
                if value == "":
                    value = _php_factory(body, a.end(), name, uses, written) or _php_static_factory(
                        body, a.end(), name, uses
                    )
            if value is not None:
                _note(assigned, a.group("n"), value)
        fields = {n: t or "" for n, t in assigned.items()}
        fields.update({n: t for n, t in declared.items() if t or n not in fields})  # a declared type wins
        if raw:
            documented: _Found = {}
            for is_prop, prop, cls in _php_doc_vars(written, name, uses):
                if is_prop:
                    _note(documented, prop, cls)
            # a native type wins over the comment, the comment over what an assignment suggests
            fields.update({n: t for n, t in documented.items() if t and not declared.get(n)})
            elements.update({n: t for is_prop, n, t in _php_doc_vars(written, name, uses, elements=True) if is_prop})
            elements.update(_php_method_elements(written, name, uses))
        classes.append(PhpClass(name, m.start(), end, fields, elements))
    templates = frozenset(t.group("n") for t in _PHP_TEMPLATE.finditer(raw))
    return PhpIndex(classes, uses, templates)


def _php_written(receiver: str) -> str:
    """The pattern a receiver (`x`, `this.x`, `self.x`) is written as."""
    head, _, prop = receiver.partition(".")
    if not prop:
        return rf"(?<!::)\${head}(?!\w)"
    if head == "this":
        return rf"\$this[ \t]{{0,8}}->[ \t]{{0,8}}{prop}(?!\w)"
    return rf"(?:self|static)::\${prop}(?!\w)"


def _php_subject_start(text: str, pos: int, receiver: str) -> int:
    """Where `self::$x` begins, for the `$x` at `pos`."""
    if receiver.startswith(("self.", "static.")):
        prefix = _PHP_STATIC_PREFIX.search(text, max(0, pos - 8), pos)
        return prefix.start() if prefix else pos
    return pos


def _php_arm(text: str, begin: int, after_test: int, blocks: list[tuple[re.Match, int]]) -> tuple[int, int] | None:
    """The span a `match (true)` arm or `switch (true)` case runs under the test at `begin`..`after_test`, when
    that test is its whole condition and no earlier case falls into it. `blocks` is each `_PHP_ARMS` and its end."""
    held = next(((m, end) for m, end in reversed(blocks) if m.end() <= begin and end > after_test), None)
    if not held:
        return None
    m, end = held
    head = begin
    while head > m.end() and text[head - 1].isspace():
        head -= 1
    start = after_test
    while start < end - 1 and text[start].isspace():
        start += 1
    if m.group("kind").lower() == "match":
        if not text.startswith("=>", start) or (head > m.end() and text[head - 1] != ","):
            return None
        depth = 0
        for i in range(start + 2, min(end - 1, start + 4000)):
            depth += 1 if text[i] in "([{" else -1 if text[i] in ")]}" else 0
            if text[i] == "," and depth == 0:
                return after_test, i
        return (after_test, end - 1) if end - 1 <= start + 4000 else None  # an arm too long to bound
    if text[start : start + 1] not in (":", ";") or text.startswith("::", start):
        return None
    if not text.endswith("case", m.end(), head):
        return None
    before = text[max(m.end(), head - 800) : head - 4].rstrip()
    if before and not _PHP_LEAVES.search(before):
        return None
    stop = _PHP_NEXT_CASE.search(text, start, end - 1)
    return after_test, stop.start() if stop else end - 1


def _php_narrowed(text: str, receiver: str, owner: str, uses: dict[str, str]) -> str:
    """The class `instanceof` proves for `receiver` (`x`, `this.x`, `self.x`), when every `->` use of it in the unit
    is under that proof: inside `if ($x instanceof T) {..}` or after `&&`, after a guard
    `if (!$x instanceof T) return;`, after `assert($x instanceof T)`, or in its `match (true)` / `switch (true)` arm.
    Two classes, or a later assignment, prove nothing."""
    written = _php_written(receiver)
    subject = re.compile(written)
    tests = [
        m
        for m in _PHP_INSTANCEOF.finditer(text)
        if subject.fullmatch(text, _php_subject_start(text, m.start(), receiver), m.end("n"))
    ]
    if not tests or len({m.group("t") for m in tests}) != 1:
        return ""
    used = [m.start() for m in re.finditer(written + r"[ \t\r\n]{0,40}\??->", text)]
    assigned = re.compile(written + r"\s{0,40}(?:\?\?|[-+*/.%|&^])?=(?![=>])")
    if not used or assigned.search(text, tests[0].start()):
        return ""
    conditions = []
    for c in _PHP_CONDITION.finditer(text):
        end = _close(text, c.end() - 1)
        if end >= 0:
            conditions.append((c, end))
    closes = _brace_closes(text)
    arms = [(m, closes[m.end() - 1]) for m in _PHP_ARMS.finditer(text) if closes.get(m.end() - 1, -1) > 0]
    proven: list[tuple[int, int]] = []
    for test in tests:
        begin = _php_subject_start(text, test.start(), receiver)
        held = next(((c, end) for c, end in reversed(conditions) if c.end() <= begin < end), None)
        before = text[held[0].end() if held else max(0, begin - 200) : begin].rstrip()
        negated = before.endswith(("!", "!("))
        after = text[test.end() : held[1] - 1 if held else test.end() + 200].lstrip(" \t\r\n)")
        if not held:
            if arm := _php_arm(text, begin, test.end(), arms):
                proven.append(arm)
            elif not negated and after.startswith(("&&", "?")):  # `$x instanceof T && $x->ok()`, a ternary
                stop = re.compile(r"[;{]|(?<!:):(?!:)").search(text, test.end())
                proven.append((test.end(), stop.start() if stop else len(text)))
            continue
        condition, end = held
        inside = text[condition.end() : end - 1]
        outer = min(
            (close for opened, close in closes.items() if opened < condition.start() < close), default=len(text)
        )
        body = end
        while body < len(text) and text[body].isspace():
            body += 1
        if text[body : body + 1] == "{":
            stop_at = closes.get(body, -1)
            block = text[body + 1 : stop_at - 1] if stop_at >= 0 else ""
        else:
            stop_at = text.find(";", body) + 1
            block = text[body:stop_at]
        if condition.group(0).startswith("assert"):
            if not negated and "||" not in inside:
                proven.append((test.end(), outer))
        elif negated:
            if "&&" not in inside:
                proven.append((test.end(), end))  # `!$x instanceof T || !$x->ok()`
                if stop_at > 0 and _PHP_LEAVES.search(block):
                    proven.append((stop_at, outer))
        elif "||" not in inside:
            proven.append((test.end(), stop_at if stop_at > 0 else end))
    if not all(any(a <= u < b for a, b in proven) for u in used):
        return ""
    return _php_type(tests[0].group("t"), owner, uses)


def php_receiver_types(
    text: str, receivers: set[str], index: PhpIndex, start: int, raw: str = "", doc: str = ""
) -> dict[str, str]:
    """#11127: receiver -> class for the unit `text` (shielded) beginning at `start` of the indexed file.

    A name the unit binds with no single readable class maps to "". A class a `use` line names also gets
    `@from:<receiver>` (the written path), so the resolver can tell an outside class from a repo namesake."""
    around = next((c for c in reversed(index.classes) if c.start <= start < c.end), None)
    owner = around.name if around else ""
    local: _Found = {}
    doc_params, collections = _php_doc_params(doc, owner, index.uses)
    for s in _PHP_SIGNATURE.finditer(text):
        for name, cls, _, variadic in _php_params(text, s.end() - 1, owner, index.uses):
            _note(local, name, cls or ("" if variadic is not None else doc_params.get(name, "")))
            if variadic:
                collections[name] = variadic
    for m in _PHP_CATCH.finditer(text):
        _note(local, m.group("n"), _php_type(m.group("t"), owner, index.uses))
    for m in _PHP_ASSIGNED.finditer(text):
        value = _php_value(text, m.end(), owner, index.uses)
        if value is not None:
            _note(local, m.group("n"), value)
            collections.pop(m.group("n"), None)  # a reassigned collection no longer holds what `@param` says
    for _, name, cls in _php_doc_vars(raw, owner, index.uses, elements=True):
        collections[name] = cls
    looped: dict[int, str] = {}  # where a `foreach` binds its element -> that element's class
    for m in _PHP_FOREACH.finditer(text):
        source = m.group("src")
        prop = m.group("prop")
        call = m.group("call")
        member = prop or (f"{call}()" if call else "")
        element = collections.get(source) if source else around.elements.get(member) if around else None
        declared = around and (member in around.elements or prop in around.fields)
        if not element and around and member and not declared:
            element = "[]" + member  # a parent's (or trait's) member: the resolver reads its element type
        looped[m.start("v")] = element or ""
    for m in _PHP_LOOPED.finditer(text):
        group = "n" if m.group("n") else "m"
        _note(local, m.group(group), looped.get(m.start(group), ""))
    for m in _PHP_DESTRUCTURED.finditer(text):
        for v in _PHP_VARIABLE.finditer(m.group("in")):
            _note(local, v.group("n"), "")
    documented: _Found = {}
    for is_prop, name, cls in _php_doc_vars(raw, owner, index.uses):
        if not is_prop:
            _note(documented, name, cls)
    for name, noted in documented.items():
        if noted and (
            not local.get(name) or str(local[name]).startswith("[]")
        ):  # the code's own class wins: the comment fills what it leaves unread
            local[name] = noted
    out: dict[str, str] = {}
    for r in receivers:
        head, _, prop = r.partition(".")
        if r.startswith("new "):
            value = _php_type(r[4:], owner, index.uses)
        elif prop and head in ("this", "self", "static"):
            value = _php_narrowed(text, r, owner, index.uses) if prop.isidentifier() else ""
            if not value:
                if not around or prop not in around.fields:
                    continue
                value = around.fields[prop]
        elif narrowed := _php_narrowed(text, r, owner, index.uses) if r.isidentifier() else "":
            value = narrowed
        elif r in local:
            value = local[r]
        else:
            continue
        if value and value.partition("|")[0] in index.templates:
            value = ""
        cls, _, path = (value or "").partition("|")
        out[r] = cls
        if path:
            out[f"@from:{r}"] = path
    return out
