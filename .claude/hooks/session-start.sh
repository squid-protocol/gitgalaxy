#!/bin/bash
# SessionStart hook for Claude Code on the web (#3778, epic #3772).
#
# Installs what the test suite, the baseline-gated audits and the call-graph
# gates need, at CI's pins, and fetches the sibling corpora -- so a fresh cloud
# session can run `python tests/tools/callgraph_check.py` with no manual
# installs. Idempotent: a second start only confirms what is already there.
# Web sessions only; a local checkout keeps its own environment.
set -euo pipefail

if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}"
PARENT="$(dirname "$PWD")"
warn() { echo "session-start: WARNING -- $*" >&2; }

# --- tiktoken only when its cl100k_base encoding can actually be fetched. An
# installed tiktoken whose encoding download is blocked makes gitgalaxy's own
# import fail (detector.py loads the encoding at import time, #3791) instead of
# falling back to Zero-Dependency Mode -- so in a network-restricted environment
# it must be absent, and full-precision golden masters are left to CI.
TIKTOKEN_URL="https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
if curl -fsS -o /dev/null --max-time 15 --head "$TIKTOKEN_URL" 2>/dev/null; then
  TIKTOKEN="tiktoken"
else
  TIKTOKEN=""
  python -m pip uninstall -y -q tiktoken >/dev/null 2>&1 || true
  warn "tiktoken's encoding host is unreachable (openaipublic.blob.core.windows.net): tiktoken left" \
       "uninstalled so scans run in Zero-Dependency Mode, and full-precision golden masters will not run" \
       "here -- allow that host in the environment's network settings, or rely on CI's crucible-audit (full-precision)"
fi

# --- python: the package, CI's test/ML/audit extras, the call-graph references
python -m pip install -q --disable-pip-version-check -e ".[yaml]" \
  networkx ${TIKTOKEN} \
  pytest pytest-xdist \
  mypy types-PyYAML "$(grep -m1 '^ruff==' ci/requirements/lint.in || echo ruff)" \
  "pyan3==2.9.0" "libclang==18.1.1" tree-sitter-language-pack 2>&1 | grep -v -i "warning: running pip as" || true

# --- node: the TypeScript checker the typescript baseline is pinned to. 7.x (npm's
# `latest`) is the native port and ships no JavaScript compiler API.
TS_PIN="6.0.2"
if command -v npm >/dev/null 2>&1; then
  have="$(NODE_PATH="$(npm root -g)" node -e \
    "try{const t=require('typescript');process.stdout.write(typeof t.createProgram==='function'?t.version:'')}catch(e){}" \
    2>/dev/null || true)"
  if [ "$have" != "$TS_PIN" ]; then
    npm install --global --silent "typescript@${TS_PIN}" >/dev/null 2>&1 || warn "npm install typescript@${TS_PIN} failed"
  fi
else
  warn "no node/npm: the typescript call-graph gate cannot run"
fi

# --- java: the scip-java reference (#3783) needs a JDK 17+ and Maven; its pinned jars are
# fetched once into ~/.cache/gitgalaxy (scip_callgraph.scip_java_tools), here so the first
# gate run in a session does not pay for it. Maven Central rate-limits: MAVEN_FLAGS retries.
if command -v java >/dev/null 2>&1 && command -v mvn >/dev/null 2>&1; then
  python -c "import sys; sys.path.insert(0, 'tests/tools'); import scip_callgraph as s; s.scip_java_tools()" \
    >/dev/null 2>&1 || warn "could not fetch the pinned scip-java jars (Maven Central): the java call-graph gate will retry"
else
  warn "no java/mvn: the java call-graph gate (scip-java) cannot run"
fi

# --- #8161 (PR 5): kotlin's reference is scip-java v0.13.2's release binary (fetched and sha256-checked by
# scip_lang.scip_kotlin_tools; it runs under the JDK above); C#'s is scip-dotnet 0.2.16, a .NET tool (SDK 10.0.403);
# php's scip-php 0.0.2 is fetched with composer (scip_lang.scip_php_tools). Each is skipped without its toolchain.
if command -v java >/dev/null 2>&1; then
  python -c "import sys; sys.path.insert(0, 'tests/tools'); import scip_lang as s; s.scip_kotlin_tools()" \
    >/dev/null 2>&1 || warn "could not fetch the pinned scip-java binary: the kotlin call-graph gate will retry"
fi
if command -v dotnet >/dev/null 2>&1; then
  if [ "$(scip-dotnet --version 2>/dev/null | cut -d+ -f1)" != "0.2.16" ]; then
    dotnet tool install --global scip-dotnet --version 0.2.16 >/dev/null 2>&1 \
      || warn "dotnet tool install scip-dotnet 0.2.16 failed: the csharp call-graph gate cannot run"
  fi
else
  warn "no dotnet (SDK 10.0.403): the csharp call-graph gate (scip-dotnet) cannot run"
fi
if command -v php >/dev/null 2>&1 && command -v composer >/dev/null 2>&1; then
  python -c "import sys; sys.path.insert(0, 'tests/tools'); import scip_lang as s; s.scip_php_tools()" \
    >/dev/null 2>&1 || warn "could not fetch scip-php 0.0.2 with composer: the php call-graph gate will retry"
fi

# --- rust: the rust-analyzer reference (#3785) is pinned to toolchain 1.90.0 (scip_callgraph.RUST_ANALYZER_VERSION).
RUST_PIN="1.90.0"
export PATH="$HOME/.cargo/bin:$HOME/.dotnet/tools:$PATH"
if ! command -v rustup >/dev/null 2>&1; then
  curl -fsS --max-time 60 https://sh.rustup.rs 2>/dev/null | sh -s -- -y --profile minimal --default-toolchain none >/dev/null 2>&1 \
    || warn "could not install rustup: the rust call-graph gate cannot run"
fi
if command -v rustup >/dev/null 2>&1; then
  if [ "$(rust-analyzer --version 2>/dev/null | awk '{print $2}')" != "$RUST_PIN" ]; then
    rustup toolchain install "$RUST_PIN" --profile minimal --component rust-analyzer >/dev/null 2>&1 \
      && rustup default "$RUST_PIN" >/dev/null 2>&1 \
      || warn "rustup toolchain ${RUST_PIN} with rust-analyzer failed: the rust call-graph gate cannot run"
  fi
fi

# --- PATH for the session: keep the current `node` first (another node in the
# python scripts dir would switch npm's global root away from typescript), then
# this interpreter's scripts, ahead of the uv tool shims -- so `pytest`, `mypy`
# and `ruff` are the ones that can import gitgalaxy and carry CI's pins.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  py_scripts="$(python -c 'import sysconfig; print(sysconfig.get_path("scripts"))')"
  node_dir="$(dirname "$(command -v node 2>/dev/null || echo /nonexistent/node)")"
  {
    echo "export PATH=\"${node_dir}:${py_scripts}:\$HOME/.cargo/bin:\$HOME/.dotnet/tools:\$PATH\""
    echo "export NODE_PATH=\"\$(npm root -g 2>/dev/null)\""
  } >> "$CLAUDE_ENV_FILE"
fi

# --- corpora, as siblings of the checkout (never inside it: an untracked corpus
# poisons the golden masters -- .claude/rules/golden-master-guidelines.md)
CRUCIBLE_TAG="$(python3 tests/tools/crucible_pins.py get language)"
if [ ! -d "$PARENT/language-crucible/.git" ]; then
  git clone -q --branch "$CRUCIBLE_TAG" --depth 1 \
    https://github.com/squid-protocol/language-crucible.git "$PARENT/language-crucible" \
    || warn "could not clone language-crucible ${CRUCIBLE_TAG}"
fi
python tests/tools/import_graph_accuracy.py --fetch-only >/dev/null 2>&1 \
  || warn "could not fetch the pinned import-graph corpus (import_graph_accuracy.py --fetch-only)"

# --- the tag the AST accuracy audit archives its pinned corpus from (a shallow
# clone has no tags)
AST_TAG="$(sed -n 's/^CORPUS_REF = "\(.*\)"/\1/p' tests/ast_accuracy_audit.py)"
if [ -n "$AST_TAG" ] && ! git rev-parse -q --verify "refs/tags/${AST_TAG}" >/dev/null; then
  git fetch -q --depth 1 origin tag "$AST_TAG" 2>/dev/null || warn "could not fetch tag ${AST_TAG} (ast-accuracy audit)"
fi

exit 0
