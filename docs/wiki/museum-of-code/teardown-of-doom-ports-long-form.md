---
title: "Teardown of DOOM Ports (Long Form): What Survives in 53 DOOM Descendants"
description: "The long-form teardown of 53 DOOM descendants in 17 languages: the claimed family tree, layer-by-layer survival, comments as a Rosetta stone, borrowing between cousins, progenitors per subsystem, and an interactive function finder."
---
# Teardown of DOOM ports (long form)

**How many ways can you build DOOM?**

*By Joe Esquibel · November 2026 · made with the [GitGalaxy](https://github.com/squid-protocol/gitgalaxy) code-scanning engine · full study: [doom-dna](https://github.com/squid-protocol/doom-dna) · short version: [DOOM's DNA](teardown-of-doom.md)*

*How many ways can you build a byte-for-byte perfect copy of DOOM, and when two programs play the same game, what of the original's code is still in there?*

In 1997 id Software released the source code of DOOM (`linuxdoom`, about 780 C functions). Since then people have rebuilt it hundreds of times. This repository studies **53 of those programs, written in 17 languages**:

| how it was built | programs | examples |
|---|---:|---|
| the original | 1 | `linuxdoom` (C, 1997) |
| ports and forks that kept the C/C++ code | 29 | Chocolate Doom, Crispy, PrBoom+, GZDoom, Doom 3 BFG's DOOM Classic |
| **translated** into another language | 9 | Go, C#, Java, Kotlin, Scheme, Dart, Crystal, Fortran, SQL |
| engines **rebuilt from scratch** that play the same game files | 9 | Rust, C#, F#, JavaScript (rendered in CSS), SNES assembly (one is a thin Rust wrapper) |
| DOOM-like games written by people | 3 | a COBOL raycaster, a Python and a Go 3D shooter |
| DOOM-like games written by **AI coding agents** | 2 | COBOL raycasters written by Claude and by Codex |

Twelve unrelated programs serve as controls: Quake, Quake II, Lua, nginx, curl, LevelDB and others.

How close is "the same"? It varies. Among the 44 programs in the original manifest, what each README claims:
* **3 claim to be faithful.** Chocolate Doom promises an "accurate reproduction of the original DOS versions of the games, including bugs".
* **9 claim to be compatible.** Five of them (Crispy Doom, PrBoom+, Odamex, Inter-Doom and room4doom) say they replay the original's recorded demos. A demo stays in sync only if every game tic is computed exactly as the original computed it.
* **10 call themselves enhanced** and **9 say they diverge.**
* **The raycasters only look like DOOM.**

So there are many ways to build DOOM, and a few ways to build an exact copy. One of those copies, room4doom, is a Rust rewrite that shares almost no code with the original. The question this study asks is **what survives**: when two programs demonstrably do the same thing, do the function names survive? The call graph? The comments? The data structures?

## The family tree they claim

![The declared family tree: linuxdoom at the root, C/C++ forks in blue, translations in orange, from-scratch engines in green, DOOM-like games in yellow and pink](doom-dna/family_tree.png)

This is the tree the programs **claim**, drawn from what each README says about its parent ([`manifest/`](https://github.com/squid-protocol/doom-dna/tree/main/manifest)). Chocolate Doom and PrBoom+ are the great-grandparents of most modern ports; Mocha Doom (Java) begat a Kotlin port; a Crystal port descends from PureDOOM. The boxed programs name no parent in the corpus. Two dashed lines are declared ancestries that were rebuilt from scratch: iron-doom says it ports Chocolate Doom, room4doom says it worked from the 3DO source.

Most of the experiments below ask whether **the code itself** confirms this tree, without trusting the READMEs.

## What we learned

### 1. Unrelated code shares nothing on the calibrated layers
Every measurement here is checked against code that is not DOOM. Quake, Lua, nginx, curl, a Go terminal library, a Rust game library and three independent DOOM look-alikes give **zero matches** on comments, call vocabulary and fields touched (E22, E23, and the held-out replication E26). So when these layers find something, it was inherited, not coincidence.

Raw structure is the exception. Name-blind shape matching can pair unrelated functions: in E9 it flagged 60 of them, and E12's extension step emits pairs even on control programs. That is why every structural pair must beat shuffled decoys before it counts.

### 2. A copied function stays recognisable through several separate layers
A function is more than its code. We measure each of these on its own, with its own calibrated cutoff:

| layer | what it is | erased by |
|---|---|---|
| **name** | `P_DamageMobj` | renaming (rare); but rewrites reuse names without the code |
| **code text** | the tokens of the body | any edit, reformat or translation |
| **body shape** | size, arguments and keyword counts, language-free | restructuring |
| **wiring** | which functions it calls and is called by | re-architecture |
| **comments** | the prose around it | rewriting by a new author |
| **call vocabulary** | the names of the functions it calls | API redesign |
| **fields touched** | the struct members it reads and writes (`mo->momx`) | a new data model |

![Heatmap: share of linuxdoom functions whose layer was kept, port by port and layer by layer](doom-dna/layer_atlas.png)

Close forks keep almost everything. Translations lose code text and body shape (they can't be compared across languages) but keep names, comments, call vocabulary and fields. Re-architected engines keep names and little else. *The name column runs high partly because names help choose each function's partner, so read it as an upper bound.*

**Try it: the function finder.** Pick any of linuxdoom's functions and see which function each of 26 DOOM ports was matched to, with no names used. Each match shows how it was found: an identical fingerprint, a look-alike, a call-graph seed, or 1–3 hops of extension. It also shows whether the source text or the name agrees. Nine unrelated programs sit at the bottom as controls, so you can see what a false match looks like. [Open full screen →](doom-dna/finder/finder.html)

<iframe src="../doom-dna/finder/finder.html" title="DOOM function finder" loading="lazy" style="width:100%;height:760px;border:1px solid #ddd;border-radius:8px"></iframe>

The same picture averaged by kind of descendant: the layers come off in stages as a port drifts.

![Average share of the original's functions whose layer was kept, by kind of descendant](doom-dna/layer_stages.png)


### 3. Comments are a Rosetta stone
![Bar chart: share of linuxdoom's comment paragraphs found again in each program](doom-dna/comment_survival.png)

When people port code, they carry the comments across, even into another language. The Java port keeps **81%** of linuxdoom's comment paragraphs, its Kotlin descendant 78%, the Crystal port 73%, the Go port 53%. Every from-scratch engine, every look-alike, both AI-written COBOL games and every control sit at or near **0%**. Matched comment by comment, the comment layer's matches were 96–100% correct under blind audit (E22). A human spot check agreed on 14 of 14 real pairs.

### 4. Names survive best, and they also lie
Names are almost never changed in a port (Chocolate Doom keeps 99.5%). But rewrites reuse DOOM's names for code they wrote themselves: the "false friend". A name match alone does not prove inheritance; it needs a second layer beside it.

### 5. The call graph survives translation, but not a new architecture
Go and Scheme ports keep linuxdoom's cross-subsystem wiring about as well as Chocolate Doom does, and name-blind seed-and-extend matching recovers 76% of the Go port's functions from shape and wiring alone. iron-doom, which declares itself a Chocolate Doom port but was rebuilt in an entity-component (ECS) design, keeps **none** of it.

### 6. You can build the same game with none of the original's DNA
The engines rebuilt from scratch play DOOM's own game files; room4doom even claims complete demo compatibility. The AI agents built working DOOM-like games. Yet they share almost nothing with linuxdoom's code. The rest share nothing beyond reused names. room4doom, which worked from the 3DO source, keeps a trace: 14% of comment paragraphs, and a minority of fields at its matched functions. **Inheritance in code is a fact about copying, not about behaviour.** The number of ways to build DOOM is unbounded; the number of ways to *inherit* it is the tree above.

### 7. Byte-for-byte behaviour can be tested one function at a time
DOOM records demos as player inputs, so a demo replays correctly only if every game tic is computed exactly as the original computed it. That gives a behavioural ground truth (E20, on the [`e13-demo-pilot`](https://github.com/squid-protocol/doom-dna/blob/e13-demo-pilot/results/e20/E20_REPORT.md) branch). A port's version of a function is swapped into Chocolate Doom and the demos are replayed:
* **The test works:** identity swaps pass 113 of 113, and strict decoys pass 0 of 44.
* **Of 55 swaps that compiled, 31 kept every demo in sync,** almost all of them near-copies (24 of 25).
* **Only 22% of proposed swaps compile,** so the confirmatory version could not be run.

Related experiments break functions on purpose (E13–E17). Matched functions break the same way when given the same one-token bug (E14). A break dictionary finds a faulty function far better than standard fault localisation in managed-doom (top-5 0.97 against 0.36, E16).

### 8. Borrowing between ports is visible
Ports borrow from cousins, not just parents: Eternity and Odamex carry Chocolate Doom's text-mode UI library, found name-blind (76–84% of it recovered). The comment and call-vocabulary layers also found **Quake's code inside two DOOM ports** (doom-ios and odamex), across files no name match would flag.

**Each port's real parents, part by part.** The original's call graph splits by itself into 16 parts (monsters, the 3D renderer, doors and lifts, the automap, the sound daemon and so on); 100 reruns give the same groups. Sort a port's functions into those parts and colour each by the progenitor it traces to:

![Each port's functions by subsystem, coloured by the progenitor they trace to](doom-dna/progenitors.png)

* **Crispy Doom** traces 1,203 functions to Chocolate Doom, its parent, against 516 straight from the original.
* **Nugget Doom** is mostly Woof, its parent (1,556 functions).
* **doom-ios** carries nearly as much PrBoom+ (318 functions) as original code (398), though it never mentions PrBoom+.
* **gore**, the Go translation, comes straight from the original.
* **The controls:** Quake traces 37 of its 5,351 functions to DOOM, and Lua none.

**Try it: the subsystem map.** Every port, part by part, every function coloured by where it came from. [Open full screen →](doom-dna/subsystem-map.html)

<iframe src="../doom-dna/subsystem-map.html" title="DOOM call-graph subsystem map" loading="lazy" style="width:100%;height:760px;border:1px solid #ddd;border-radius:8px"></iframe>


### 9. Layers fade over time, at different rates, in bursts
Followed through 21 years of Chocolate Doom's history (E24), the share of linuxdoom functions still kept is: fields 0.87, names 0.78, code text 0.71, comments 0.70, call vocabulary 0.66, body shape 0.61. The losses come in bursts tied to growth and rewrites, not as a steady clock.

### 10. What did not hold up
We expected the layers to be lost in a fixed order: code text first, then comments, then fields. On the programs the method was developed on, blind readers confirmed that order (E25). On 30 programs never measured before, they did not: the expected direction was confirmed in only about a third of cases, and the reverse appeared in a fifth (E26). **The layers are distinct, calibrated instruments, each reliable in its own range, not a ladder.** Most apparent disagreements between layers were measurement, not real dissociation.

## How a port is found without reading a name

![How the method finds a port: linuxdoom (C) against its Go port gore](doom-dna/seed-extend.gif)

linuxdoom (C, 777 functions) against gore, its Go port (996 functions), run through [structural-fingerprint-scanner](https://github.com/squid-protocol/structural-fingerprint-scanner) (`sfs lattice-compare`). [MP4](https://github.com/squid-protocol/doom-dna/blob/main/docs/media/seed-extend.mp4)

1. **Read.** Each function becomes a shape: its size, arguments and 32 keyword-family counts, at a place in its call graph. Names are hidden.
2. **Match.** Optimal transport (FGW) pairs functions whose shape *and* call-graph position agree. The strongest pairs that pick each other become anchors.
3. **Extend.** For 3 hops, a caller or callee of a matched function pairs with its partner's closest unclaimed neighbour.
4. **Check against decoys.** Each pair must beat shuffled look-alike functions to count (gore: 121 of 598 pairs; rust-doom, a rewrite: 0 of 123; random pairing: 0 of 777).
5. **Grade with the answer key.** Names, never used, grade it: 108 of the 121 are the same function.

The film's numbers come from the `sfs` library at engine `9f213ab83`; this study's own sweeps differ slightly (see [sfs `docs/media/README.md`](https://github.com/squid-protocol/structural-fingerprint-scanner/blob/main/docs/media/README.md)).

## How the study is run
* **Registered first.** Every confirmatory experiment is written down before it is run (`preregistration/`), reviewed by two independent reviewers (Gemini and Claude), and frozen. Code is committed and hashed before results exist.
* **Failures are reported.** Several headline predictions failed (E22 P3, E23 C1, E24's controls, E25, E26 P3); each failure is written up with what it changed.
* **Decoy-calibrated cutoffs.** Each layer's match threshold comes from a target-decoy false-discovery estimate, borrowed from proteomics, not from tuning.
* **Blind audits.** Model readers, and the owner for a spot check, judge masked pairs without knowing which are decoys.

**More to explore:** the earlier [interactive edition](doom-dna/index.html) (follow any function through every descendant, and compare wiring maps side by side).

**Every experiment, its question and its outcome: [docs/EXPERIMENTS.md](https://github.com/squid-protocol/doom-dna/blob/main/docs/EXPERIMENTS.md).**
The framework note: [docs/notes/FUNCTION_IDENTITY_LAYERS.md](https://github.com/squid-protocol/doom-dna/blob/main/docs/notes/FUNCTION_IDENTITY_LAYERS.md).

## Licensing and attribution
Measurements only: no third-party source code, comment text or WAD/game data is committed. Every program in the manifests carries an explicit OSI or CC0 licence. "DOOM" is used descriptively; this project is not affiliated with or endorsed by id Software, ZeniMax Media or Microsoft.
