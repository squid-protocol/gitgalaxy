---
description: "The rules for the root README and for the network of READMEs under it: tone, section order, collapsible sections, links, and the tests that pin them."
---
# How to Maintain the GitGalaxy README

This page holds the rules for the root `README.md` and for every other README in the repository. Use it each time
you touch one. The root README was rebuilt on 2026-12-06 after a seven-reviewer pass; its section order was
revised on 2026-12-24.

The root README uses neutral engineering language, without "I" or "we". The one exception is the BLAST origin sentence,
which is the owner's own (owner, 2026-12-31). Keep that
paragraph to its one point, that meaning can be inferred without a build. Do not explain how BLAST works.

The tone bar is the README's own "How it is validated" section. It states a limit before a reader has to find it,
and every claim links to something a reader can inspect (a ledger, a baseline file, a corpus).

## The seven rules

1. **Every superlative gets a number and a link in the same sentence, or gets cut.** "Fastest", "most precise" and
   "no one has done this before" are assertions. If the number does not exist yet, the claim belongs in
   `docs/readme_evidence_roadmap.md`.
2. **Plain terms first.** A project name for a mechanism (Rosetta, Crucible, answer key, estate) is explained in one
   plain sentence where it first appears, or it is not used. Internal labels (SOP numbers, most issue numbers) stay
   out of the visible text.
3. **No emoji as a section-heading decoration.**
4. **Every measured number names its sample size, its date and one thing it does not show.** The "What it has
   found" table has a Limit column for this reason. A finding with no stated limit is an incomplete finding.
5. **Show what it does first, then how to check it.** The first screen says what the tool is, who may use it and how
   to run it. The Quickstart is the second section. All validation sits in one section.
6. **Detail and caveats go in collapsible sections, on the README.** (Owner, 2026-12-06.) A reader should get the
   answer in the visible text and the full data one click away. Use `<details><summary><strong>...</strong></summary>`
   with a summary line that says what is inside. The function, call-graph and keyword validation each have their own
   collapsible section and stay on the README. Do not move them to another page to shorten it.
7. **The README is also the PyPI page.** A relative link or image is dead there. Every link in the root README is an
   absolute `https://github.com/squid-protocol/gitgalaxy/blob/main/...` URL, every image an absolute
   `raw.githubusercontent.com` URL, and every in-page link has an explicit `<a id>`. Other READMEs use relative links.

House style for all READMEs: American spelling, plain declarative sentences, no "not X but Y" constructions, no
closing morals, dates as YYYY-MM-DD.

## Wording that is settled

- **The scanner leads.** The translator is a section near the end, introduced as something the scanner supports.
  `pyproject.toml`'s `description` follows the same order.
- **"Checks", with an evidence level.** The translator "checks each ported program against the original COBOL" and
  records an evidence level. Do not write that a program is "proven": the reference run is GnuCOBOL, not z/OS
  (`.claude/rules/mainframe-evidence-policy.md`).
- **The license is stated before the install.** The first paragraph says the tool is free for noncommercial use.
  The Quickstart says that no key is needed, says that companies need a commercial license and can email
  to arrange a trial, and says what a commercial key does. Do not state a free trial or its length (owner, 2027-01-01).
- **Language counts.** Use the registry's two numbers (read down to the function, and recognized). A test pins both.
  If another count appears (the 73 code languages with signal contracts), say what it counts.

## Section order

1. **Hero**: name, a headline that states the problem it solves (owner, 2026-12-31), a bold line with language breadth
   and current speed (the language count is test-pinned to the registry and the speed is the latest batch average in the
   first tile), a short description that ends with the license and how a company arranges a trial, three stat tiles (average scan
   rate, languages, install dependencies), the nav row.
2. **Quickstart**: install, `gitgalaxy scan`, `--llm-only`, the Python floor, a short excerpt of a
   published brief with its link, the other modes.
3. **How it works** (owner, 2026-12-24: the call graph film goes front and center): the one-function film, then the
   call graph film with one paragraph on what each layer is checked against (the figures are in the validation
   section; only the call link precision and recall ranges are repeated here, always together), then the BLAST origin.
4. **What a scan gives you**: the scan film, the "You ask" table. Collapsed: the curl example, the seven reports,
   the brief's contents with the cics-genapp example, the language table.
5. **Is GitGalaxy a good scanner for your repo?**: what it reads and what hides from it, and the table of program types, labeled as a
   judgment. The probes and the list of gaps are in `docs/what_it_reads_well.md`. Change both together.
6. **Go further with a finished scan**: the home of the `gitgalaxy` commands, one table row each with the question it
   answers, and one collapsed worked example. Mark a new command with the version that adds it, so the note stays true on PyPI. A command that has not merged
   is not listed.
7. **What it has found**: one table, a row per study, with a Limit column. Add a row only for a published study.
8. **How it is validated**: the upper-bound caveat and the seven measurements. Collapsed, one section each: the
   three per-language matrices, function validation, call graph and import graph validation, keyword validation,
   cross-language consistency. Each embeds its full live chart from the `generated` branch, in place of a summary table
   (owner, 2026-12-24). When a chart and the text give different figures, say why beside the chart. In the
   keyword section each chart has a title and comes before its method, which is collapsed under it, and counts are left
   to the live charts (owner, 2026-12-31). Every chart follows the `chart-style` skill: color is the score, and bars run
   worst to best, left to right. Visible: what it
   does not claim.
9. **Every size, in seconds**: the chart, the batch average and one labeled single run. Refresh the tile, the text and the log link together when a new batch is published.
10. **What GitGalaxy is, and isn't**: two paragraphs and the tool table.
11. **CICS to Java, built on the scanner**: a short pointer, the progress chart, the CardDemo blog series as the
   worked example (owner, 2026-12-31), and a collapsed "how a port is made
   and checked" with its limit.
12. **Privacy and deployment**: a paragraph. Collapsed: the offline guarantee, command by command.
13. **Installation**: the three install lines and CI templates. Collapsed: zero-dependency mode.
14. **Repository map**: the README network's top level. Collapsed: sibling repositories and reference documents.
15. **License.**

Refresh the worked examples by rerunning `gitgalaxy scan --llm-only` on the same repositories. Do not edit their
numbers by hand. Generated pages (the progress chart, the language matrices, the keyword chart) are linked or
embedded from the `generated` branch and never copied into the README.

## The README network

Every README links up to its parent and down to its children, so a reader can start at the root and reach all of
them. `tests/tools/test_readme_network.py` enforces three things.

- **The file is named `README.md`**, uppercase.
- **A breadcrumb in the first 12 lines**, on its own line under the H1 title. It has one link per README above this
  one and then this folder's name in bold, for example
  `[GitGalaxy](../../README.md) / [gitgalaxy](../README.md) / **tools**`. A failing test prints the exact line.
  One plain sentence saying what the folder holds follows it.
- **A link to each child README.** A README's children are the READMEs whose nearest README above them is this one.
  A hub lists them in a table headed "In this folder".

Fixtures under `tests/fixtures/`, the published site under `docs/wiki/` and agent files under `.claude/` are outside
the network. A README that a tool generates carries the breadcrumb in its renderer, not by hand.

A README says what its folder holds and how to work in it. Long reference material belongs in a docs page that the
README links.

## Strings that tests pin

Changing these needs the test changed in the same PR, for a stated reason.

| Test | What it requires |
|---|---|
| `tests/tools/test_readme_hand_counts.py` | The language tile and table equal the registry. The speed tile has a date and a source link. "Every size, in seconds" has a "Single run, measured YYYY-MM-DD" label, names gitgalaxy-raw-output and ends at a `---` rule. The per-file vector count matches `docs/vectors.md`. Counts of sibling corpora are dated. Package and tool READMEs state counts that match the code. |
| `tests/tools/test_cli_contract.py` | Every `gitgalaxy scan` command shown uses real flags, and every environment variable named is one the engine reads. |
| `tests/tools/test_python_floor_targets.py` | README, CONTRIBUTING and `gitgalaxy/README.md` state the Python floor. |
| `tests/tools/test_readme_network.py` | The network rules above. |
| `tests/doc_refs_audit.py --ci` | Paths, links, flags and modules named in hand-written docs exist. |

## Before adding a claim

Does the claim have a link a reader can click to verify it, today, in this repository or a sibling? If yes, write it
with the link, its date and its limit. If no, add it to `docs/readme_evidence_roadmap.md` with a concrete trigger. A
claim in the README is true today.

## Before a PR that touches a README

1. Read your diff against the seven rules, line by line.
2. Re-check every number you touched against its source file, and update its date.
3. Run the tests in the table above.
4. If the change unlocks a roadmap item, move that row to "Shipped" in the same PR.
5. If a section moved or was renamed, keep its old `<a id>` so inbound links survive, and update this page.

See `.claude/skills/readme-maintenance/SKILL.md` for the skill wrapper, `docs/how_to_write_release_notes.md` for
release notes, and `docs/document_alignment_guide.md` for which page backs each README claim.
