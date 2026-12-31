"""F# and OCaml `state_mutation`, and F# `encapsulation`, parser readings (#11125)."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_oracle_ts as ts_oracle


def _hits(language, src, key="mutation"):
    """The parser's `key` tokens in the function `run`."""
    oracle = ts_oracle.get_oracle(language)
    fn = next(node for (name, _line), node in oracle.index(src).items() if name == "run")
    return list(oracle.count(fn)[1][key].elements())


@pytest.mark.parametrize(
    ("body", "token"),
    [
        ("    counter <- counter + 1\n    0\n", "<-"),
        ("    match x with\n    | Some v -> headers.CacheControl <- v\n    | None -> ()\n", "<-"),
        ("    r := 2\n    0\n", ":="),
        ("    incr r\n    0\n", "incr"),
        ("    ctx.Items.Add(key, v)\n    0\n", "Add"),
        ("    ctx.Items.Remove key |> ignore\n    0\n", "Remove"),
        ("    Array.Reverse arr\n    arr\n", "Reverse"),
        ("    System.Array.Sort(arr)\n    arr\n", "Sort"),
        ("    Buffer.BlockCopy(a, 0, b, 0, 4)\n    b\n", "BlockCopy"),
        ("    let v = Interlocked.Increment(&n)\n    v\n", "Increment"),
    ],
)
def test_fsharp_writes(body, token):
    assert _hits("fsharp", f"let run x =\n{body}") == [token]


@pytest.mark.parametrize(
    "body",
    [
        "    let counter = 1\n    counter\n",
        "    state.Add(key, v)\n",  # a `Map` returns the new value
        "    let next = state.Add(key, v)\n    next\n",
        "    List.sort x |> ignore\n    0\n",
        "    x <> 1\n",
    ],
)
def test_fsharp_declarations_and_kept_results_are_not_writes(body):
    assert _hits("fsharp", f"let run x =\n{body}") == []


@pytest.mark.parametrize(
    "src",
    [
        "type A() =\n    member private this.run() = 1\n",
        "let private run () = 1\n",
        "let internal run () = 1\n",
    ],
)
def test_fsharp_hidden_functions(src):
    assert len(_hits("fsharp", src, "encapsulation")) == 1


def test_fsharp_public_function_is_not_hidden():
    assert _hits("fsharp", "type A() =\n    member this.run() = 1\n", "encapsulation") == []


@pytest.mark.parametrize(
    ("body", "token"),
    [
        ("  r.count <- 1", "<-"),
        ("  a.(0) <- 1", "<-"),
        ("  r := 2", ":="),
        ("  incr r", "incr"),
        ("  Hashtbl.replace t k v", "Hashtbl.replace"),
        ("  Queue.push v q", "Queue.push"),
        ("  Bytes.set_int32_le k 0 v", "Bytes.set_int32_le"),
        ("  ArrayLabels.fill a ~pos:0 ~len:1 v", "ArrayLabels.fill"),
        ("  MoreLabels.Hashtbl.add t ~key:k ~data:v", "MoreLabels.Hashtbl.add"),
        ("  Atomic.set r v", "Atomic.set"),
    ],
)
def test_ocaml_writes(body, token):
    assert _hits("ocaml", f"let run r a t k v q =\n{body}\n") == [token]


@pytest.mark.parametrize("body", ["  let r = ref 0 in !r", "  List.map succ a", "  { r with count = 1 }", "  a = k"])
def test_ocaml_reads_and_declarations_are_not_writes(body):
    assert _hits("ocaml", f"let run r a k =\n{body}\n") == []
