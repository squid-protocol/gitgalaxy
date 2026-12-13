---
title: "DOOM's DNA: What Survives When Code Is Copied, Translated and Rebuilt"
description: "53 programs descended from DOOM's 1997 source, in 17 languages: a function's identity comes in layers that come off in stages, borrowed code shows up between cousins, and each port's real parents show up part by part."
---
# DOOM's DNA

**What survives when code is copied, translated and rebuilt**

*How many ways can you build DOOM? People have rebuilt it in C, Go, Java, Kotlin, Crystal, Fortran, SQL, COBOL and more. We measured 53 of those programs against the 1997 original to see what of the original is still inside each one.*

*By Joe Esquibel · November 2026 · made with the [GitGalaxy](https://github.com/squid-protocol/gitgalaxy) code-scanning engine · full study: [doom-dna](https://github.com/squid-protocol/doom-dna)*

In 1997 id Software released DOOM's source code: about 780 functions of C. The programs measured here fall into five groups:
* **29** ports and forks that kept the C;
* **9** translations into another language;
* **9** engines rebuilt from scratch;
* **3** DOOM-like games written by people;
* **2** DOOM-like games written by AI coding agents.

Twelve unrelated programs (Quake, Lua, nginx, curl and others) serve as controls. Many of these programs play the same game from the same files, and several claim to replay the original's recorded demos exactly. So the question is not *whether* they do the same thing. It is **what of the original's code they still carry**.

![The family tree the programs claim](doom-dna/family_tree.png)
*The family tree the programs claim, from what each one's README says about its parent. The measurements below test it.*

## 1. A function comes in layers, and they come off in stages

A function is more than its code. It has a **name**, its **code text**, a **shape** (size, branches, loops), **comments**, the **names of the functions it calls**, and the **data fields it reads and writes** (a monster's `momx`, a floor's `floorheight`). We measured each of these separately, with a cutoff set by shuffled decoys rather than by hand.

![Average share of the original's functions whose layer was kept, by kind of descendant](doom-dna/layer_stages.png)

As a descendant drifts further from the original, the layers come off in stages:
* **Close forks** keep nearly everything.
* **Translations** lose the code text and shape: there is no C left to compare. They keep the names, and about half of the comments, calls and fields.
* **Re-architected engines** keep names and little else.
* **Engines rebuilt from scratch** keep little beyond reused names, and the AI-written games keep nothing at all, even when they play the same game.

Comments travel surprisingly far. The Java port still carries 81% of the original's comment paragraphs, its Kotlin offspring 78%, the Crystal port 73%. Rewrites sit near zero. room4doom, built from the 3DO source, keeps 14%. Unrelated programs sit at 0 to 2%.

> Code you can see working the same can carry none of the original's code. Inheritance is about copying, not behaviour.

**One honest caveat:** the stages describe kinds of descendants, not a fixed order inside every function. When we tested whether each function loses its code text, then its comments, then its fields, in that order, the pattern held on the programs we built the method on. It did **not** hold on 30 programs we had never measured. Layers mostly go together; when they come apart, it can be in either direction.

## 2. Borrowed code shows up between cousins

Family trees assume code passes from parent to child. Ports also copy *sideways*, from cousins, and the layers catch it:
* **Chocolate Doom's text-mode menu library** turns up inside Eternity (210 of 276 functions matched) and Odamex (178 of 212). Neither is a Chocolate Doom descendant, and the match was found without reading any names.
* **id's own iPhone port (doom-ios)** carries hundreds of functions from PrBoom+, a community port it never mentions.
* **Quake's code sits inside two DOOM ports** (doom-ios and Odamex). It was found by its comments and call names, across files no name search would flag.

Against unrelated programs, the comment, call-name and field layers find **zero** matches. Shape alone is looser: it is more precise than names at spotting sideways copies (0.39 against 0.19), but it also flags some unrelated functions. That is why every shape match must beat shuffled decoys before it counts. Shape still finds a copy after it has been renamed (0.95, against 0.00 for names).

## 3. Each port's real parents, part by part

The original's call graph (which function calls which) splits by itself into **16 parts**: monsters, the 3D renderer, doors and lifts, the automap, the sound daemon and so on. The parts are stable: 100 reruns give the same groups. Close copies keep them almost intact. Sort a port's functions into those 16 parts and colour each by **where it was copied from**, and the real family shows:

![Each port's functions by subsystem, coloured by the progenitor they trace to](doom-dna/progenitors.png)

* **Crispy Doom** traces 1,203 functions to Chocolate Doom, its parent, against 516 straight from the original.
* **Nugget Doom** is mostly Woof, its parent (1,556 functions).
* **doom-ios** carries nearly as much PrBoom+ (318 functions) as original code (398), across nearly every part of the game.
* **gore**, the Go translation, comes straight from the original in every part.
* **The controls:** Quake traces 37 of its 5,351 functions to DOOM, and Lua none.

**[Explore every port, part by part →](doom-dna/subsystem-map.html)**

## What it can't tell you
* **Where the code came from, not whether it works.** Behaviour is a separate test: swapping a port's function into Chocolate Doom and replaying demos works only between near-copies.
* **The family tree is declared, not discovered.** The links come from each project's README; the measurements test them.
* **One family of programs.** Whether the same holds outside DOOM is the next test.

## How we know it's not luck
* **Against unrelated programs:** controls give zero matches on the calibrated layers.
* **Against chance:** every cutoff is set by shuffled decoys.
* **Against people:** blind readers judged sampled matches; the comment layer was 96–100% correct.
* **Against ourselves:** every test was registered before it ran and reviewed twice. The failures are published.

**Check my work.** The [full study and every experiment](https://github.com/squid-protocol/doom-dna/blob/main/docs/EXPERIMENTS.md); the [pinned list of programs](https://github.com/squid-protocol/doom-dna/tree/main/manifest); the figures are drawn by [`measure/readme_figures.py`](https://github.com/squid-protocol/doom-dna/blob/main/measure/readme_figures.py). The earlier long-form interactive edition: [DOOM's DNA (interactive)](doom-dna/index.html).
