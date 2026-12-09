---
description: "Milestones carry an issue's SUBJECT (what part of the product it is about), so an outside evaluator can find each part in one place; scope:/era: labels carry status. Read before filing or re-milestoning an issue."
---

# Milestones show subjects; labels show status

Owner, 2026-12-09: an outside evaluator should be able to open one milestone and see a part of the product, with its goal, approach and progress. Before this, the runtime's issues were spread over 15 milestones, and its product epic (#4710) sat in Gap Atlas.

An issue has only one milestone, so it holds the **subject**. Everything else goes in labels:

| Question | Where it lives |
|---|---|
| What part of the product is this about? | **milestone**, plus the matching `area:` label where one exists |
| Does a burned-estate program need it? (status) | `scope:core` / `scope:sweep` / `scope:frontier` / `scope:infra` |
| Which COBOL/CICS era? | `era:0..4` |

## Subject milestones with an `area:` label

| Milestone | Label | What goes there |
|---|---|---|
| **Runtimes ⚙️ — cobolrt, the COBOL Runtime for Java** (#44) | `area:runtime` | cobolrt behaviour, runtime rules and the rule register (`docs/language_status/cobolrt_rules.json`), compile/runtime options, Language Environment services, z/OS calibration |
| **Translator 🔄 — COBOL → Java Code** (#45) | `area:translator` | what the det translator emits or refuses: code shape, readability lifting, the Spring skeleton, standing refusal owners |
| **Mainframe Coverage 🖥️ — Dialects, Subsystems & Eras** (#46) | `area:mainframe-coverage` | which mainframe languages, dialects, subsystems (MQ, IMS DL/I, VSAM types, batch utilities, JCL execution, z/OS Connect), eras and platforms are handled |

Other open subject milestones keep their subject: Eagle Eye (structure-signal accuracy), Compiler call-graph comparison, Does It Actually Crit? (signal validity), Save Integrity, CICS Security, Friendly Fire, Survival Mode (L5), Charisma +10 (public face), Pit Crew (CI and the churn factory), Aerospace Expansion, Achievement Unlocked: Source Code Optional.

## Rules

1. Choose the subject milestone first. The `scope:` label says how urgent the issue is; it never chooses the milestone.
2. A live **campaign** milestone (currently Training Montage 2, #33, Blind Draw 2 prep) takes an issue only when the owner's focus names it. Still add the `area:` label, so the issue shows up in the subject's full history.
3. **Gap Atlas** (#30) is the last resort: use it only for a frontier issue no subject milestone fits.
4. Never file into a closed milestone.
5. Closed issues from before 2026-12-09 were folded into these milestones (2026-12-09) so the progress bar counts them. Issues in a milestone still open at the time (Training Montage 2, Blind Playthrough 1, Night Shift) kept that milestone and carry only the `area:` label. The "Full history" link in each description is the `area:` label search, which covers both.
6. Renaming a milestone means updating the verbatim citations (see `.claude/agents/issue-triage.md` step 5).
