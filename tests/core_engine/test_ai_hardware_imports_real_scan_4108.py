# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""#4108: real-scan probe of the thin AI-library and hardware import signals.

`test_ai_library_imports_probe_4108.py` and `test_diagrams_hardware_bitwise_probe_4108.py` call the extractor
directly, on raw text, so a js/ts comment or string that names a package reads 1 there (the regexes are not
line-anchored there; the Prism shields comments and strings upstream). This plants one file per case, scans them
end to end and reads the DB columns `llm_api`, `llm_orchestrator`, `llm_vector_store`, `ml_traditional`,
`dl_frameworks` and `arch_hardware`, so what is pinned is what a user sees: a listed import fires in ts, js and
python; a mention in a line comment, a block comment or a string stays 0.
"""

import os
import sqlite3
import subprocess
import sys

import pytest

pytestmark = pytest.mark.slow(
    reason="three real scans of planted files; the fixture's cost lands on whichever test runs first in a CI split part"
)

COLUMNS = ("llm_api", "llm_orchestrator", "llm_vector_store", "ml_traditional", "dl_frameworks", "arch_hardware")

# name -> (extension, body, column that must be >= 1)
FIRE = {
    "ts_openai": ("ts", "import OpenAI from 'openai';\n", "llm_api"),
    "ts_openai_type_only": ("ts", "import type { ClientOptions } from 'openai';\n", "llm_api"),
    "ts_dynamic_import": ("ts", "const m = await import('openai');\n", "llm_api"),
    "ts_vercel_ai": ("ts", "import { generateText } from 'ai';\n", "llm_orchestrator"),
    "ts_langchain_openai": ("ts", "import { ChatOpenAI } from '@langchain/openai';\n", "llm_orchestrator"),
    "ts_pinecone": ("ts", "import { Pinecone } from '@pinecone-database/pinecone';\n", "llm_vector_store"),
    "ts_tfjs": ("ts", "import * as tf from '@tensorflow/tfjs';\n", "dl_frameworks"),
    "js_require_anthropic": ("js", "const { Anthropic } = require('@anthropic-ai/sdk');\n", "llm_api"),
    "js_chromadb": ("js", "import { ChromaClient } from 'chromadb';\n", "llm_vector_store"),
    "ts_serialport": ("ts", "import { SerialPort } from 'serialport';\n", "arch_hardware"),
    "js_require_usb": ("js", "const usb = require('usb');\n", "arch_hardware"),
    "py_sklearn": ("py", "from sklearn.ensemble import RandomForestClassifier\n", "ml_traditional"),
    "py_serial": ("py", "import serial\n", "arch_hardware"),
}
# name -> (extension, body): every COLUMNS value must stay 0
QUIET = {
    "ts_line_comment": ("ts", "// import OpenAI from 'openai';\n"),
    "ts_block_comment": ("ts", "/*\n * const c = require('chromadb');\n * import tf from '@tensorflow/tfjs';\n */\n"),
    "ts_jsdoc_example": ("ts", "/**\n * @example import { SerialPort } from 'serialport';\n */\n"),
    "ts_relative_path": ("ts", "import ai from './ai';\nimport o from '../openai';\n"),
    "ts_lookalike_package": ("ts", "import a from 'ai-utils';\nimport b from 'openai-helpers';\n"),
    "ts_tokenizer_is_local": ("ts", "import { countTokens } from '@anthropic-ai/tokenizer';\n"),
    "js_line_comment": ("js", "// const usb = require('usb');\n"),
    "js_block_comment": ("js", "/* import OpenAI from 'openai'; */\n"),
    "py_comment": ("py", "# import torch\n# import serial\n"),
    "py_docstring": ("py", '"""\nimport openai\nfrom sklearn import svm\n"""\n'),
    "py_string": ("py", "s = 'import openai'\n"),
}
# Sibling gap (different mechanism): a js/ts string or template literal that holds a whole import statement is read as
# an import (the rules need the quoted path, so the Prism cannot shield string bodies for them). Strict xfail: the day
# a rule gains a statement-position guard, move these into QUIET.
STRING_GAPS = {
    "ts_string_literal": ("ts", "const s = \"import OpenAI from 'openai'\";\n", "llm_api"),
    "ts_template_literal": (
        "ts",
        "const s = `import { Pinecone } from '@pinecone-database/pinecone'`;\n",
        "llm_vector_store",
    ),
}
_PAD = {"py": "#"}


def _scan(tmp_path, table) -> dict:
    src = tmp_path / "src"
    src.mkdir()
    for name, (ext, body, *_rest) in table.items():
        pad = _PAD.get(ext, "//")
        (src / f"{name}.{ext}").write_text(body + "".join(f"{pad} filler {i}\n" for i in range(30)), "utf-8")
    out = tmp_path / "out"
    env = dict(os.environ, GITGALAXY_LICENSE_KEY="COMMUNITY_FREE_TIER", GITGALAXY_DISABLE_GIT_HISTORY="1")
    subprocess.run(
        [sys.executable, "-m", "gitgalaxy.galaxyscope", str(src), "--db-only", "--output", str(out)],
        env=env,
        check=True,
        capture_output=True,
        timeout=180,
    )
    (db,) = out.glob("*_galaxy_master.db")
    con = sqlite3.connect(db)
    try:
        rows = con.execute(f"select file_path, {', '.join(COLUMNS)} from file_data").fetchall()
    finally:
        con.close()
    return {os.path.basename(r[0]): dict(zip(COLUMNS, r[1:], strict=True)) for r in rows}


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    return tuple(
        _scan(tmp_path_factory.mktemp(k), t) for k, t in (("fire", FIRE), ("quiet", QUIET), ("gaps", STRING_GAPS))
    )


@pytest.mark.parametrize("name", sorted(FIRE))
def test_listed_import_fires_through_a_real_scan(scans, name):
    ext, _body, column = FIRE[name]
    assert scans[0][f"{name}.{ext}"][column] >= 1


@pytest.mark.parametrize("name", sorted(QUIET))
def test_comment_string_and_lookalike_stay_zero(scans, name):
    ext = QUIET[name][0]
    assert {k: v for k, v in scans[1][f"{name}.{ext}"].items() if v} == {}


@pytest.mark.xfail(
    strict=True, reason="sibling gap: an import statement inside a js/ts string literal reads as an import"
)
@pytest.mark.parametrize("name", sorted(STRING_GAPS))
def test_import_text_inside_a_string_stays_zero(scans, name):
    ext = STRING_GAPS[name][0]
    assert {k: v for k, v in scans[2][f"{name}.{ext}"].items() if v} == {}
