# Pre-registration: IMS DL/I reach census (#4893), a metadata-only candidate draw

*Status: registered 2026-12-08 before any crawl, draw or target. The owner approved the metadata-only crawl the same day (section 0 (a)); the crawl is run after this file's commit and nothing has been drawn. any change after a candidate list exists counts as a deviation and is recorded where the list is published.*

This file adapts [`estate_batch_preregistration.md`](estate_batch_preregistration.md) (#3806) to **IMS**. Sections not restated here (blindness rule, weighting, drand draw, ineligible list, known limits of a public-code estate) apply unchanged, with "IMS program" for "batch program".

## Why this exists
A scan of the 9 census clones (`CICS_CENSUS_CORPORA`) and the 9 burned / local corpora, by counting tool only, found IMS DL/I in **one burned corpus (CardDemo: 7 files, 4 PSBs, 4 DBDs)** and in **one census file, which mentions `CBLTDLI` (unread, so call or comment is unknown)**. DSF holds 157 PL/I `PLITDLI` files, out of scope for the COBOL translator. The census was drawn with BMS / CSD evidence (a CICS filter), which excludes IMS batch and IMS TM estates. So the DL/I runtime (#4893) has been proven only where it was built, and its reach on estates nobody tuned it for is unmeasured. Policy rule 5 (`.claude/rules/mainframe-evidence-policy.md`): build the level estate first; its first run is the first-time number, measured once.

This draw produces the **candidate list only**. It is not a trial: no code is translated, run or proven here.

## 0. Owner decisions
- (a) **Answered 2026-12-08 (owner, in the session):** the metadata-only crawl is approved, on the condition in section 1 that the 17 CICS and 37 batch held-back candidates are never listed. `tests/tools/estate4_draw.py build --kind ims` still refuses to run without `--approved-by-owner`.
- (b) **Pending:** does PL/I-only IMS (`PLITDLI`) count? Default here: **no**, the pool is repositories whose GitHub primary language is COBOL, and the translator is COBOL to Java.
- (c) **Pending:** how many estates to draw (the batch draw used three rounds without replacement). The target round is **not set** until (a) is answered; it is written into the candidates page before the draw.

## 1. Target selection (blind)
- Candidates are public COBOL repositories with IMS evidence, **not** on the ineligible list (`INELIGIBLE_LIST` / `BURNED_NAMES` in `tests/tools/estate4_draw.py`) and not development data (`estate4_devdata_repos.json`).
- Chosen from metadata only (name, licence, size, language stats, file names). **Nobody, human or agent, opens a candidate repository's code or README**; tools count only, with aggregate output. No edited, patched or excerpted copy is made (owner rule, #7709).
- `/search/code` stays forbidden by the allow-list: IMS evidence cannot be read from code, only inferred from file names.
- **Held-back blind repos are never listed.** A repo on the committed CICS candidate list (17) or batch candidate list (37) is held for a later blind trial of that kind; the IMS list drops it (`held_back_blind_repos()`), so drawing an IMS estate cannot spend one. How many IMS-bearing repos this removed is recorded in the filter counts (`R7a`), so the prevalence answer stays honest.
- Method: weighted random draw, drand round fixed in advance, `seed = sha256(randomness + sha256(candidates file bytes))`, successive rounds without replacement.

## 2. Eligibility rules for the candidate list
Rules 1-3 and 5-8 are the CICS rules verbatim (public non-fork, not owned by `squid-protocol` / `jmesquib`; SPDX in {MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, 0BSD, EPL-2.0}; COBOL >= 20,000 bytes; 5-300 COBOL program files; not ineligible; not development data; not a copy of a burned estate). Rule 4 changes:

4. **IMS evidence from file names only:** >= 1 file ending `.psb`, `.dbd`, `.psbgen` or `.dbdgen` (case-insensitive), or any file under a folder named `psb`, `dbd` or `ims`. BMS / CSD / JCL files are neither required nor excluded.

## 3. Weighting
`weight = 1 + foreign + hard`, unchanged (`hard` already counts `.dbd` / `.psb` as its Db2/IMS item). The candidate records also carry `ims_files` (count of rule-4 files) for reading the list; it does not enter the weight.

## 4. Known limits, stated in advance
- **A PSB or DBD in a tree is not a DL/I call.** File names say the estate defines IMS databases, not that its COBOL calls them, and they cannot tell DL/I (database calls, which #4893 models) from IMS TM / MFS (message processing, refused by name in register I5). Reach is therefore measured **after** the draw, by counting tool over the chosen clone (`CBLTDLI`, `AIBTDLI`, `CEETDLI`, `EXEC DLI`, `ENTRY 'DLITCBL'`, I/O-PCB message calls), aggregate output only.
- **Pool bias:** GitHub primary language COBOL only. An estate whose primary language is PL/I, assembler or JCL is invisible to the search.
- **Expected supply is thin.** Real IMS estates are mostly proprietary. If fewer than 5 repositories are eligible the build stops and writes a partial-counts file (the batch behaviour), and the answer to "how often does IMS appear in public COBOL" is that count.
- Oracle: GnuCOBOL plus our model of DL/I, not IMS (register I5). Public code may be in a model's training data.

## 5. What this PR does
It adds the `ims` kind to the draw tool (`--kind ims`, separate output files, the rule-4 test above, the owner-approval guard, an `ims_files` field) and this file. It does not crawl, list candidates, or draw.
