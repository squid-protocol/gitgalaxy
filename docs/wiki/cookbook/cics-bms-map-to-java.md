---
title: "CICS BMS Map to Java: Screen View Models"
description: "Generate Java view models, a Thymeleaf page or REST endpoints from CICS BMS maps, with every field's position, length and attributes kept from the map."
---
# CICS BMS Map to Java: Screen View Models

## The problem

A CICS program talks to its user through 3270 screens defined in BMS maps. Each `DFHMDF` macro places one field: its position (`POS`), `LENGTH`, attributes (`ATTRB`: protected or input, numeric, bright, dark, cursor), `INITIAL` text and `COLOR`. The program sends a map from its symbolic map and receives the user's input back into it, along with the key the user pressed (`EIBAID`).

Moving those screens to Java usually means retyping them as web forms. That loses detail that the program logic depends on: which fields accept input, field lengths that the COBOL validation assumes, the field that holds the cursor, the password field that is not shown. And labels written as `INITIAL` literals are easy to drop.

## A CardDemo example

CardDemo is a sample credit card application published by AWS. Its sign-on screen, map `COSGN0A` in mapset [`app/bms/COSGN00.bms`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2/app/bms/COSGN00.bms) (commit 59cc6c2, lines 156 and 175), defines the user ID and password inputs:

```text
USERID  DFHMDF ATTRB=(FSET,IC,NORM,UNPROT),
               COLOR=GREEN,
               HILIGHT=OFF,
               LENGTH=8,
               POS=(19,43)
...
PASSWD  DFHMDF ATTRB=(DRK,FSET,UNPROT),
               COLOR=GREEN,
               HILIGHT=OFF,
               LENGTH=8,
               POS=(20,43),
               INITIAL='________'
```

The program [`app/cbl/COSGN00C.cbl`](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2/app/cbl/COSGN00C.cbl) receives the map at line 110 and sends it at line 151.

## The commands

```bash
# 1. Scan: joins each SEND MAP / RECEIVE MAP to the map's fields
gitgalaxy cobol refractor /path/to/carddemo --scan

# 2. Pick a UI flavour in the config: none | thymeleaf | openapi-only
gitgalaxy cobol to-java --init-config modernize.yaml
#    ui:
#      flavour: thymeleaf

# 3. Generate the Spring Boot project
gitgalaxy cobol to-java carddemo_gitgalaxy_clean_<TIMESTAMP> --config modernize.yaml
```

The flavors:

- `none` (the default): view models only.
- `thymeleaf`: a web controller per program and one generic page in the generated project (screen.html, under its Thymeleaf templates) that draws any screen on its 24x80 grid, with ENTER, PF3 and CLEAR.
- `openapi-only`: a REST controller per program (GET renders a map, POST submits it, with `@Valid` checks) and springdoc's OpenAPI UI.

## What the output looks like

**One view model per map.** Step 3 writes `dto/screen/Cosgn0aScreen.java`. `LAYOUT` holds every field in screen order, labels included, and each named field becomes a property that cites its BMS line:

```java
/**
 * BMS map COSGN0A of mapset COSGN00 (app/bms/COSGN00.bms): the screen as a view model (#3619).
 * SEND at app/cbl/COSGN00C.cbl:151; RECEIVE at app/cbl/COSGN00C.cbl:110.
 ...
 */
public class Cosgn0aScreen implements ScreenModel {

    public static final String MAPSET = "COSGN00";
    public static final String MAP = "COSGN0A";
    public static final List<ScreenField> LAYOUT = List.of(
            ...
            new ScreenField(null, 19, 29, 13, false, false, false, false, false, "User ID     :", "TURQUOISE", 1, null),
            new ScreenField("USERID", 19, 43, 8, true, false, false, false, true, null, "GREEN", 1, null),
            ...
            new ScreenField("PASSWD", 20, 43, 8, true, false, false, true, false, "________", "GREEN", 1, null),
            ...

    /** USERID: (19,43), 8 bytes, ATTRB=FSET,IC,NORM,UNPROT -- app/bms/COSGN00.bms:156. Symbolic map USERIDI, USERIDO. */
    private String userid;
```

`ScreenField` is `(name, line, column, length, input, numeric, bright, dark, cursor, initial, color, occurs, justify)`. So `USERID` is an 8-byte input field holding the cursor, and `PASSWD` is an 8-byte input field marked dark. A label has a null name and its text in `initial`. The generator is [`cobol_to_java_screen_forge.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/cobol_to_java_screen_forge.py). It infers nothing from names: a map that no single BMS source defines gets no view model, only a TODO naming the candidates.

**Service methods per SEND and RECEIVE.** The skeleton service gets `renderCosgn0a(Cosgn0aScreen screen)` for the SEND and `submitCosgn0a(Cosgn0aScreen input, String aid)` for the RECEIVE, where `aid` is ENTER, PF1-PF24, CLEAR or PA1-PA3. With `thymeleaf`, `Cosgn00cScreenController` maps `GET` and `POST /screens/cosgn00c/cosgn0a` to them. In the skeleton these two methods are stubs with a TODO: they show the screen but do not run the program's logic.

**The logic comes from the translated program.** Port the program with the rule-based translator (`port_runner run ... --ticket COSGN00C --backend det`, as in [CICS COMMAREA to Java](cics-commarea-to-java.md)). Each `SEND MAP` becomes a call on the task with the screen built from the symbolic map:

```java
// EXEC CICS SEND MAP('COSGN0A') MAPSET('COSGN00') FROM(COSGN0AO) ERASE CURSOR END-EXEC
...
task.sendMap("COSGN0A", "COSGN00", screen7, sub6, "ERASE", "CURSOR");
```

## Evidence level

There are two layers here, and they carry different evidence.

- **The view models and controllers** are generated skeleton code. They are checked by unit tests (`tests/cobol_mainframe/test_bms_screens.py`), and the BMS field extraction is marked field-tested on 5 public estates. They are not run against the COBOL, and they are not on the evidence ladder.
- **The translated program's screens are.** For a CICS case, the equivalence harness compares every `SEND MAP` in order: the text, attribute bytes, extended color, highlighting, cursor position and options. COSGN00C is at **L4** in the generated [CardDemo evidence report](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/aws-mainframe-modernization-carddemo/report.md) (main at `0cd2d311e`, 2026-12-16): 22 of 22 scenarios equal to the COBOL, 5 of them with injected faults, 6 of 6 paragraphs and 17 of 17 branches. Mutation testing caught 395 of 1,048 mutants and 538 survivors are not yet accounted for, so it is not L5.

The reference we compare with (the oracle) is GnuCOBOL plus GitGalaxy's CICS model and IBM's documentation, not a real CICS region or a real 3270. Known differences are in the [oracle-assumptions register](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md).

## Related

- [CICS COMMAREA to Java](cics-commarea-to-java.md)
- [COBOL to Java REST API](cobol-to-java-REST-API-generation.md)
- [Spring Boot scaffolding](../05-02-spring-boot-scaffolding.md)
- [Ported COBOL-to-Java programs and their evidence](../05-19-proven-cobol-to-java-ports.md)
- [The equivalence harness](../05-20-equivalence-harness.md)
- See a scanned estate in 3D at [gitgalaxy.io](https://gitgalaxy.io/)
