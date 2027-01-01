"""haskell strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

# ==============================================================================
# HASKELL: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #585)
# ==============================================================================
HS_RULES = LANGUAGE_DEFINITIONS["haskell"]["rules"]

_HS_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    # Deepened cases (Issue #1074)
    ("branch", "if x then y else z", "x = 1"),
    ("branch", "case x of", "x = 1"),
    ("branch", "\\cases True -> 1", "x = 1"),
    ("class_start", "data Animal = Dog | Cat", "import Animal"),
    ("class_start", "newtype Wrapper = Wrapper Int", "Wrapper Int"),
    ("class_start", "class (Eq a) => Ord a where", "Ord a"),
    ("class_start", "data Foo = Bar", "Foo = Bar"),
    ("class_start", "type family F a", "F a ="),
    ("func_start", "myFunc :: Int -> Int", "data myFunc ="),
    ("func_start", "(+) :: Num a => a -> a -> a", "module foo"),
    # #1505 (follow-up): "foo x =" is no longer a negative case -- it's the
    # minimal shape of a signature-less equation (`identity x = x`), which
    # args' new group-3 alternative is specifically meant to recognize (see
    # language_standards.py's own comment on that alternative). "data Int"
    # is still a clean negative: "data" is one of the reserved-keyword
    # exclusions the same alternative's negative lookahead rejects.
    ("args", ":: Int -> Int", "data Int"),
    ("args", "\\x y -> x + y", "foo x y"),
    ("args", "@Int", "data Int"),
    # --- Deepened Adversarial Cases ---
    # branch deep
    ("branch", "  | x > 0 = True", "[x | x <- xs]"),
    ("branch", "\\case\n  Nothing -> 0", "casey = 5"),
    ("branch", "\\cases\n  Just x, Nothing -> x", "casesy = 5"),
    ("branch", "if True then 1 else 2", "iffy = 5"),
    ("branch", "MultiWayIf", "MultiWayIfy = 5"),
    # args deep
    ("args", "foo :: {- block comment -}\n  Int -> Int", "foo = bar"),
    ("args", "\\(Foo x) y -> x", "foo x y"),
    ("args", "\\  x   y   ->  x", "email@example.com"),
    ("args", "@String", "data String"),
    ("args", ":: a ⊸ b", ":: !"),
    # func_start deep
    ("func_start", "myFunc' :: Int -> Int", "myFunc ="),
    ("func_start", "(>>=) :: Monad m => m a -> (a -> m b) -> m b", ">>= 5"),
    ("func_start", 'foreign export ccall "foo" foo :: Int -> Int', "foreign imported ccall"),
    ("func_start", "foo {- comment \n comment -} :: Int", "foo {- -} = 5"),
    ("func_start", "foo -- comment \n  :: Int", "foo --\n = 5"),
    ("func_start", 'foreign import ccall safe "sin" c_sin :: Double -> Double', "let :: Int"),
    # class_start deep
    ("class_start", "class (Eq a, Show a) => MyClass a where", "MyClass a"),
    ("class_start", "data {-# UNPACK #-} Foo = Foo", "Foo = Foo"),
    ("class_start", "type State s = StateT s Identity", "typey = 5"),
    ("class_start", "class Monad m => MonadError e m | m -> e where", "MonadError e m"),
    ("class_start", "newtype Identity a = Identity a", "Identity a"),
    ("class_start", "type family F a :: *", "type instance F Int = Bool"),
    ("class_start", "data family D a", "classy = 5"),
    # structural_boundaries deep
    ("structural_boundaries", 'pattern Arrow t1 t2 = App "->" [t1, t2]', "patterny = 5"),
    ("structural_boundaries", "mdo\n  x <- y", "mdoy = 5"),
    ("structural_boundaries", "a %1 -> b", "%10 ->"),
    ("structural_boundaries", "a ⊸ b", "a -> b"),
    ("structural_boundaries", "deriving instance Show a => Show (MyType a)", "domain = 5"),
    ("api", "module MyLib (foo, bar) where", "import MyLib (foo, bar)"),
    ("branch", "if x then y else z", "x = y"),
    ("structural_boundaries", "module Foo where", "mod = 5"),
    # #2869 contract: C1, bare constructors (Just x) are invisible now; fromMaybe/Nothing-> are the forms
    ("safety", "fromMaybe 0 result", "Just x -> x"),
    ("safety_bypasses", "fromJust maybeValue", "fromJustified"),
    ("high_risk_execution", "exitWith (ExitFailure 1)", "exitWithout"),
    ("io", 'contents <- readFile "f.txt"', "readFiles = True"),
    ("state_mutation", "modifyIORef ref (+1)", "modifyIORefs"),
    ("dead_code", "-- data OldType = OldType", "-- just a note"),
    ("doc", "-- | A Haddock doc comment", "-- A regular comment"),
    ("test", 'describe "my suite" $ do', "described = True"),
    ("concurrency", 'forkIO (putStrLn "hi")', "forkedIO = True"),
    ("ui_framework", "import Brick", "import Foo"),
    ("closures", "\\x -> x + 1", "x -> x + 1"),
    ("globals", "counter :: IORef Int\ncounter = unsafePerformIO (newIORef 0)", "counter :: Int"),
    ("decorators", "{-# INLINE foo #-}", "{-# Foo #-}"),
    ("generics", "instance (Show a) => Show (Box a) where", "Show a"),
    ("comprehensions", "[x * 2 | x <- [1..10]]", "[x * 2]"),
    ("scientific", "import Numeric.LinearAlgebra", "import Foo"),
    ("reflection_metaprogramming", "{-# LANGUAGE TemplateHaskell #-}", "{-# LANGUAGE Foo #-}"),
    ("ownership", "-- Author: Jane Doe", "-- Authorized by"),
    ("planned_debt", "-- TODO: refactor this", "-- TODONE"),
    ("fragile_debt", "-- HACK: temporary workaround", "-- HACKATHON"),
    ("spec_exposure", "-- [SPEC-123]", "-- spec sheet"),
    ("ssr_boundaries", "import Yesod", "import Foo"),
    ("events", "import Reactive.Banana (Event)", "import Foo"),
    ("dependency_injection", "config <- ask", "config = x"),
    ("macros", "{-# LANGUAGE OverloadedStrings #-}", "{-# INLINE Foo #-}"),
    ("pointers", "peek ptr", "peeks ptr"),
    ("memory_alloc", "allocaBytes 1024 $ \\p -> f p", "allocaByted = True"),
    ("telemetry", 'logInfo "started"', "logInformed = True"),
    ("debug_prints", 'putStrLn "debug"', 'putStrLns "debug"'),
    ("explicit_casts", "fromIntegral x", "fromIntegrals x"),
    ("panics_and_aborts", "throwIO MyException", "throwIOs"),
    ("thread_sleeps", "threadDelay 1000000", "threadDelayed"),
    ("sync_locks", "takeMVar lock", "takeMVars"),
    # immutability_locks is None since #2772 (immutable by default -- the old rule
    # counted monadic `return`); pinned in test_immutability_locks_contract_2772.py.
    ("cleanup", "hClose handle", "hClosed"),
    ("listeners", "subscribe channel handler", "subscribed"),
    ("test_skip", 'it "should work" $ pending', "pendingWork"),
    ("serialization_parsing", "decode jsonBytes", "decoded"),
    ("regex_execution", "text =~ pattern", "text = pattern"),
    ("time_date_logic", "getCurrentTime", "getCurrentTimes"),
    ("ipc_rpc_bridges", "createProcess someProc", "createProcessed"),
    ("bitwise_ops", "y = shiftL x 2", "y = x + 2"),
    ("encapsulation", "module Data.Vector (Vector, empty, fromList) where", "module MyLib where"),
    ("import", "import qualified Data.Map as Map", "-- import Data.Map"),
]


@pytest.mark.parametrize("signature,positive,negative", _HS_SIMPLE_CASES)
def test_haskell_signature_positive_and_negative(signature, positive, negative):
    pattern = HS_RULES[signature]
    assert pattern is not None, f"haskell's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"haskell {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"haskell {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


def test_haskell_func_start_excludes_type_level_declarations():
    """func_start's negative lookahead must exclude data/type/newtype/class/instance declarations."""
    pattern = HS_RULES["func_start"]
    assert pattern.search("myFunction :: Int -> Int")
    for reserved in ("data", "type", "newtype", "class", "instance"):
        assert not pattern.search(f"{reserved} Foo = Foo"), (
            f"func_start hallucinated on a {reserved!r} type-level declaration"
        )


def test_haskell_class_start_captures_type_name():
    pattern = HS_RULES["class_start"]
    m = pattern.search("data Animal = Dog | Cat")
    assert m is not None
    assert m.group(1) == "Animal"

    m2 = pattern.search("newtype Wrapper = Wrapper Int")
    assert m2 is not None
    assert m2.group(1) == "Wrapper"


def test_haskell_import_dependency_capture():
    dep_pattern = HS_RULES["_dependency_capture"]
    m = dep_pattern.search("import qualified Data.Map as Map")
    assert m is not None
    assert m.group(1) == "Data.Map"


def test_haskell_dead_code_requires_comment_prefix_not_shared_with_func_start():
    """
    Ambiguity check: dead_code and func_start share the literal keywords
    data/type/newtype/class/instance, but dead_code requires a `--` comment
    prefix while func_start's negative lookahead explicitly excludes those
    same words as real declarations -- neither can fire on the other's
    intended input.
    """
    dead_code = HS_RULES["dead_code"]
    func_start = HS_RULES["func_start"]
    assert dead_code.search("-- data OldType = OldType")
    assert not dead_code.search("data OldType = OldType"), "dead_code fired without a comment prefix"
    assert not func_start.search("-- data OldType = OldType"), "func_start hallucinated inside a comment"


def test_haskell_doc_vs_ownership_no_overlap():
    """
    doc's `--\\s*@author` (JSDoc-style tag) and ownership's `--\\s*Author:`
    (Haddock-style field) share the literal word "author" but use different
    conventions and must not cross-fire.
    """
    doc = HS_RULES["doc"]
    ownership = HS_RULES["ownership"]
    assert not doc.search("-- Author: Jane Doe"), "doc incorrectly matched a Haddock Author: field"
    # #2882 C4: the author tag is ownership's in every language; doc counts the Haddock block, not the tag.
    assert not doc.search("-- @author Jane Doe"), "doc must not claim the @author tag"
    m = ownership.search("-- @author Jane Doe")
    assert m and m.group(m.lastindex) == "Jane Doe"


def test_haskell_regex_execution_symbolic_operator_bug():
    """
    Regression test: `=~` used to be inside the shared \\b(...)\\b wrapper.
    \\b requires a word/non-word transition, but neither `=` nor `~` is a
    word character, so `\\b=~\\b` could only match with no surrounding
    whitespace at either edge (e.g. "x=~y") -- never idiomatic Haskell like
    "text =~ pattern" (spaced on both sides, the only way anyone actually
    writes this operator).
    """
    pattern = HS_RULES["regex_execution"]
    assert pattern.search("text =~ pattern"), "Failed to match the idiomatic spaced form of =~"
    assert pattern.search("makeRegex pat")


def test_haskell_bitwise_matches_the_data_bits_operators_8904():
    """#8904: the rule listed `.&&.` and `.||.`, operators Haskell does not have, so Data.Bits' real `.&.` and `.|.` never matched."""
    rule = HS_RULES["bitwise_ops"]
    assert rule.search("x .&. 3")
    assert rule.search("a .|. b")
    assert len(rule.findall("(a .&. m) .|. (b .&. n)")) == 3
    assert rule.search("shiftL x 2") and rule.search("xor a b")  # the intrinsics still count
    assert not rule.search("x .&&. 3") and not rule.search("a .||. b")  # the old, nonexistent spellings
    assert not rule.search("xs ++ ys") and not rule.search("f . g")  # composition and append are not bit operators


def test_haskell_io_is_an_operation_not_the_io_type_8904():
    """#8904: `IO` in a signature is a type, not an operation that moves data ("at its invocation", the io contract); it no longer counts."""
    rule = HS_RULES["io"]
    assert not rule.search("hs_io :: Int -> IO Int")
    assert not rule.search("main :: IO ()")
    assert rule.search("contents <- readFile path")
    assert rule.search("withFile path ReadMode hGetContents")
    assert not rule.search("modifyIORef ref f")  # IORef is a mutable cell, not I/O across the program boundary


@pytest.mark.parametrize("call", ["hGetLine h", "hGetChar h", "hPutStrLn h msg", "getContents", "interact f"])
def test_haskell_io_names_the_console_and_handle_calls_8904(call):
    """#8904 Expected: the io rule is anchored on I/O calls such as `hGetLine`; each is an operation.
    Owner ruling 2026-12-27 (#12170): a console write is debug_prints' alone, so `putStrLn` and `hPutStrLn stderr` left io."""
    rule = HS_RULES["io"]
    assert rule.search(call)
    assert not rule.search("hs_io :: Int -> IO Int")  # the type alone still does not count
    for console in ("putStrLn msg", "putStr msg", "hPutStrLn stderr msg"):
        assert not rule.search(console) and HS_RULES["debug_prints"].search(console)


def _hs_scan(code: str) -> tuple[str, dict[str, dict]]:
    """Run `code` through the real Prism then the extractor: (code stream, {function: hit_vector})."""
    from gitgalaxy.core.detector import StructuralExtractor
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS

    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(code, "haskell")
    funcs = StructuralExtractor("haskell", LANGUAGE_DEFINITIONS).splice(
        streams["code_stream"], streams["comment_stream"]
    )
    return streams["code_stream"], {
        f["name"]: f.get("hit_vector", {})
        for f in funcs["functions"]
        if not f.get("is_synthetic_slice") and f["name"] != "__global_context__"
    }


_HS_8904 = """module A where

hs_bits :: Int -> Int
hs_bits x = x .&. 3

hs_io :: Int -> IO Int
hs_io x = return x

{-# INLINE hs_inl #-}
hs_inl :: Int -> Int
hs_inl x = x + 1

hs_err :: Int -> Either String Int
hs_err x = throwError "bad"
"""


def test_haskell_issue_8904_measured_cases_per_function():
    """The four reproduce cases of #8904, through the real pipeline."""
    _, hv = _hs_scan(_HS_8904)
    assert hv["hs_bits"].get("bitwise_ops") == 1
    assert not hv["hs_io"].get("io")  # the IO type is not an operation
    assert hv["hs_inl"].get("decorators") == 1  # the pragma above the binding
    assert not hv["hs_bits"].get("decorators") and not hv["hs_io"].get("decorators")
    assert not hv["hs_err"].get("panics_and_aborts")  # throwError: owner question, #8862


def test_haskell_pragmas_stay_in_the_code_stream_8904():
    code, hv = _hs_scan(
        "{-# LANGUAGE BangPatterns #-}\nmodule A where\n\n"
        "{-# INLINE f #-}\n{-# SPECIALIZE f :: Int -> Int #-}\nf :: Int -> Int\nf x = x\n\n"
        "-- {-# INLINE g #-} (a line comment)\n{- {-# INLINE h #-} a block comment -}\ng :: Int -> Int\ng x = x\n"
    )
    assert "{-# LANGUAGE BangPatterns #-}" in code and "{-# INLINE f #-}" in code
    assert "INLINE g" not in code and "INLINE h" not in code  # a pragma inside a comment is comment text
    assert hv["f"].get("decorators") == 2
    assert not hv["g"].get("decorators")  # the commented-out pragmas do not attach to g


def test_haskell_pragma_keeps_later_line_numbers_and_ordinary_comments_8904():
    code, _ = _hs_scan("{-# INLINE f #-}\nf = 1\n{- note\nmore -}\ng = 2\n")
    assert code.split("\n")[0] == "{-# INLINE f #-}"
    assert "note" not in code and code.split("\n")[4] == "g = 2"


def test_haskell_globals_unsafeperformio_bug():
    """
    Regression test: the trailing `[^=]*` between the IORef/TVar/MVar type
    annotation and `unsafePerformIO` blocked crossing the `=` that MUST
    appear before `unsafePerformIO` in any real usage (the binding's own
    `counter = unsafePerformIO ...` line) -- this signature could never
    match a single real occurrence of the exact idiom it exists to detect.
    """
    pattern = HS_RULES["globals"]
    assert pattern.search("counter :: IORef Int\ncounter = unsafePerformIO (newIORef 0)"), (
        "Failed to match the real-world unsafePerformIO global idiom across two lines"
    )
    assert pattern.search("counter :: IORef Int\n{-# NOINLINE counter #-}\ncounter = unsafePerformIO (newIORef 0)"), (
        "Failed to match with a NOINLINE pragma between the signature and the binding"
    )
    assert not pattern.search("counter :: IORef Int\ncounter = newIORef 0"), (
        "Incorrectly matched a plain IORef binding with no unsafePerformIO at all"
    )


def test_haskell_redos_immunity_sweep():
    """
    Issue #1070: haskell had zero per-language ReDoS regression coverage.
    `args`, `func_start`, and `class_start` all repeat the same
    comment-skipping alternation `(?:[ \\t\\n]|--[^\\n]*\\n|\\{-(?:[^-]|-(?!\\}))*-\\})*`
    -- three disjoint-prefix branches, one of which nests its own `*` --
    which is exactly the "alternation with overlapping prefixes / nested
    quantifiers" shape epic #518 found repeatedly. Diagnosed clean via
    `check_redos_scaling` (consistent ~2x-per-doubling ratios up to
    n=128000, reruns included to rule out timing noise) before writing
    these as permanent regression pins.
    """
    assert_redos_immune(HS_RULES["args"], "x :: {-" + "-" * 100000, timeout_sec=3.0)
    # #1505: the new equation-pattern-list alternative's `(?:TOKEN)(?:[ \t]+(?:TOKEN))*`
    # repetition and its four disjoint-prefix token alternatives (quoted string /
    # one-level paren group / one-level bracket group / bare identifier run) --
    # probe a long run of space-separated tokens with no trailing "=" (worst-case
    # backtrack: retry at every token-count boundary before failing) and a long
    # run of unbalanced "(" (worst-case: the one-level `[^()]*` alternative can
    # never close, so every position must fail cleanly, not hang).
    assert_redos_immune(HS_RULES["args"], "foo " + "bar " * 50000 + "notEquals", timeout_sec=3.0)
    assert_redos_immune(HS_RULES["args"], "foo " + "(bar " * 50000, timeout_sec=3.0)
    assert_redos_immune(HS_RULES["func_start"], "foo {-" + "-" * 100000, timeout_sec=3.0)
    assert_redos_immune(HS_RULES["class_start"], "data Foo {-" + "-" * 100000, timeout_sec=3.0)
    assert_redos_immune(HS_RULES["class_start"], "data Foo " + "bar " * 30000, timeout_sec=3.0)
    assert_redos_immune(HS_RULES["generics"], "forall " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HS_RULES["globals"], "counter :: IORef Int" + "\n" * 100000, timeout_sec=3.0)


def test_haskell_calls_out():
    from gitgalaxy.standards.language_standards.languages.haskell import DEFINITION
    from _strict_harness import assert_redos_immune

    pattern = DEFINITION["rules"]["calls_out"]

    # #6454: two groups (the paren-call name, the juxtaposition head); findall yields tuples
    hits = list(
        dict.fromkeys(next(g for g in m if g) for m in pattern.findall("probeRisk (probeIo (probeBranch argv))"))
    )
    assert hits == ["probeRisk", "probeIo", "probeBranch"]
    assert pattern.groups == 2

    # Negatives
    assert pattern.findall("name :: Int -> Int") == []

    # Asserting ignore set handles the rest or regex drops them
    ignore_set = DEFINITION["rules"]["_calls_out_ignore"]
    assert "where" in ignore_set
    assert "module" in ignore_set
    assert "data" in ignore_set

    # ReDoS check
    assert_redos_immune(pattern, "a " + " " * 50000 + "(", timeout_sec=2.0)


def test_haskell_calls_out_unapplied_and_operator_calls():
    """CALL-HS-016..020: calls written without an argument after the name."""
    from gitgalaxy.standards.language_standards.languages.haskell import DEFINITION

    shield = DEFINITION["rules"]["_calls_out_pre_shield"]
    pattern = DEFINITION["rules"]["calls_out"]

    def calls(source):
        return {next(g for g in m if g) for m in pattern.findall(shield(source))}

    assert "go" in calls("run a b = a `go` b")
    assert "elem" in calls("f x ys\n  | x `elem` ys = 1")
    assert {"go", "other"} <= calls("run n = n & go & other")
    assert "act" in calls("run n = do act")
    assert "act" in calls("run n = do\n  r <- act\n  pure r")
    # a value the caller was handed, a definition, a fixity line and a lens are no calls
    assert "op" not in calls("run x op = x `op` 1")
    assert "plus" not in calls("  where a `plus` b = a")
    assert "cons" not in calls("infixr 5 `cons`")
    assert "f" not in calls("run f n = n & f")
    assert "field" not in calls("run n = n & field .~ 1")
    assert "act" not in calls("run act = do\n  act")
    assert "z" not in calls("run n = do\n  let y = 1\n      z = y\n  pure z")


def test_haskell_calls_out_operator_uses_binds_and_guard_heads():
    """#11127: a backtick use beside guards or `->` is a call; a guarded head's parameter is not."""
    from gitgalaxy.standards.language_standards.languages.haskell import DEFINITION

    shield = DEFINITION["rules"]["_calls_out_pre_shield"]
    pattern = DEFINITION["rules"]["calls_out"]

    def calls(source):
        return {next(g for g in m if g) for m in pattern.findall(shield(source))}

    assert "elem" in calls('f classes\n  | "cell" `elem` classes = 1')
    assert "notElem" in calls('g classes = case () of\n  _ | "unnumbered" `notElem` classes -> 1')
    assert "isInfixOf" in calls('h fp = do\n  if not (".." `isInfixOf` fp) = do\n    pure ()')
    assert "ask" in calls("run = do\n  XConf { a = b } <- ask\n  pure b")
    assert "eq" not in calls("roundTripOmit eq i\n  | i `eq` i = i")
