"""solidity strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore
from _timing import assert_scales_linearly  # noqa: E402 # type: ignore

# ==============================================================================
# SOLIDITY: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #611)
# ==============================================================================
SOLIDITY_RULES = LANGUAGE_DEFINITIONS["solidity"]["rules"]

_SOLIDITY_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "if (x) { return; }", "uint256 amount = 5;"),
    ("args", "function transfer(address to, uint256 amount) public {", "transfer(to, amount);"),
    ("structural_boundaries", "pragma solidity ^0.8.20;", "transfer(msg.sender, amount);"),
    ("func_start", "function transfer(address to) public {", "transfer(to, amount);"),
    ("class_start", "contract Token {", "// contract Token {"),
    ("safety", 'require(x > 0, "must be positive");', "requirement = 5;"),
    ("safety_bypasses", "unchecked { x++; }", "uncheckedValue = 5;"),
    ("high_risk_execution", "selfdestruct(payable(owner));", "selfDestructTimestamp = 0;"),
    ("api", "function foo() external {", "externally_verified = true;"),
    ("state_mutation", "balances[msg.sender] = amount;", "balances[msg.sender] == amount;"),
    ("dead_code", "// function foo() public {", "// just a note"),
    ("doc", "/// @notice does a thing", "// regular comment"),
    ("test", "assertEq(a, b);", "contestant = msg.sender;"),
    ("globals", "msg.sender", "messageHash = keccak256(data);"),
    ("generics", "mapping(address => uint256) public balances;", "uint256[] public balances;"),
    ("scientific", "keccak256(abi.encodePacked(x));", "sha256Hash = compute();"),
    ("reflection_metaprogramming", "fallback() external payable {}", "callingConvention = 1;"),
    ("import", 'import "./Token.sol";', "// import legacy code, no longer used"),
    ("ownership", "/// @author Jane Doe", "// SPDX-License-Identifier: MIT"),  # #2882 C2: a license is not an owner
    ("planned_debt", "// TODO: optimize gas", "// See our TODOS backlog for details"),
    ("fragile_debt", "// HACK: workaround for reentrancy", "// this approach is a bit hacky"),
    ("spec_exposure", "// ERC-20 compliant", "ERC721 compliant"),
    ("events", "emit Transfer(from, to, amount);", "eventuallySettled = true;"),
    ("memory_alloc", "new uint256[](10);", "renewed = true;"),
    ("inline_asm", "assembly { let x := 1 }", "assemblyLine = 5;"),
    ("debug_prints", 'console.log("debug");', "consoleWidget.render();"),
    ("explicit_casts", "uint256(x);", "uint256 x;"),
    ("panics_and_aborts", 'revert("error");', "revertedCount += 1;"),
    ("bitwise_ops", "a & b;", "a && b;"),
    ("immutability_locks", "uint256 public constant MAX = 100;", "constantlyUpdated = true;"),
    ("cleanup", "delete balances[msg.sender];", "deletedAt = block.timestamp;"),
    ("encapsulation", "uint256 private secret;", "privatelyOwned = true;"),
    ("serialization_parsing", "abi.encode(a, b);", "abi.encodeWithSignature('foo()');"),
    ("time_date_logic", "uint256 x = block.timestamp + 1 days;", "blockNumber = block.number;"),
    ("ipc_rpc_bridges", "target.delegatecall(data);", "target.call(data);"),
    # --- Issue #1072: signature keys with zero _SIMPLE_CASES coverage ---
    ("hardcoded_secrets", 'secret = "0xABCDEF1234567890";', 'secretary = "Jane Doe";'),
]


@pytest.mark.parametrize("signature,positive,negative", _SOLIDITY_SIMPLE_CASES)
def test_solidity_signature_positive_and_negative(signature, positive, negative):
    pattern = SOLIDITY_RULES[signature]
    assert pattern is not None, f"solidity's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"solidity {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"solidity {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


_SOLIDITY_ADVERSARIAL_CASES = [
    # --- branch ---
    ("branch", "uint256 x = a ? b : c;", "uint256 amount = 5;"),
    ("branch", "do { x--; } while (x > 0);", "try feed.getData(token) returns (uint v) {"),  # 2822 corollary 1
    ("branch", "if\n(x)\n{", "assembly { let x := 5 }"),
    ("branch", "while(true){}", 'string memory name = "foo:bar";'),
    ("structural_boundaries", "continue;", "amount = 5;"),  # 2832: unconditional transfer, relocated to boundaries
    # --- args ---
    ("args", "function\ntransfer\n(address to) public", "transfer(to, amount);"),
    ("args", "modifier onlyOwner\n() {", "emit Transfer(msg.sender);"),
    ("args", "event Transfer(\naddress indexed from,\naddress indexed to\n);", "revert Unauthorized(msg.sender);"),
    ("args", "error Unauthorized\n(\naddress caller\n);", 'require(x > 0, "error");'),
    ("args", "constructor\n(\n) payable", "if (x) { return; }"),
    # --- func_start ---
    ("func_start", "    function \n transfer \n(address to) public {", "transfer(to);"),
    ("func_start", "\tmodifier\nonlyOwner\n() {", "functionType = 5;"),
    ("func_start", "    receive\n(\n)\nexternal payable {", "receiveFn();"),
    ("func_start", "    fallback\n(\n)\nexternal", "fallbackFn();"),
    # --- class_start ---
    ("class_start", "contract Token\nis\nERC20 {", "// contract Token {"),
    ("class_start", "abstract  contract  Token \n{", 'contractName = "Token";'),
    ("class_start", "interface\nIToken\n{", "contractingParty = 0x0;"),
    ("class_start", "library\nMath\n{", "libraryAddress = 0x123;"),
    ("class_start", "contract\nToken\n \nis\nERC20\n{", "abstracted = true;"),
    ("class_start", "    struct Point {", "structure = 1;"),
    ("class_start", "enum\nState\n{", "enumerate(x);"),
    # --- structural_boundaries ---
    ("structural_boundaries", "pragma\nsolidity\n^0.8.20;", 'pragmaVersion = "0.8";'),
    ("structural_boundaries", "uint256\npublic\nconstant", "uint256Amount = 5;"),
    ("structural_boundaries", "mapping\n(\naddress\n=>\nuint256\n)", "addressBook[msg.sender];"),
    ("structural_boundaries", "struct\nUser\n{", "structData = 0;"),
    ("structural_boundaries", "enum\nState\n{", "enumValue = 1;"),
]


@pytest.mark.parametrize("signature,positive,negative", _SOLIDITY_ADVERSARIAL_CASES)
def test_solidity_signature_adversarial(signature, positive, negative):
    pattern = SOLIDITY_RULES[signature]
    assert pattern is not None, f"solidity's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"solidity {signature!r} failed to match positive adversarial case: {positive!r}"
    if negative is not None:
        assert not pattern.search(negative), (
            f"solidity {signature!r} incorrectly matched negative adversarial case: {negative!r}"
        )


@pytest.mark.parametrize(
    "line",
    [
        "error Unauthorized(address caller);",
        "    error InsufficientBalance(uint256 available, uint256 needed);",
        "event Transfer(address indexed from, address indexed to, uint256 value);",
        "    event\nApproval\n(address owner);",
    ],
)
def test_solidity_func_start_ignores_error_and_event_declarations_11122(line):
    """An error or event declaration opens no executable block (func_start contract), so it is no function start."""
    assert not SOLIDITY_RULES["func_start"].search(line)


def test_solidity_func_start_still_counts_the_block_openers_11122():
    pattern = SOLIDITY_RULES["func_start"]
    for line in ("function f() external;", "modifier m() {", "constructor(uint x) {", "fallback() external {"):
        assert pattern.search(line), line


def test_solidity_args_redos_immunity():
    pattern = SOLIDITY_RULES["args"]
    poison = "function foo(" + "a, " * 40000
    assert_redos_immune(pattern, poison, timeout_sec=3.0)


def test_solidity_func_start_name_capture_and_redos_immunity():
    pattern = SOLIDITY_RULES["func_start"]
    m = pattern.search("function transfer(address to) public {")
    assert m is not None
    assert m.group(1) == "transfer"

    m2 = pattern.search("modifier onlyOwner() {")
    assert m2 is not None
    assert m2.group(1) == "onlyOwner"

    poison = "function" + " " * 60000
    assert_redos_immune(pattern, poison, timeout_sec=3.0)


def test_solidity_class_start_captures_name_with_inheritance():
    pattern = SOLIDITY_RULES["class_start"]
    m = pattern.search("contract Token is ERC20 {")
    assert m is not None
    assert m.group(1) == "Token"

    m2 = pattern.search("abstract contract Base {")
    assert m2 is not None
    assert m2.group(1) == "Base"

    m3 = pattern.search("interface IERC20 {")
    assert m3 is not None
    assert m3.group(1) == "IERC20"

    m4 = pattern.search("    struct Point {\n        uint x;\n    }")
    assert m4 is not None
    assert m4.group(1) == "Point"

    m5 = pattern.search("enum State { Open, Closed }")
    assert m5 is not None
    assert m5.group(1) == "State"

    poison = "contract" + " " * 60000
    assert_redos_immune(pattern, poison, timeout_sec=3.0)


def test_solidity_import_dependency_capture():
    dep_pattern = SOLIDITY_RULES["_dependency_capture"]
    m = dep_pattern.search('import "./interfaces/IToken.sol";')
    assert m is not None
    assert "./interfaces/IToken.sol" in m.groups()

    m2 = dep_pattern.search('import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";')
    assert m2 is not None
    assert "@openzeppelin/contracts/token/ERC20/IERC20.sol" in m2.groups()


def test_solidity_import_after_another_statement_on_one_line():
    """#10715: the second `import` of a line is captured, and `import` text mid-statement is not."""
    pattern = SOLIDITY_RULES["_dependency_capture"]
    line = 'import "./A.sol"; import {B} from "./B.sol";contract C {} import * as D from "./D.sol";'
    assert [m.group(1) for m in pattern.finditer(line)] == ["./A.sol", "./B.sol", "./D.sol"]
    assert len(SOLIDITY_RULES["import"].findall(line)) == 3
    assert pattern.search('uint x = y import "./A.sol";') is None


def test_solidity_ipc_rpc_bridges_boundary_regressions():
    """
    Regression test for 2 real bugs found inside the shared \\b(...)\\b
    wrapper:
    - `.call{value:` ends on `:` (non-word), so the trailing \\b only fired
      when a word char immediately followed -- the idiomatic spaced form
      `target.call{value: amount}(...)` never matched at all.
    - `emit\\s+[A-Z]` only ever consumed a single uppercase letter (no `+`/
      `*`), so for any real multi-character event name the char right
      after the matched letter was itself a word char -- word-to-word is
      not a \\b transition, so the trailing \\b failed for every event name
      longer than one letter (effectively all of them).
    """
    pattern = SOLIDITY_RULES["ipc_rpc_bridges"]
    assert pattern.search('(bool ok, ) = target.call{value: amount}("");'), (
        "the idiomatic spaced .call{value: ...} form still didn't match"
    )
    assert pattern.search('target.call{value:amount}("");')
    # #2898: `emit Event(` is events' token alone now -- the ipc arm was removed.
    assert not pattern.search("emit Transfer(from, to, amount);")
    assert pattern.search("target.delegatecall(data);")
    assert pattern.search("target.staticcall(data);")
    assert pattern.search("selfdestruct(payable(owner));")


def test_solidity_generics_nested_mapping_redos_immunity():
    """
    Regression test for a confirmed real O(n^2) ReDoS: the nested
    alternative's `[^)]+` was unbounded. Against an adversarial run of
    `mapping(mapping(uint => ` with no closing paren, this scaled
    ~4x per doubling of n (0.18s/0.72s/2.86s/11.4s at n=5k/10k/20k/40k)
    before being bounded to `{1,200}`.
    """
    pattern = SOLIDITY_RULES["generics"]
    poison = "mapping(" + "mapping(uint => " * 40000
    assert_redos_immune(pattern, poison, timeout_sec=3.0)

    # Correctness must survive the bound: real nested mappings still match.
    assert pattern.search("mapping(address => mapping(address => uint256)) public allowances;")
    assert pattern.search("mapping(address => uint256) public balances;")


def test_solidity_ambiguity_sweep_shared_literals_are_not_bugs():
    """
    Documents 4 pairs the automated ambiguity sweep flagged for sharing
    literal keywords ("function"/"contract"): args<->dead_code,
    args<->func_start, class_start<->dead_code, dead_code<->func_start.
    dead_code's leading `//` comment-prefix requirement fully
    disambiguates it from func_start/class_start (which are line-anchored
    and never match a commented-out line), and args<->func_start both
    correctly firing on the same real `function foo(...) {` line is
    intentional overlap, not a false collision.
    """
    args = SOLIDITY_RULES["args"]
    dead_code = SOLIDITY_RULES["dead_code"]
    func_start = SOLIDITY_RULES["func_start"]
    class_start = SOLIDITY_RULES["class_start"]

    live_func = "function transfer(address to, uint256 amount) public {"
    assert args.search(live_func) and func_start.search(live_func), (
        "both args and func_start should legitimately match the same live function signature"
    )
    assert not dead_code.search(live_func), "dead_code incorrectly matched a live (non-commented) function"

    commented_func = "// function transfer(address to) public {"
    assert dead_code.search(commented_func)
    assert not func_start.search(commented_func), "func_start incorrectly matched a commented-out function"

    live_contract = "contract Token is ERC20 {"
    assert class_start.search(live_contract)
    assert not dead_code.search(live_contract)

    commented_contract = "// contract Token {"
    assert dead_code.search(commented_contract)
    assert not class_start.search(commented_contract), "class_start incorrectly matched a commented-out contract"


def test_solidity_return_not_counted_as_branch_regression():
    """#2545: `return` must not phantom-count as a branch -- no checked sibling
    language counts bare return. Moved to structural_boundaries (not just deleted,
    since solidity had no other rule tracking it)."""
    branch = SOLIDITY_RULES["branch"]
    structural = SOLIDITY_RULES["structural_boundaries"]

    assert not branch.search("return x;"), "bare return must not count as branch"
    assert not branch.search("function f() public returns (uint) { return 1; }"), (
        "return in a real function must not count as branch"
    )
    assert branch.search("if (x) return 1;"), "the real if must still count as branch"
    assert len(branch.findall("if (x) return 1;")) == 1, "only the if should match, not the return"
    assert structural.search("return x;"), "return must now be tracked via structural_boundaries"


def test_solidity_structural_boundaries_redos_immune_after_return_addition():
    assert_redos_immune(SOLIDITY_RULES["structural_boundaries"], "return " * 20000, timeout_sec=3.0)


def test_solidity_doc_block_and_line_marker_count_once_regression():
    """
    #2672: `/\\*\\*`/`///` and the NatSpec tags (`@param`, `@notice`, ...)
    were independent alternatives, so one NatSpec comment counted doc
    proportional to its tag density -- the #2658 shape. Block form pairs
    into a single bounded (0,15000 chars) non-greedy span; the line-marker
    form (`///`) now swallows the rest of its line so a tag on the same
    line as the marker is one hit, not two.
    """
    doc = SOLIDITY_RULES["doc"]

    block = "/**\n * @param argv probe input\n */\n"
    assert len(doc.findall(block)) == 1, "a single NatSpec block must count once, not once per tag"

    one_line = "/// @param flag the probe input\n"
    assert len(doc.findall(one_line)) == 1, "a single `///` line with a tag must count once, not twice"

    two_lines = "/// @notice does a thing\n/// @param flag the probe input\n"
    assert len(doc.findall(two_lines)) == 2, "two `///` lines still count once per line (explicit non-goal)"


def test_solidity_doc_bare_tag_outside_marker_still_counts_regression():
    """#2672: a NatSpec tag outside any `///`/`/**` marker must still count."""
    doc = SOLIDITY_RULES["doc"]
    assert doc.search("@dev standalone tag outside any doc comment")


def test_solidity_doc_block_redos_immune_regression():
    """#2672 ReDoS probes: unterminated `/**` and a very long unterminated `///` line must fail closed quickly."""
    assert_redos_immune(SOLIDITY_RULES["doc"], "/**" + "x" * 200000, timeout_sec=3.0)
    assert_redos_immune(SOLIDITY_RULES["doc"], "///" + "x" * 200000, timeout_sec=3.0)


def test_solidity_data_location_keyword_is_not_a_cast():
    """`memory` / `storage` / `calldata` after a type name declare a location; only `uint256(x)` converts."""
    casts = SOLIDITY_RULES["explicit_casts"]
    assert casts.search("uint256(x);")
    assert not casts.search("uint256 memory x;"), "explicit_casts incorrectly matched a memory location keyword"


@pytest.mark.parametrize("unit", ['\\"', "\\'", '"\\', "'\\"])
def test_solidity_import_literal_spans_are_linear_on_unclosed_quotes(unit):
    """#10715: an unclosed quote is read once, not once again from every later quote."""
    spans = re.compile(LANGUAGE_DEFINITIONS["solidity"]["import_skip_literal_spans"])
    assert_scales_linearly(lambda n: list(spans.finditer(unit * n)), 20_000, 80_000)
