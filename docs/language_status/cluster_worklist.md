# Survivor cell worklist

Dry run of 2026-12-27 at commit 15e0acf048. No verdict was stated. This is a snapshot: regenerate it with `tests/tools/cluster_worklist.py` (see its header).

- 10081 open survivors: 72 the facts pass would settle with no new code, 8212 need a fix or an attack, 1797 not measured.
- Not measured: the port's line moved since the mutation run (or the case did not translate), so no fact is read there. A fresh run re-measures them.
- 1426 cells have open survivors; 17 of them need only the facts pass.
- 17 survivors stated as gaps are now settled by a fact: re-triage them (`auto-state` skips them).
- 2933 of the open ones are in 7096 shapes too small to catalog; they are in the totals and not in the tables.
- This measures survivor accounting (L5), not the mutation kill rate. Counts are re-measured and can grow.
- Effort is a guess: `likely 1 PR` is one shape in several cases; `mixed` is a known mixed family or a shape the facts only partly settle; `one case` has its fix survivors in a single case.

## Attack order (top 100 by `fix`)

| cell | fix | auto | unmeasured | cases | estates | effort | issue | op | before | after |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| [c:fc47defa] | 1075 | 0 | 0 | 12 | 3 | likely 1 PR |  | LIT | `"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA` | `"XAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA` |
| [c:309c1c2a] | 652 | 0 | 1 | 8 | 3 | likely 1 PR |  | LIT | `"ICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICA` | `"XCAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICA` |
| [c:0012d21f] | 78 | 0 | 0 | 63 | 3 | likely 1 PR |  | LIT | `"AAA="));` | `"XAA="));` |
| [c:736a67b4] | 54 | 0 | 7 | 43 | 4 | likely 1 PR |  | NEG | `if (true) throw new Goback();` | `if (!(true)) throw new Goback();` |
| [c:19ad5daa] | 52 | 0 | 0 | 51 | 3 | likely 1 PR |  | ROR | `switch (task.aid() == null ? "" : task.aid()) {` | `switch (task.aid() != null ? "" : task.aid()) {` |
| [c:f11231fa] | 38 | 0 | 9 | 33 | 4 | likely 1 PR |  | COR | `lastLinkBytes = task.linkAreaTaken() && left != null ? java.` | `lastLinkBytes = task.linkAreaTaken() \|\| left != null ? java.` |
| [c:fa2e17f2] | 36 | 0 | 1 | 37 | 4 | likely 1 PR |  | LIT | `default: throw new IllegalStateException("paragraph " + i);` | `default: throw new IllegalStateException("Xaragraph " + i);` |
| [c:2f3cfaf8] | 34 | 0 | 2 | 3 | 1 | likely 1 PR |  | CON | `...esp(contN.resp())), 8, true, false, CS);` | `...esp(contN.resp())), 9, true, false, CS);` |
| [c:7897414f] | 34 | 0 | 2 | 3 | 1 | likely 1 PR |  | CON | `...eOf(contN.resp2()), 8, true, false, CS);` | `...eOf(contN.resp2()), 9, true, false, CS);` |
| [c:8f9b1bb5] | 34 | 0 | 2 | 3 | 1 | likely 1 PR |  | DEL | `fN_COMMAND_RESP2 = Cobol.binary(BigDecimal.valueOf(contN.res` | `/* fN_COMMAND_RESP2 = Cobol.binary(BigDecimal.valueOf(contN.` |
| [c:f73390a7] | 34 | 0 | 2 | 3 | 1 | likely 1 PR |  | DEL | `fN_COMMAND_RESP = Cobol.binary(BigDecimal.valueOf(DetCics.re` | `/* fN_COMMAND_RESP = Cobol.binary(BigDecimal.valueOf(DetCics` |
| [c:587c77d0] | 33 | 0 | 0 | 24 | 2 | likely 1 PR |  | CON | `if (plannedN[0] != 0) {` | `if (plannedN[1] != 0) {` |
| [c:2ffa9171] | 32 | 0 | 0 | 24 | 2 | likely 1 PR |  | CON | `int to = condition(DetCics.condition(plannedN[0]));` | `int to = condition(DetCics.condition(plannedN[1]));` |
| [c:86705e83] | 32 | 0 | 0 | 32 | 2 | likely 1 PR |  | DEL | `lastAnswerBytes = task.returnedBytes();` | `/* lastAnswerBytes = task.returnedBytes(); */` |
| [c:8da4325d] | 32 | 0 | 0 | 28 | 2 | likely 1 PR |  | DEL | `handlers.clear();` | `/* handlers.clear(); */` |
| [c:7eeb87d9] | 31 | 0 | 1 | 27 | 2 | likely 1 PR |  | LIT | `int[] plannedN = task.planned("SEND-TEXT", "-");` | `int[] plannedN = task.planned("XEND-TEXT", "-");` |
| [c:273965df] | 30 | 5 | 12 | 25 | 2 | mixed: attacks per site | #11612 | ROR | `if (to >= 0) return GOTO \| to;` | `if (to < 0) return GOTO \| to;` |
| [c:4e7221e1] | 29 | 0 | 0 | 24 | 2 | likely 1 PR |  | LIT | `"ICAgICAgICA="));` | `"XCAgICAgICA="));` |
| [c:bb062d9d] | 28 | 5 | 9 | 26 | 2 | mixed: attacks per site | #11612 | NEG | `if (to >= 0) return GOTO \| to;` | `if (!(to >= 0)) return GOTO \| to;` |
| [c:2200651e] | 28 | 0 | 4 | 21 | 3 | likely 1 PR |  | DEL | `return;` | `/* return; */` |
| [c:cdb8225f] | 28 | 0 | 1 | 24 | 2 | likely 1 PR |  | LIT | `int[] plannedN = task.planned("SEND-TEXT", "-");` | `int[] plannedN = task.planned("SEND-TEXT", "X");` |
| [c:a3858385] | 26 | 0 | 0 | 21 | 2 | likely 1 PR |  | DEL | `System.arraycopy(IMAGE_s_DFHEIBLK, 0, s_DFHEIBLK.bytes, 0, I` | `/* System.arraycopy(IMAGE_s_DFHEIBLK, 0, s_DFHEIBLK.bytes, 0` |
| [c:e04d6673] | 25 | 0 | 7 | 20 | 3 | likely 1 PR |  | ROR | `if (d == null) {` | `if (d != null) {` |
| [c:ca214303] | 24 | 0 | 5 | 17 | 3 | likely 1 PR |  | NEG | `if (d == null) {` | `if (!(d == null)) {` |
| [c:46fe8e1b] | 22 | 0 | 0 | 18 | 1 | likely 1 PR |  | LIT | `"ICAgICAgICAgICAgICAgICAgICA="));` | `"XCAgICAgICAgICAgICAgICAgICA="));` |
| [c:78c181b7] | 22 | 0 | 0 | 17 | 2 | likely 1 PR |  | CON | `...ary(s_DFHEIBLK, 24, 4, 0, true, false);` | `...ary(s_DFHEIBLK, 24, 5, 0, true, false);` |
| [c:c7b74b7c] | 22 | 0 | 0 | 17 | 3 | likely 1 PR |  | DEL | `caBack = () -> { };` | `/* caBack = () -> { }; */` |
| [c:8bb4d0a5] | 21 | 0 | 0 | 16 | 2 | likely 1 PR |  | DEL | `System.arraycopy(IMAGE_s_DFHCOMMAREA, 0, s_DFHCOMMAREA.bytes` | `/* System.arraycopy(IMAGE_s_DFHCOMMAREA, 0, s_DFHCOMMAREA.by` |
| [c:fcd70d40] | 21 | 0 | 0 | 15 | 2 | likely 1 PR |  | LIT | `"ICAgIA=="));` | `"XCAgIA=="));` |
| [c:bf9a596c] | 20 | 0 | 0 | 15 | 2 | likely 1 PR |  | CON | `...binary(s_DFHEIBLK, 24, 4, 0, true, false);` | `...binary(s_DFHEIBLK, 25, 4, 0, true, false);` |
| [c:e0d91160] | 20 | 0 | 0 | 15 | 2 | likely 1 PR |  | CON | `...(s_DFHEIBLK, 24, 4, 0, true, false);` | `...(s_DFHEIBLK, 24, 4, 1, true, false);` |
| [c:209be620] | 19 | 0 | 0 | 9 | 2 | likely 1 PR |  | CON | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(0), 8, true, fa` | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(0), 9, true, fa` |
| [c:8d5859b6] | 19 | 0 | 0 | 4 | 1 | likely 1 PR | #11612 | DEL | `calen = DetCics.eibCalen(task, 8);` | `/* calen = DetCics.eibCalen(task, 8); */` |
| [c:b1f09447] | 19 | 0 | 0 | 19 | 1 | likely 1 PR |  | CON | `perform(0, 0);` | `perform(0, 1);` |
| [c:4085e4a1] | 18 | 0 | 2 | 17 | 3 | likely 1 PR |  | COR | `if (CicsTask.undefinableFile(name) \|\| task.undefinedInRegion` | `if (CicsTask.undefinableFile(name) && task.undefinedInRegion` |
| [c:1ab04324] | 18 | 0 | 0 | 8 | 1 | likely 1 PR |  | DEL | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(0), 8, true, fa` | `/* fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(0), 8, true,` |
| [c:659372d4] | 18 | 0 | 0 | 8 | 1 | likely 1 PR |  | CON | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(0), 8, true, fa` | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(1), 8, true, fa` |
| [c:7076d248] | 17 | 0 | 8 | 12 | 2 | likely 1 PR |  | CON | `....resp(tsN.resp())), 8, true, false, CS);` | `....resp(tsN.resp())), 9, true, false, CS);` |
| [c:d6e28338] | 17 | 0 | 3 | 19 | 4 | likely 1 PR |  | CON | `return 2;` | `return 3;` |
| [c:4217a3e8] | 16 | 0 | 0 | 16 | 2 | likely 1 PR |  | DEL | `fN_WS_RESP = 0L;` | `/* fN_WS_RESP = 0L; */` |
| [c:91b9ad41] | 16 | 0 | 0 | 11 | 3 | likely 1 PR |  | ROR | `lastLinkBytes = task.linkAreaTaken() && left != null ? java.` | `lastLinkBytes = task.linkAreaTaken() && left == null ? java.` |
| [c:d7cadd5b] | 16 | 0 | 0 | 16 | 2 | likely 1 PR |  | CON | `perform(0, 1);` | `perform(0, 2);` |
| [c:24092bb3] | 15 | 0 | 1 | 9 | 2 | likely 1 PR | #11612 | DEL | `caBack.run();` | `/* caBack.run(); */` |
| [c:26d28747] | 14 | 0 | 0 | 13 | 1 | likely 1 PR |  | LIT | `java.util.Map.entry("MAIN-PARA", 0)` | `java.util.Map.entry("XAIN-PARA", 0)` |
| [c:3642e9a8] | 14 | 0 | 0 | 4 | 1 | likely 1 PR | #11612 | CON | `calen = DetCics.eibCalen(task, 8);` | `calen = DetCics.eibCalen(task, 9);` |
| [c:51142914] | 14 | 0 | 0 | 9 | 3 | likely 1 PR |  | DEL | `lastLinkBytes = task.linkAreaTaken() && left != null ? java.` | `/* lastLinkBytes = task.linkAreaTaken() && left != null ? ja` |
| [c:5980af41] | 12 | 0 | 7 | 10 | 1 | likely 1 PR |  | DEL | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(DetCics.resp(ts` | `/* fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(DetCics.resp` |
| [c:2245b2ef] | 12 | 0 | 0 | 12 | 1 | likely 1 PR |  | CON | `...eceived1.length()), 4, true, false, CS);` | `...eceived1.length()), 5, true, false, CS);` |
| [c:4b174e3d] | 12 | 0 | 0 | 12 | 1 | likely 1 PR |  | LIT | `fN_WS_INPUT = " ";` | `fN_WS_INPUT = "X ";` |
| [c:bb512e40] | 11 | 0 | 1 | 7 | 1 | likely 1 PR |  | CON | `...N_WS_LOG.offset() + 0, 4, false), CS);` | `...N_WS_LOG.offset() + 1, 4, false), CS);` |
| [c:280d1c59] | 11 | 0 | 0 | 10 | 1 | likely 1 PR | #11612 | NEG | `} else if (ca instanceof CachxbWsOwn) {` | `} else if (!(ca instanceof CachxbWsOwn)) {` |
| [c:7fd5f63f] | 11 | 0 | 0 | 6 | 1 | likely 1 PR |  | ROR | `Cobol.move(d.getCommaData() == null ? "" : d.getCommaData(),` | `Cobol.move(d.getCommaData() != null ? "" : d.getCommaData(),` |
| [c:91bb19d4] | 11 | 0 | 0 | 11 | 1 | likely 1 PR |  | DEL | `System.arraycopy(IMAGE_s_WS_INPUT, 0, s_WS_INPUT.bytes, 0, I` | `/* System.arraycopy(IMAGE_s_WS_INPUT, 0, s_WS_INPUT.bytes, 0` |
| [c:97b7e7c1] | 11 | 0 | 0 | 6 | 1 | likely 1 PR |  | DEL | `d.setCommaData(Cobol.text(Field.alphanumeric(s, base + 0, 90` | `/* d.setCommaData(Cobol.text(Field.alphanumeric(s, base + 0,` |
| [c:9a84e3df] | 11 | 0 | 0 | 4 | 1 | likely 1 PR | #11612 | DEL | `calen = DetCics.eibCalen(task, 10);` | `/* calen = DetCics.eibCalen(task, 10); */` |
| [c:a392a949] | 11 | 0 | 0 | 6 | 1 | likely 1 PR |  | CON | `...meric(s, base + 0, 90, false), CS);` | `...meric(s, base + 0, 91, false), CS);` |
| [c:a75ccfa1] | 11 | 0 | 0 | 6 | 1 | likely 1 PR |  | AOR | `...lphanumeric(s, base + 0, 90, false), CS);` | `...lphanumeric(s, base - 0, 90, false), CS);` |
| [c:bf5ea841] | 11 | 0 | 0 | 4 | 1 | likely 1 PR |  | DEL | `unpack_f2_WS_PTR();` | `/* unpack_f2_WS_PTR(); */` |
| [c:c088591e] | 11 | 0 | 0 | 6 | 1 | likely 1 PR |  | CON | `...hanumeric(s, base + 0, 90, false), CS);` | `...hanumeric(s, base + 1, 90, false), CS);` |
| [c:ca253078] | 11 | 0 | 0 | 6 | 1 | likely 1 PR |  | LIT | `region.run(task, "LGSTSQ", this::runTask);` | `region.run(task, "XGSTSQ", this::runTask);` |
| [c:dd393b44] | 11 | 0 | 0 | 6 | 1 | likely 1 PR |  | AOR | `d.setCommaData(Cobol.text(Field.alphanumeric(s, base + 0, 90` | `d.setCommaData(Cobol.text(Field.alphanumeric(s, base - 0, 90` |
| [c:fb2943c2] | 11 | 0 | 0 | 11 | 1 | likely 1 PR |  | DEL | `pack_f1_WS_INPUT();` | `/* pack_f1_WS_INPUT(); */` |
| [c:f2879e6b] | 10 | 0 | 2 | 6 | 1 | likely 1 PR |  | CON | `...S_LOG.offset() + 0, 4, false), CS);` | `...S_LOG.offset() + 0, 5, false), CS);` |
| [c:1c2a4d28] | 10 | 0 | 1 | 6 | 1 | likely 1 PR |  | CON | `...G.offset() + 10, 5, 0, false, false, false), CS);` | `...G.offset() + 10, 5, 1, false, false, false), CS);` |
| [c:032c079e] | 10 | 0 | 0 | 10 | 2 | likely 1 PR |  | DEL | `fN_WS_RESP2 = 0L;` | `/* fN_WS_RESP2 = 0L; */` |
| [c:1e6a5205] | 10 | 0 | 0 | 10 | 1 | likely 1 PR |  | DEL | `fN_WS_INLEN = Cobol.binary(BigDecimal.valueOf(received1.leng` | `/* fN_WS_INLEN = Cobol.binary(BigDecimal.valueOf(received1.l` |
| [c:892348a8] | 10 | 0 | 0 | 10 | 2 | likely 1 PR |  | LIT | `"ICAgICAgICAgICAgICAgIA=="));` | `"XCAgICAgICAgICAgICAgIA=="));` |
| [c:89dadf9a] | 10 | 0 | 0 | 9 | 1 | likely 1 PR | #11612 | NEG | `if (ca instanceof CaaddrWsArea) {` | `if (!(ca instanceof CaaddrWsArea)) {` |
| [c:95026157] | 10 | 0 | 0 | 8 | 2 | likely 1 PR | #11612 | DEL | `task.returnTransid(null, null);` | `/* task.returnTransid(null, null); */` |
| [c:a876c964] | 10 | 0 | 0 | 6 | 1 | likely 1 PR |  | DEL | `Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(fN_WS_LOG` | `/* Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(fN_WS_` |
| [c:a89c025b] | 10 | 0 | 0 | 10 | 1 | likely 1 PR |  | CON | `case 1: return p1();` | `case 2: return p1();` |
| [c:afd16229] | 10 | 0 | 0 | 10 | 1 | likely 1 PR |  | LIT | `"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA` | `"XAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA` |
| [c:f2e2bc0d] | 10 | 0 | 0 | 10 | 1 | likely 1 PR | #11612 | NEG | `} else if (ca instanceof CabrerrWsData) {` | `} else if (!(ca instanceof CabrerrWsData)) {` |
| [c:7aba5047] | 9 | 0 | 2 | 6 | 1 | likely 1 PR |  | DEL | `Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(fN_WS_LOG` | `/* Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(fN_WS_` |
| [c:bdd19026] | 9 | 0 | 2 | 6 | 1 | likely 1 PR |  | CON | `...N_WS_LOG.offset() + 7, 3, 0, false, false, false), CS);` | `...N_WS_LOG.offset() + 8, 3, 0, false, false, false), CS);` |
| [c:0b58d959] | 9 | 0 | 1 | 5 | 1 | likely 1 PR |  | CON | `...S_LOG.offset() + 7, 3, 0, false, false, false), CS);` | `...S_LOG.offset() + 7, 4, 0, false, false, false), CS);` |
| [c:367d13c5] | 9 | 0 | 1 | 10 | 2 | likely 1 PR |  | CON | `return 5;` | `return 6;` |
| [c:493ddb01] | 9 | 0 | 1 | 4 | 2 | likely 1 PR |  | CON | `perform(3, 3);` | `perform(3, 4);` |
| [c:bbfa12c8] | 9 | 0 | 1 | 5 | 1 | likely 1 PR |  | DEL | `Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(fN_WS_LOG` | `/* Cobol.moveFigurative(Figurative.ZEROS, Field.zoned(fN_WS_` |
| [c:dd266dfa] | 9 | 0 | 1 | 7 | 3 | likely 1 PR |  | CON | `perform(2, 2);` | `perform(2, 3);` |
| [c:112add3b] | 9 | 0 | 0 | 9 | 1 | likely 1 PR |  | LIT | `"ICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICA` | `"XCAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICA` |
| [c:1eb96186] | 9 | 0 | 0 | 9 | 2 | likely 1 PR |  | CON | `...received1.resp())), 8, true, false, CS);` | `...received1.resp())), 9, true, false, CS);` |
| [c:3940f7cf] | 9 | 0 | 0 | 9 | 1 | likely 1 PR |  | CON | `fN_WS_MODE = Cobol.fit(fN_WS_INPUT.substring(5, 6), 1);` | `fN_WS_MODE = Cobol.fit(fN_WS_INPUT.substring(5, 7), 1);` |
| [c:5774dc54] | 9 | 0 | 0 | 6 | 1 | likely 1 PR |  | CON | `d.setCommaData(Cobol.text(Field.alphanumeric(s, base + 0, 90` | `d.setCommaData(Cobol.text(Field.alphanumeric(s, base + 0, 91` |
| [c:634c5ba0] | 9 | 0 | 0 | 9 | 1 | likely 1 PR |  | DEL | `System.arraycopy(IMAGE_s_WS_RECV, 0, s_WS_RECV.bytes, 0, IMA` | `/* System.arraycopy(IMAGE_s_WS_RECV, 0, s_WS_RECV.bytes, 0, ` |
| [c:75720105] | 9 | 0 | 0 | 5 | 1 | likely 1 PR |  | DEL | `Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f` | `/* Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeri` |
| [c:8d9279ea] | 9 | 0 | 0 | 7 | 1 | likely 1 PR |  | LIT | `"AAAAAAAAAAA="));` | `"XAAAAAAAAAA="));` |
| [c:9816c6d9] | 9 | 0 | 0 | 6 | 1 | likely 1 PR |  | CON | `d.setCommaData(Cobol.text(Field.alphanumeric(s, base + 0, 90` | `d.setCommaData(Cobol.text(Field.alphanumeric(s, base + 1, 90` |
| [c:a9b8aea9] | 9 | 0 | 0 | 9 | 1 | likely 1 PR | #11612 | NEG | `} else if (ca instanceof CaboffWsPre) {` | `} else if (!(ca instanceof CaboffWsPre)) {` |
| [c:aa22868f] | 9 | 0 | 0 | 9 | 1 | likely 1 PR |  | LIT | `fN_WS_FLAG = " ";` | `fN_WS_FLAG = "X";` |
| [c:b0d2a433] | 9 | 0 | 0 | 8 | 1 | likely 1 PR |  | CON | `java.util.Map.entry("MAIN-PARA", 0)` | `java.util.Map.entry("MAIN-PARA", 1)` |
| [c:bd99c311] | 9 | 0 | 0 | 9 | 1 | likely 1 PR | #11612 | NEG | `} else if (ca instanceof PcrcaWsModify) {` | `} else if (!(ca instanceof PcrcaWsModify)) {` |
| [c:c7932c98] | 9 | 0 | 0 | 9 | 3 | likely 1 PR |  | LIT | `default -> throw new Hole("CICS file " + n + ": no store in ` | `default -> throw new Hole("CICS file " + n + "X no store in ` |
| [c:bedad5d8] | 8 | 0 | 9 | 9 | 2 | likely 1 PR |  | DEL | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(DetCics.resp(co` | `/* fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(DetCics.resp` |
| [c:20da93e2] | 8 | 0 | 2 | 9 | 2 | likely 1 PR |  | CON | `perform(1, 1);` | `perform(1, 2);` |
| [c:5f284588] | 8 | 0 | 1 | 4 | 1 | likely 1 PR |  | CON | `..._WS_LOG.offset() + 10, 5, 0, false, false, false), CS);` | `..._WS_LOG.offset() + 11, 5, 0, false, false, false), CS);` |
| [c:d546b517] | 8 | 0 | 1 | 4 | 1 | likely 1 PR |  | CON | `...OG.offset() + 4, 3, 0, false, false, false), CS);` | `...OG.offset() + 4, 3, 1, false, false, false), CS);` |
| [c:0c0a67e5] | 8 | 0 | 0 | 8 | 1 | likely 1 PR |  | DEL | `fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(DetCics.resp(re` | `/* fN_WS_RESP = Cobol.binary(BigDecimal.valueOf(DetCics.resp` |
| [c:0ca870d6] | 8 | 0 | 0 | 8 | 2 | likely 1 PR |  | LIT | `default -> throw new Hole("CICS file " + n + ": no store in ` | `default -> throw new Hole("XICS file " + n + ": no store in ` |
| [c:1592eb2c] | 8 | 0 | 0 | 4 | 1 | likely 1 PR | #11612 | CON | `calen = DetCics.eibCalen(task, 10);` | `calen = DetCics.eibCalen(task, 11);` |

## Bookkeeping (top 20 by `auto`)

| cell | fix | auto | unmeasured | cases | estates | effort | issue | op | before | after |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| [c:6fccef0b] | 0 | 10 | 0 | 1 | 1 | facts pass only | #11612 | CON | `if (to >= 0) return GOTO \| to;` | `if (to >= 1) return GOTO \| to;` |
| [c:ba71e3fc] | 0 | 10 | 0 | 1 | 1 | facts pass only | #11612 | ROR | `if (to >= 0) return GOTO \| to;` | `if (to > 0) return GOTO \| to;` |
| [c:273965df] | 30 | 5 | 12 | 25 | 2 | mixed: attacks per site | #11612 | ROR | `if (to >= 0) return GOTO \| to;` | `if (to < 0) return GOTO \| to;` |
| [c:bb062d9d] | 28 | 5 | 9 | 26 | 2 | mixed: attacks per site | #11612 | NEG | `if (to >= 0) return GOTO \| to;` | `if (!(to >= 0)) return GOTO \| to;` |
| [c:5a9732e1] | 0 | 4 | 0 | 4 | 1 | facts pass only |  | DEL | `fN_WS_SEED = 0L;` | `/* fN_WS_SEED = 0L; */` |
| [c:6023e91d] | 0 | 4 | 0 | 4 | 1 | facts pass only |  | DEL | `fN_WS_COMMAREA_LEN = 0L;` | `/* fN_WS_COMMAREA_LEN = 0L; */` |
| [c:32b3e4b2] | 0 | 2 | 0 | 2 | 1 | facts pass only |  | DEL | `fN_WS_CA = Cobol.text(Field.alphanumeric(s_WS_CA, 0, 1, fals` | `/* fN_WS_CA = Cobol.text(Field.alphanumeric(s_WS_CA, 0, 1, f` |
| [c:3499e1be] | 0 | 2 | 0 | 2 | 1 | facts pass only |  | CON | `fN_WS_CA = Cobol.text(Field.alphanumeric(s_WS_CA, 0, 1, fals` | `fN_WS_CA = Cobol.text(Field.alphanumeric(s_WS_CA, 1, 1, fals` |
| [c:5c8c4297] | 0 | 2 | 0 | 2 | 1 | facts pass only | #11612 | DEL | `Cobol.store(fN_EIBRESP2, BigDecimal.valueOf(webN[1]), false,` | `/* Cobol.store(fN_EIBRESP2, BigDecimal.valueOf(webN[1]), fal` |
| [c:a17691ca] | 0 | 2 | 0 | 2 | 1 | facts pass only |  | CON | `fN_WS_CA = Cobol.text(Field.alphanumeric(s_WS_CA, 0, 1, fals` | `fN_WS_CA = Cobol.text(Field.alphanumeric(s_WS_CA, 0, 2, fals` |
| [c:aaa1fa8f] | 0 | 2 | 0 | 2 | 1 | facts pass only | #11612 | DEL | `Cobol.store(fN_EIBRESP, BigDecimal.valueOf(webN[0]), false, ` | `/* Cobol.store(fN_EIBRESP, BigDecimal.valueOf(webN[0]), fals` |
| [c:d37302b2] | 0 | 2 | 0 | 2 | 1 | facts pass only | #11612 | CON | `Cobol.store(fN_EIBRESP, BigDecimal.valueOf(webN[0]), false, ` | `Cobol.store(fN_EIBRESP, BigDecimal.valueOf(webN[1]), false, ` |
| [c:81f2c265] | 0 | 1 | 0 | 1 | 1 | facts pass only |  | CON | `fN_WS_STAT = Cobol.text(Field.alphanumeric(s_WS_STAT, 0, 2, ` | `fN_WS_STAT = Cobol.text(Field.alphanumeric(s_WS_STAT, 1, 2, ` |
| [c:93575588] | 0 | 1 | 0 | 1 | 1 | facts pass only |  | DEL | `fN_WS_STAT = Cobol.text(Field.alphanumeric(s_WS_STAT, 0, 2, ` | `/* fN_WS_STAT = Cobol.text(Field.alphanumeric(s_WS_STAT, 0, ` |
| [c:9f4bf7f2] | 0 | 1 | 0 | 1 | 1 | facts pass only |  | DEL | `fN_TD_LENGTH = 0L;` | `/* fN_TD_LENGTH = 0L; */` |
| [c:ac381481] | 0 | 1 | 0 | 1 | 1 | facts pass only | #11612 | DEL | `Cobol.store(fN_EIBRESP2, BigDecimal.valueOf(webN.resp2()), f` | `/* Cobol.store(fN_EIBRESP2, BigDecimal.valueOf(webN.resp2())` |
| [c:b0954ff4] | 0 | 1 | 0 | 1 | 1 | facts pass only |  | LIT | `"MDAwMDAwMDAw"));` | `"XDAwMDAwMDAw"));` |
| [c:b4251b17] | 0 | 1 | 0 | 1 | 1 | facts pass only | #11612 | DEL | `Cobol.store(fN_EIBRESP, BigDecimal.valueOf(webN.resp()), fal` | `/* Cobol.store(fN_EIBRESP, BigDecimal.valueOf(webN.resp()), ` |
| [c:dd65a6f6] | 0 | 1 | 0 | 1 | 1 | facts pass only |  | CON | `fN_WS_STAT = Cobol.text(Field.alphanumeric(s_WS_STAT, 0, 2, ` | `fN_WS_STAT = Cobol.text(Field.alphanumeric(s_WS_STAT, 0, 3, ` |
