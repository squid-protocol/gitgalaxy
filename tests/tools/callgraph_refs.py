"""
Compiler call-graph references: the adapter contract, the registry, the cache
(#3773, epic #3772).

A language's call graph is scored (tests/tools/call_graph_resolution.py) and
triaged (tests/tools/callgraph_triage.py) against a REFERENCE: a tool that
resolves calls with more information than GitGalaxy has -- pyan3 for Python,
the TypeScript compiler's type checker for TypeScript. Every reference produces
the same JSON (the contract), so adding a language is an adapter plus a
registry entry, never a scorer change:

    {"tool": "tsc", "version": "6.0.2", "files": 515,
     "defs":     [[path, name, line], ...],          # every named function with a body
     "edges":    [[caller_key, callee_key, line?]],  # key = [path, name, line]; line = the call site
     "external": [[caller_key, callee_name], ...],   # optional: resolved ONLY outside the repo
     "edge_kinds": [[caller_key, callee_key, kind]], # optional: an edge's call kind when not `named`
                                                     # (libclang: ctor, dtor, conversion, operator, macro)
     "indexed":  [path, ...]}                        # optional: the only files the gate scores (a reference
                                                     # scoped to LAWS M3, scip_lang.scope: C#, Kotlin, PHP)

Paths are repo-relative with forward slashes. A reference is a reference, not
ground truth (CLAUDE.md, "Comparative-correctness claims").

A reference graph depends only on the corpus repo's content, the tool and its
version, and the adapter's own code -- never on the engine -- so it is cached
(GITGALAXY_CALLGRAPH_CACHE, default ~/.cache/gitgalaxy/callgraph_refs). A
gate re-run after an engine change then costs only the engine scan.

    python tests/tools/callgraph_refs.py typescript <repo>    # print the contract JSON
    python tests/tools/callgraph_refs.py --list               # languages, tools, pins, installed versions
"""

from __future__ import annotations

import argparse
import collections
import glob
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from collections.abc import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clang_callgraph  # noqa: E402
import scip_callgraph  # noqa: E402
import scip_lang  # noqa: E402
from launcher_exe import npm_executable  # noqa: E402

from gitgalaxy.core.source_text import read_source

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
CRUCIBLE = Path(os.environ.get("LANGUAGE_CRUCIBLE_PATH", REPO_ROOT.parent / "language-crucible"))
CACHE_DIR = Path(os.environ.get("GITGALAXY_CALLGRAPH_CACHE", Path.home() / ".cache" / "gitgalaxy" / "callgraph_refs"))
# bump when the contract's shape changes, so no stale entry is ever read
CONTRACT_VERSION = 1


class RefGraph:
    """A reference's call graph for one repo, keyed (relpath, name, line).

    defs      (relpath, name) -> def lines
    edges     {(caller_key, callee_key)}
    by_name   (caller_key, callee_name) -> the callee keys the reference links it to
    external  {(caller_key, callee_name)}: calls the reference resolved ONLY outside
              the repo (a built-in or library method). pyan cannot say this; the
              TypeScript checker can, so an engine link there is provably wrong.
    sites     (caller_key, callee_key) -> call-site lines, when the adapter reports them
    vendored  repo-relative directory prefixes the gate scores as vendored (scope_vendored):
              no def, edge or engine link with an end in one is counted
    kinds     (caller_key, callee_key) -> the edge's call kind when the adapter reports one
              other than `named` (clang_callgraph: ctor, dtor, conversion, operator, macro; #8161;
              go_callgraph: dynamic, a call through an interface or a func value)
    indexed   when not None, the only files scored (the contract's `indexed`): an engine link with an
              end anywhere else is out of scope, as a vendored one is (#8161: LAWS M3 for C#, Kotlin, PHP)
    """

    def __init__(
        self, defs, edges, by_name, external=frozenset(), sites=None, vendored=(), kinds=None, indexed=None
    ) -> None:
        self.defs, self.edges, self.by_name, self.external = defs, edges, by_name, external
        self.sites: dict[tuple, list[int]] = sites or {}
        self.vendored: tuple[str, ...] = tuple(vendored)
        self.kinds: dict[tuple, str] = kinds or {}
        self.indexed: frozenset[str] | None = None if indexed is None else frozenset(indexed)

    def kind(self, edge: tuple) -> str:
        """The edge's call kind: `named` unless the adapter labelled it."""
        return self.kinds.get(edge, "named")

    def is_vendored(self, path: str | None) -> bool:
        """Out of scope: under a vendored prefix, or (a scoped reference) a file it does not score."""
        if self.indexed is not None and (not path or str(path) not in self.indexed):
            return True
        return bool(path) and any(str(path).startswith(v) for v in self.vendored)


def load_contract(raw: dict[str, Any]) -> RefGraph:
    """The contract JSON -> a RefGraph."""
    defs: dict[tuple[str, str], list[int]] = collections.defaultdict(list)
    edges: set[tuple] = set()
    by_name: dict[tuple, set[tuple]] = collections.defaultdict(set)
    sites: dict[tuple, list[int]] = collections.defaultdict(list)
    for p, n, line in raw["defs"]:
        defs[(p, n)].append(int(line))
    for edge in raw["edges"]:
        ks, kd = tuple(edge[0]), tuple(edge[1])
        edges.add((ks, kd))
        by_name[(ks, kd[1])].add(kd)
        if len(edge) > 2 and edge[2]:
            sites[(ks, kd)].append(int(edge[2]))
    external = {(tuple(src), name) for src, name in raw.get("external") or []}
    kinds = {(tuple(a), tuple(b)): k for a, b, k in raw.get("edge_kinds") or []}
    return RefGraph(defs, edges, by_name, external, dict(sites), kinds=kinds, indexed=raw.get("indexed"))


def scope_vendored(graph: RefGraph, vendored: tuple[str, ...]) -> RefGraph:
    """`graph` without the defs, edges and external calls that have an end under a `vendored`
    prefix (a corpus entry's `callgraph_vendored`, #8161). The reference still parses those files
    (a test's include of the bundled framework must resolve); the gate just does not score them,
    as the engine does not scan a vendored copy it recognises (aperture.VendorDirectoryDetector)."""
    if not vendored:
        return graph
    out = RefGraph({}, set(), {}, set(), {}, vendored, indexed=graph.indexed)
    out.defs = {k: v for k, v in graph.defs.items() if not out.is_vendored(k[0])}
    out.edges = {(a, b) for a, b in graph.edges if not out.is_vendored(a[0]) and not out.is_vendored(b[0])}
    out.by_name = collections.defaultdict(set)
    for a, b in out.edges:
        out.by_name[(a, b[1])].add(b)
    out.external = {(a, n) for a, n in graph.external if not out.is_vendored(a[0])}
    out.sites = {e: lines for e, lines in graph.sites.items() if e in out.edges}
    out.kinds = {e: k for e, k in graph.kinds.items() if e in out.edges}
    return out


# ----------------------------------------------------------------------------- adapters


def _compiles(path: str) -> bool:
    """pyan aborts the whole run on one file Python itself cannot compile."""
    try:
        compile(read_source(Path(path)).text, path, "exec")
    except (SyntaxError, ValueError):
        return False
    return True


def pyan_contract(repo: Path) -> dict[str, Any]:
    """pyan3 over every compilable .py file of `repo`, as the contract."""
    from pyan.analyzer import CallGraphVisitor

    # Sorted: pyan3's edges depend on the order it reads the files in, and glob's order is the
    # filesystem's, so unsorted each machine measures a different reference graph (#11682).
    files = sorted(f for f in glob.glob(str(repo / "**" / "*.py"), recursive=True) if _compiles(f))
    v = CallGraphVisitor(files, root=str(repo))

    def key(node):
        if (
            node.filename is None
            or node.ast_node is None
            or str(node.flavor) not in ("Flavor.FUNCTION", "Flavor.METHOD")
        ):
            return None
        rel = os.path.relpath(node.filename, repo).replace(os.sep, "/")
        return [rel, node.name, int(getattr(node.ast_node, "lineno", 0))]

    edges = []
    for src, dsts in v.uses_edges.items():
        ks = key(src)
        if ks is None:
            continue
        for dst in dsts:
            kd = key(dst)
            if kd is not None and kd != ks:
                edges.append([ks, kd])
    defs = [k for node_list in v.nodes.values() for node in node_list if (k := key(node))]
    return {"defs": sorted(defs), "edges": sorted(edges), "external": [], "files": len(files)}


def node_env() -> dict[str, str]:
    """NODE_PATH for ts_callgraph.js: the caller's, else the global npm root."""
    env = dict(os.environ)
    if not env.get("NODE_PATH"):
        try:
            root = subprocess.run(
                [npm_executable(), "root", "-g"],  # noqa: S603
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            root = ""
        if root:
            env["NODE_PATH"] = root
    return env


def tsc_contract(repo: Path, js: bool = False) -> dict[str, Any]:
    """The TypeScript checker's call graph of `repo` (tests/tools/ts_callgraph.js);
    `js` reads the JavaScript files with allowJs (#3781)."""
    try:
        proc = subprocess.run(  # noqa: S603 -- fixed argv, a corpus path
            ["node", str(TOOLS / "ts_callgraph.js"), str(repo), *(["--js"] if js else [])],  # noqa: S607
            capture_output=True,
            text=True,
            env=node_env(),
        )
    except OSError as exc:
        raise SystemExit(f"callgraph_refs: node is required for the typescript reference ({exc})") from exc
    if proc.returncode != 0:
        raise SystemExit(f"callgraph_refs: ts_callgraph.js failed on {repo}:\n{proc.stderr[-2000:]}")
    return json.loads(proc.stdout)


def tsc_js_contract(repo: Path) -> dict[str, Any]:
    """The same checker over a repo's .js/.cjs/.mjs files (allowJs)."""
    return tsc_contract(repo, js=True)


GO_HELPER = TOOLS / "go_callgraph"


def go_toolchain(repo: Path) -> str:
    """The Go toolchain `repo`'s reference runs under: its corpus entry's `go_toolchain` pin (gin's go.mod says
    `go 1.26.0`, which the gate's Go 1.24 refuses), else `local` -- the `go` on PATH, as before (#8161).

    A pin is a GOTOOLCHAIN value (`go1.26.10`): the `go` on PATH runs a binary of that name found on PATH, else
    fetches that exact release from the module proxy (golang.org/toolchain) into the module cache. Either way the
    version is fixed per repo, so the baseline is comparable across hosts."""
    return str((corpus_entry(repo) or {}).get("go_toolchain") or "local")


def go_contract(repo: Path) -> dict[str, Any]:
    """golang.org/x/tools' VTA call graph of `repo` (tests/tools/go_callgraph), under the repo's go_toolchain.

    The switched-to toolchain puts its own bin first on the helper's PATH, so the helper's `go list` (run with
    GOTOOLCHAIN=local) is that same release."""
    try:
        proc = subprocess.run(  # noqa: S603 -- fixed argv, a corpus path
            ["go", "run", "-C", str(GO_HELPER), ".", str(repo)],  # noqa: S607
            capture_output=True,
            text=True,
            env={**os.environ, "GOTOOLCHAIN": go_toolchain(repo)},
            timeout=1800,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SystemExit(f"callgraph_refs: go_callgraph did not run on {repo}: {e}") from e
    if proc.returncode:
        raise SystemExit(f"callgraph_refs: go_callgraph failed on {repo}:\n{proc.stderr[-2000:]}")
    return json.loads(proc.stdout)


def _go_version() -> str | None:
    """The pinned golang.org/x/tools version, when a `go` of 1.24+ is on PATH."""
    try:
        out = subprocess.run(["go", "env", "GOVERSION"], capture_output=True, text=True, timeout=60)  # noqa: S603,S607
    except (OSError, subprocess.TimeoutExpired):
        return None
    ver = out.stdout.strip().removeprefix("go").split(".")
    if out.returncode or len(ver) < 2 or not ver[1].isdigit() or int(ver[1]) < 24:
        return None
    for line in read_source(GO_HELPER / "go.mod").text.splitlines():
        if "golang.org/x/tools" in line:
            return line.split()[-1].lstrip("v")
    return None


def _pyan_version() -> str | None:
    try:
        return importlib.metadata.version("pyan3")
    except importlib.metadata.PackageNotFoundError:
        return None


def clang_contract(repo: Path) -> dict[str, Any]:
    """libclang's call graph of `repo`'s C sources (tests/tools/clang_callgraph.py, #3784)."""
    return clang_callgraph.build(repo)


def clang_cpp_contract(repo: Path) -> dict[str, Any]:
    """The same for C++ sources: USR-linked overloads, `Class::method` names (#3784)."""
    return clang_callgraph.build(repo, "cpp")


def _tsc_version() -> str | None:
    probe = "const t=require('typescript');process.stdout.write(typeof t.createProgram==='function'?t.version:'')"
    try:
        out = subprocess.run(  # noqa: S603 -- fixed argv
            ["node", "-e", probe],  # noqa: S607
            capture_output=True,
            text=True,
            env=node_env(),
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() or None


def _entry_build(repo: Path) -> dict[str, Any]:
    """A corpus entry's `callgraph_build`: what its reference build needs that is particular to the repo."""
    return dict((corpus_entry(repo) or {}).get("callgraph_build") or {})


def _build_pin(repo: Path) -> str:
    return json.dumps(_entry_build(repo), sort_keys=True)


def scip_dotnet_contract(repo: Path) -> dict[str, Any]:
    return scip_lang.scip_dotnet_contract(repo, _entry_build(repo))


def scip_kotlin_contract(repo: Path) -> dict[str, Any]:
    return scip_lang.scip_kotlin_contract(repo, _entry_build(repo))


def scip_php_contract(repo: Path) -> dict[str, Any]:
    return scip_lang.scip_php_contract(repo, _entry_build(repo))


# ----------------------------------------------------------------------------- registry


@dataclass(frozen=True)
class Reference:
    lang: str
    tool: str
    version: str  # the pinned version the baseline was measured with
    corpus: str  # 'crucible' (language-crucible/data/<lang>) | 'import_graph' (tests/import_graph_corpus.json)
    build: Callable[[Path], dict[str, Any]]
    installed: Callable[[], str | None]
    adapter_files: tuple[Path, ...]  # hashed into the cache key: editing an adapter invalidates its cache
    reports_external: bool  # can say a call resolves only outside the repo
    install_hint: str
    # what else about one repo fixes its reference graph (a per-repo toolchain pin); part of the cache key
    repo_pin: Callable[[Path], str] | None = None
    # further corpora scored as their own lane beside `corpus` (python: the unflattened import-graph repos
    # beside language-crucible's flattened samples, #8161); each lane has its own baseline section
    extra_corpora: tuple[str, ...] = ()


REFERENCES: dict[str, Reference] = {
    "python": Reference(
        "python",
        "pyan3",
        "2.9.0",
        "crucible",
        pyan_contract,
        _pyan_version,
        (Path(__file__),),
        False,
        'pip install "pyan3==2.9.0"',
        extra_corpora=("import_graph",),
    ),
    "typescript": Reference(
        "typescript",
        "tsc",
        "6.0.2",
        "import_graph",
        tsc_contract,
        _tsc_version,
        (Path(__file__), TOOLS / "ts_callgraph.js"),
        True,
        'npm install --global "typescript@6.0.2"  (7.x has no JavaScript compiler API)',
    ),
    # untyped JavaScript through the same checker (#3781); a distinct tool name keeps BY_TOOL unambiguous
    "javascript": Reference(
        "javascript",
        "tsc (allowJs)",
        "6.0.2",
        "import_graph",
        tsc_js_contract,
        _tsc_version,
        (Path(__file__), TOOLS / "ts_callgraph.js"),
        True,
        'npm install --global "typescript@6.0.2"  (7.x has no JavaScript compiler API)',
    ),
    # Go (#3782): x/tools' VTA call graph over the type-checked SSA of cobra (one package) and gin (many, #8161)
    "go": Reference(
        "go",
        "go-callgraph",
        "0.37.0",
        "import_graph",
        go_contract,
        _go_version,
        (Path(__file__), GO_HELPER / "main.go", GO_HELPER / "go.mod"),
        True,
        "a Go 1.24+ toolchain (go) on PATH; golang.org/x/tools is fetched from tests/tools/go_callgraph/go.sum; "
        "a corpus entry's go_toolchain pin (gin: go1.26.10) is a binary of that name on PATH or a module-proxy fetch",
        go_toolchain,
    ),
    # C through libclang's resolved calls (#3784)
    "c": Reference(
        "c",
        "libclang",
        "18.1.1",
        "import_graph",
        clang_contract,
        clang_callgraph.libclang_version,
        (Path(__file__), TOOLS / "clang_callgraph.py"),
        True,
        'pip install "libclang==18.1.1"',
    ),
    # C++ through the same libclang, linked by USR; a distinct tool name keeps BY_TOOL unambiguous
    "cpp": Reference(
        "cpp",
        "libclang (c++)",
        "18.1.1",
        "import_graph",
        clang_cpp_contract,
        clang_callgraph.libclang_version,
        (Path(__file__), TOOLS / "clang_callgraph.py"),
        True,
        'pip install "libclang==18.1.1"  (and a host g++ for the C++ system headers)',
    ),
    # SCIP (#3783): scip-java's compiler-resolved index, through the shared SCIP adapter
    "java": Reference(
        "java",
        "scip-java",
        scip_callgraph.SCIP_JAVA_VERSION,
        "import_graph",
        scip_callgraph.scip_java_contract,
        scip_callgraph.scip_java_version,
        (Path(__file__), TOOLS / "scip_callgraph.py"),
        True,
        "a JDK 17+ (java, javac) and Maven (mvn) on PATH; the pinned scip-java jars are fetched on first use",
    ),
    # SCIP (#3785): rust-analyzer's index of serde-rs/json, through the shared SCIP adapter
    "rust": Reference(
        "rust",
        "rust-analyzer",
        scip_callgraph.RUST_ANALYZER_VERSION,
        "import_graph",
        scip_callgraph.rust_analyzer_contract,
        scip_callgraph.rust_analyzer_version,
        (Path(__file__), TOOLS / "scip_callgraph.py"),
        True,
        "a Rust toolchain (cargo, rustc 1.90.0) with its rust-analyzer component on PATH: rustup component add rust-analyzer",
    ),
    # SCIP (#8161 PR 5): the LAWS language-admission survey's references, scored with its conventions and its
    # M3 scope (tests/tools/scip_lang.py); each build runs on a copy of the corpus checkout
    "csharp": Reference(
        "csharp",
        "scip-dotnet",
        scip_lang.SCIP_DOTNET_VERSION,
        "import_graph",
        scip_dotnet_contract,
        scip_lang.scip_dotnet_version,
        (Path(__file__), TOOLS / "scip_callgraph.py", TOOLS / "scip_lang.py"),
        True,
        f"a .NET SDK {scip_lang.DOTNET_SDK_VERSION} (dotnet) and scip-dotnet on PATH: "
        f"dotnet tool install --global scip-dotnet --version {scip_lang.SCIP_DOTNET_VERSION}",
        _build_pin,
    ),
    "kotlin": Reference(
        "kotlin",
        "scip-java (kotlin)",
        scip_lang.SCIP_JAVA_KOTLIN_VERSION,
        "import_graph",
        scip_kotlin_contract,
        scip_lang.scip_kotlin_version,
        (Path(__file__), TOOLS / "scip_callgraph.py", TOOLS / "scip_lang.py"),
        True,
        f"a JDK 21 (java) on PATH; the scip-java v{scip_lang.SCIP_JAVA_KOTLIN_VERSION} release binary is fetched on "
        "first use and checked by sha256 (or GITGALAXY_SCIP_JAVA_BIN / a `scip-java` on PATH with that sha256)",
        _build_pin,
    ),
    "php": Reference(
        "php",
        "scip-php",
        scip_lang.SCIP_PHP_VERSION,
        "import_graph",
        scip_php_contract,
        scip_lang.scip_php_version,
        (Path(__file__), TOOLS / "scip_callgraph.py", TOOLS / "scip_lang.py"),
        True,
        f"php {scip_lang.PHP_VERSION}+ and composer on PATH; scip-php {scip_lang.SCIP_PHP_VERSION} is fetched with "
        "composer on first use (GITGALAXY_SCIP_PHP_HOME)",
        _build_pin,
    ),
}
BY_TOOL = {r.tool: r for r in REFERENCES.values()}


def corpus_repos(lang: str, corpus: str | None = None) -> list[tuple[str, Path]]:
    """(name, path) of every repo of `corpus` (default: the language's own) the language is scored on.
    Exits when a corpus is missing -- an audit that measured nothing must not pass (#2682)."""
    ref = REFERENCES[lang]
    if (corpus or ref.corpus) == "crucible":
        root = CRUCIBLE / "data" / lang
        if not root.is_dir():
            raise SystemExit(f"callgraph_refs: {root} not found -- clone language-crucible (LANGUAGE_CRUCIBLE_PATH)")
        return [(p.name, p) for p in sorted(root.iterdir()) if p.is_dir()]
    sys.path.insert(0, str(TOOLS))
    import import_graph_accuracy as iga

    # an entry with "callgraph": false is an import-graph repo only (no buildable or baselined call reference, #3798)
    entries = [e for e in iga.load_manifest() if e["language"] == lang and e.get("callgraph", True)]
    missing = [e["repo"] for e in entries if not (iga.repo_dir(iga.CORPUS, e) / ".git").is_dir()]
    if missing:
        raise SystemExit(f"callgraph_refs: not fetched: {missing} -- run import_graph_accuracy.py --fetch-only")
    return [(e["repo"], iga.repo_dir(iga.CORPUS, e)) for e in entries]


# ----------------------------------------------------------------------------- cache


def _git(cwd: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(  # noqa: S603 -- git with fixed subcommands
            ["git", "-C", str(cwd), *args],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def content_id(repo: Path) -> str:
    """The repo's content, as git names it: the tree object of `repo` at HEAD
    (a crucible sub-directory's own tree, a pinned clone's root tree). Clean
    working trees only; anything else hashes the files' paths, sizes and mtimes."""
    top = _git(repo, "rev-parse", "--show-toplevel")
    if top and not _git(repo, "status", "--porcelain", "--", "."):
        rel = os.path.relpath(repo.resolve(), Path(top).resolve()).replace(os.sep, "/")
        tree = _git(repo, "rev-parse", f"HEAD:{'' if rel == '.' else rel}")
        if tree:
            return f"git-{tree}"
    h = hashlib.sha1(usedforsecurity=False)
    for p in sorted(repo.rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            st = p.stat()
            h.update(f"{p.relative_to(repo)}|{st.st_size}|{int(st.st_mtime)}\n".encode())
    return f"files-{h.hexdigest()}"


def cache_key(ref: Reference, repo: Path, version: str) -> str:
    h = hashlib.sha1(usedforsecurity=False)
    for f in ref.adapter_files:
        h.update(f.read_bytes())
    if ref.repo_pin is not None:
        h.update(ref.repo_pin(repo).encode())
    return f"{ref.lang}-{ref.tool}-{version}-c{CONTRACT_VERSION}-{h.hexdigest()[:12]}-{content_id(repo)}"


def reference_contract(lang: str, repo: Path, use_cache: bool = True) -> tuple[dict[str, Any], bool]:
    """(contract, from_cache) for `repo` under `lang`'s reference. Exits when the
    tool is not installed."""
    ref = REFERENCES[lang]
    version = ref.installed()
    if not version:
        raise SystemExit(f"callgraph_refs: {ref.tool} is not installed for {lang} -- {ref.install_hint}")
    path = CACHE_DIR / f"{cache_key(ref, repo, version)}.json"
    if use_cache and path.is_file():
        try:
            return json.loads(path.read_text()), True
        except (OSError, ValueError):
            pass  # a torn write: rebuild it
    raw = ref.build(repo)
    raw.setdefault("tool", ref.tool)
    raw["version"] = version
    if use_cache:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(raw))
        tmp.replace(path)
    return raw, False


def corpus_entry(repo: Path) -> dict[str, Any] | None:
    """The tests/import_graph_corpus.json entry cloned at `repo`, or None (a crucible repo, a scratch path)."""
    sys.path.insert(0, str(TOOLS))
    import import_graph_accuracy as iga

    resolved = repo.resolve()
    for e in iga.load_manifest():
        if iga.repo_dir(iga.CORPUS, e).resolve() == resolved:
            return e
    return None


def reference_graph(lang: str, repo: Path, use_cache: bool = True) -> tuple[RefGraph, str]:
    """`repo`'s reference graph, scoped by its corpus entry's `callgraph_vendored` prefixes (#8161)."""
    raw, _ = reference_contract(lang, repo, use_cache)
    entry = corpus_entry(repo) or {}
    vendored = tuple(v.rstrip("/") + "/" for v in entry.get("callgraph_vendored", ()))
    return scope_vendored(load_contract(raw), vendored), str(raw["version"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lang", nargs="?", choices=sorted(REFERENCES))
    ap.add_argument("repo", nargs="?", type=Path)
    ap.add_argument("--list", action="store_true", help="languages, tools, pins and installed versions")
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args(argv)
    if a.list or not a.lang:
        for r in REFERENCES.values():
            print(f"{r.lang:12} {r.tool:8} pinned {r.version:8} installed {r.installed() or '-':8} corpus {r.corpus}")
        return 0
    if a.repo is None:
        ap.error("repo is required with a language")
    raw, cached = reference_contract(a.lang, a.repo.resolve(), not a.no_cache)
    print(json.dumps(raw))
    print(f"callgraph_refs: {'cache hit' if cached else 'built'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
