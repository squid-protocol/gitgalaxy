"""The JCL, REXX, PL/I and HLASM shape extractors (#10722): each documented form gets its key, comments and literals get none."""

# ruff: noqa: S101

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_shape_mainframe as mf
import graph_shape_miner as miner


def _keys(shapes) -> list[str]:
    return [s.key for s in shapes]


JOB = "//RUNJOB   JOB (ACCT),'TEST',CLASS=A\n"


@pytest.mark.parametrize(
    ("jcl", "keys"),
    [
        ("//S1       EXEC PGM=MAINPGM\n", ["call:exec-pgm"]),
        ("//S1       EXEC PGM=MAINPGM,PARM='A,B',\n//             COND=(4,LT)\n", ["call:exec-pgm"]),
        ("//S1       EXEC PGM=&PGM\n", ["call:exec-pgm+symbolic"]),
        ("//S1       EXEC PGM=*.S0.SYSLMOD\n", ["call:exec-pgm+backref"]),
        ("//S1       EXEC MYPROC\n", ["call:exec-proc"]),
        ("//S1       EXEC PROC=MYPROC,P1=A\n", ["call:exec-proc"]),
        (
            "//MYPROC   PROC\n//S1       EXEC PGM=MAINPGM\n//         PEND\n//S2       EXEC PGM=OTHER\n",
            ["call:exec-pgm+in-proc", "call:exec-pgm"],
        ),
        ("//         INCLUDE MEMBER=COMMON\n", ["import:include"]),
        ("//         JCLLIB ORDER=(MY.PROCLIB,YOUR.PROCLIB)\n", ["import:jcllib"]),
        (
            (
                "//S1       EXEC PGM=IKJEFT01\n//SYSTSPRT DD SYSOUT=*\n//SYSTSIN  DD *\n  DSN SYSTEM(DB2P)\n"
                "  RUN PROGRAM(BATCHPGM) PLAN(P1)\n  END\n/*\n"
            ),
            ["call:exec-pgm", "call:tso-run"],
        ),
    ],
)
def test_each_jcl_form_gets_its_key(jcl, keys):
    assert _keys(mf.jcl_shapes((JOB + jcl).encode())) == keys


@pytest.mark.parametrize(
    "jcl",
    [
        "//*        EXEC PGM=MAINPGM\n",  # a comment statement
        "//S1       DD DSN=A.B,DISP=SHR\n",
        "//SYSIN    DD *\n  EXEC PGM=X is in-stream data\n/*\n",
        "//SYSTSIN  DD *\n  RUN PROGRAM(X)\n/*\n",  # RUN PROGRAM in a step that is no TSO batch step
    ],
)
def test_jcl_text_that_is_no_step_gets_no_key(jcl):
    assert _keys(mf.jcl_shapes((JOB + jcl).encode())) == []


def test_a_parm_string_that_spells_a_step_is_one_step():
    assert _keys(mf.jcl_shapes((JOB + "//S1  EXEC PGM=IEFBR14,PARM='EXEC PGM=X'\n").encode())) == ["call:exec-pgm"]


def test_the_miner_registers_jcl_as_grammarless():
    assert {"batch", "bms", "clist", "csd", "db2_sql", "easytrieve", "hlasm", "jcl", "pli", "rexx"} | {
        "postgresql",
        "sqlite",
    } | {"agc_assembly", "assembly", "yacc", "acs", "m4", "zscript", "abap", "livecode"} | {
        "markdown",
        "yaml",
    } | {"hlo", "mlir"} == (miner.GRAMMARLESS)
    suffixes, extract = miner.EXTRACTORS["jcl"]
    assert ".jcl" in suffixes
    assert [s.key for s in extract((JOB + "//S1       EXEC PGM=MAINPGM\n").encode())] == ["call:exec-pgm"]


@pytest.mark.parametrize(
    ("rexx", "keys"),
    [
        ("call helper 1, 2\n", ["call:call"]),
        ("if a = 1 then call helper\nelse call other\n", ["call:call", "call:call"]),
        ("select; when(a) then call helper; otherwise nop; end\n", ["call:call"]),
        ("call 'HELPER'\n", ["call:call+string"]),
        ("call (name) 1\n", ["call:call+dynamic"]),
        ("call time 'R'\n", ["call:call+builtin"]),
        ("x = helper(1)\n", ["call:function"]),
        ("x = outer(inner(1))\n", ["call:function", "call:function"]),
        ("say 'a' ||,\n  helper()\n", ["call:function"]),
        ("x = 'helper'(1)\n", ["call:function+string"]),
        ("x = sysdsn(dsn)\n", ["call:function+builtin"]),
        ("parse value helper() with a b\n", ["call:function"]),
        ("call on error name helper\n", ["call:call-on"]),
        ("signal helper\n", ["call:signal"]),
        ("signal 'HELPER'\n", ["call:signal+string"]),
        ("signal value x\n", ["call:signal+value"]),
        ("signal on syntax name helper\n", ["call:signal-on"]),
        ("\"EXEC 'USER1.EXEC(SUB)'\"\n", ["call:host-exec"]),
        ('address tso "EXEC \'"dsn"\' \'"parm"\'"\n', ["call:host-exec+dynamic"]),
        ('"%SUB" parm\n', ["call:host-exec+percent"]),
        ("\"CALL 'USER1.LOAD(PGM)'\"\n", ["call:host-call"]),
        ('"CALL" dsn\n', ["call:host-call+dynamic"]),
        ('address linkmvs "PGM parm"\n', ["call:host-link"]),
        ('address linkpgm\n"PGM"\n', ["call:host-link"]),
        ('address attchmvs "PGM"\n', ["call:host-link+attach"]),
        ('address ispexec "SELECT PGM(ABC)"\n', ["call:host-select+pgm"]),
        ('"ISPEXEC SELECT CMD(%SUB)"\n', ["call:host-select+cmd"]),
        ("x = .box~new\n", ["call:message"]),
        ("/*%INCLUDE MEMBER */\n", ["import:include"]),
        ("::requires 'util.rex'\n", ["import:requires"]),
    ],
)
def test_each_rexx_form_gets_its_key(rexx, keys):
    assert _keys(mf.rexx_shapes(("/* REXX */\n" + rexx).encode())) == keys


@pytest.mark.parametrize(
    "rexx",
    [
        '/* call helper /* nested: x = f() */ "%SUB" */\n',
        "say 'call helper(1)'\n",
        "say 'it''s f() here'\n",
        "helper: procedure expose a. (list)\n",
        "if (a) then say (b); do while(c); end\n",
        "x = (a + 1) * 2\n",
        "call = 1\naddress = 2\n",
        "parse arg a (b) c\n",
        "drop (list)\n",
        "call off error; signal off syntax\n",
        'address tso\n"EXECIO * DISKR INDD (STEM X. FINIS"\n',
        'address ispexec "DISPLAY PANEL(P1)"\n',
        "x = 'FF'x\n",
        "\"ALLOC DA('A.B') SHR\"\n",
    ],
)
def test_rexx_text_that_calls_nothing_gets_no_key(rexx):
    assert _keys(mf.rexx_shapes(("/* REXX */\n" + rexx).encode())) == []


def test_the_miner_registers_rexx():
    suffixes, extract = miner.EXTRACTORS["rexx"]
    assert ".rexx" in suffixes
    shapes = extract(b"/* REXX\n*/\ncall helper\n")
    assert [(s.key, s.line) for s in shapes] == [("call:call", 3)]


@pytest.mark.parametrize(
    ("pli", "keys"),
    [
        ("%INCLUDE A;", ["import:include"]),
        ("% include sysLib(A);", ["import:include+ddname"]),
        ("%INCLUDE 'a.inc', B;", ["import:include+list+literal", "import:include+list"]),
        ("%XINCLUDE A;", ["import:xinclude"]),
        (" EXEC SQL INCLUDE SQLCA;", ["import:sql-include+system"]),
        ("  ++INCLUDE A", ["import:panvalet"]),
        ("-INC A", ["import:librarian"]),
        ("*PROCESS MACRO;\n CALL A;", ["call:call+undeclared"]),
        ("(NOFOFL): L(1): CALL A.B(X);", ["call:call+undeclared"]),
        ("P: PROC(F); DCL F ENTRY; CALL F;", ["call:call+variable"]),
        ("DCL 1 S, 2 H ENTRY; CALL S.H;", ["call:call+variable"]),
        ("DCL T(3) ENTRY; CALL T(2);", ["call:call+variable"]),
        ("DCL (E, F) ENTRY EXTERNAL; CALL F;", ["call:call+external"]),
        ("DCL G GENERIC (A WHEN(FIXED), B WHEN(FLOAT)) ENTRY; X = G(1);", ["call:function+external"]),
        ("CALL PLITDLI(N, F, P, A);", ["call:call+builtin"]),
        ("IF F(1) > 0 THEN X = 1; ELSE CALL A;", ["call:function+undeclared", "call:call+undeclared"]),
        ("DO WHILE (F(X));", ["call:function+undeclared"]),
        ("PUT EDIT (G(X)) (A(8));", ["call:function+undeclared"]),
        ("X(F(1)) = 2;", ["call:function+undeclared"]),
        ("FETCH A, B TITLE('C');", ["call:fetch", "call:fetch+title"]),
        ("EXEC CICS LINK PROGRAM(WS) RESP(R);", ["call:cics-link+identifier"]),
    ],
)
def test_pli_forms(pli, keys):
    assert _keys(mf.pli_shapes(pli.encode())) == keys


@pytest.mark.parametrize(
    "pli",
    [
        "/* CALL A; %INCLUDE B; */",
        "// CALL A;",
        "X = 'CALL A; ++INCLUDE B';",
        "DCL A(5) FIXED; A(2) = 1; X = A(1);",
        "CALL = 1; IF = CALL + 1;",
        "ABC: PROC RETURNS(CHAR(8)); END ABC;",
        "OPEN FILE(F) TITLE('X'); READ FILE(F) INTO(R);",
        "GO TO L(2); REVERT ERROR; SIGNAL CONDITION(C);",
        "%P: PROC RETURNS(CHARACTER); CALL A; %END;",
        "RELEASE A;",
        "EXEC SQL FETCH C1 INTO :X;",
        " " * 72 + "CALL A;",
    ],
)
def test_pli_text_that_calls_nothing_gets_no_key(pli):
    assert _keys(mf.pli_shapes(pli.encode())) == []


def test_the_miner_registers_pli():
    suffixes, extract = miner.EXTRACTORS["pli"]
    assert ".pli" in suffixes
    shapes = extract(b"/* PL/I\n*/\n CALL HELPER;\n")
    assert [(s.key, s.line) for s in shapes] == [("call:call+undeclared", 3)]


def _asm(*lines: str) -> bytes:
    return "".join(f"{line}\n" for line in lines).encode()


@pytest.mark.parametrize(
    ("statement", "keys"),
    [
        ("         COPY  MEMB", ["import:copy"]),
        ("         COPY  &M", ["import:copy+symbolic"]),
        ("         EXEC SQL INCLUDE MEMB", ["import:sql-include"]),
        ("         EXEC SQL INCLUDE SQLCA", ["import:sql-include+system"]),
        ("         CALL  SUB", ["call:call"]),
        ("         CALL  (15)", ["call:call+register"]),
        ("         L     15,=V(SUB)", ["call:vcon"]),
        ("ADDR     DC    V(SUB)", ["call:vcon+dc"]),
        ("         LINK  EP=SUB", ["call:link+ep"]),
        ("         XCTL  (2,12),EP=SUB", ["call:xctl+ep"]),
        ("         LOAD  EPLOC=NAME", ["call:load+eploc"]),
        ("         ATTACH DE=ENTRY", ["call:attach+de"]),
        ("         BAL   14,NEXT", ["call:branch-link"]),
        ("         BALR  14,15", ["call:branch-link+register"]),
        ("         EXEC CICS LINK PROGRAM('SUB')", ["call:cics-link+literal"]),
        ("         EXEC CICS XCTL PROGRAM(NAME)", ["call:cics-xctl+identifier"]),
        ("         LOGIT 'HI'", ["call:macro"]),
        ("         WTO   'HI'", ["call:macro+system"]),
    ],
)
def test_hlasm_forms(statement, keys):
    assert _keys(mf.hlasm_shapes(_asm(statement))) == keys


@pytest.mark.parametrize(
    "source",
    [
        _asm("*        CALL  SUB", ".*       COPY  MEMB"),
        _asm("         DC    C' CALL SUB =V(SUB)'"),
        _asm("         SR    1,1                 LINK EP=SUB or =V(SUB)"),
        _asm("         LA    1,L'FIELD             CALL SUB"),
        _asm("         LA    1,SUB", "SUB      DS    F"),
        _asm(" " * 72 + "CALL SUB"),
        _asm("; x86 source", "section .text", "         call  printf"),
        # a continuation mark one column late leaves a line that is no statement
        _asm(f"{'*':<72}X", f"{'':<15}LENGTH(LEN)"),
        _asm(f"{'':<15}LENGTH(LEN)"),
    ],
)
def test_hlasm_text_that_calls_nothing_gets_no_key(source):
    assert _keys(mf.hlasm_shapes(source)) == []


def test_hlasm_continuation_and_inline_macros():
    continued = _asm(f"{'         EXEC CICS LINK':<71}X", f"{'':<15}PROGRAM('SUB')")
    assert [(s.key, s.line) for s in mf.hlasm_shapes(continued)] == [("call:cics-link+literal", 1)]
    inline = _asm("         MACRO", "         LOGIT", "         MEND", "         LOGIT")
    assert _keys(mf.hlasm_shapes(inline)) == ["call:macro+inline"]


def test_the_miner_registers_hlasm():
    suffixes, extract = miner.EXTRACTORS["hlasm"]
    assert {".asm", ".mac", ".hlasm"} <= set(suffixes)
    assert _keys(extract(b"* HLASM\n         CALL  HELPER\n")) == ["call:call"]


# ------------------------------------------------------------------------------------------------ BMS and CSD (#10127)


def _keys_and_lines(lang, text):
    return [(s.key, s.line) for s in miner.EXTRACTORS[lang][1](text.encode())]


@pytest.mark.parametrize(
    "text, want",
    [
        ("         COPY  ATTRS\n", [("import:copy", 1)]),
        ("pull     copy  attrs\n", [("import:copy", 1)]),
        ("         COPY  &MEMBER\n", [("import:copy+symbolic", 1)]),
        ("         COPY  ATTRS".ljust(72) + "00010000\n", [("import:copy", 1)]),
        ("*        COPY  ATTRS\n.*       COPY  ATTRS\n", []),
        ("         DFHMDF INITIAL='COPY ATTRS',POS=(1,1)\n", []),
        ("M1       DFHMSD TYPE=&SYSPARM\n         DFHMDI SIZE=(24,80)\n", []),
        # a literal continued past column 72 is still one statement, not a COPY
        ("         DFHMDF INITIAL='X".ljust(71) + "X\n               COPY ATTRS'\n", []),
    ],
)
def test_bms_shapes(text, want):
    assert _keys_and_lines("bms", text) == want


@pytest.mark.parametrize(
    "text, want",
    [
        ("DEFINE PROGRAM(A) GROUP(G)\n", [("import:define-program", 1)]),
        ("  define program (A) group(G)\n", [("import:define-program", 1)]),
        ("ALTER PROGRAM(A) GROUP(G)\n", [("import:define-program+alter", 1)]),
        ("USERDEFINE PROGRAM(A) GROUP(G)\n", [("import:define-program+userdefine", 1)]),
        ("DEFINE TRANSACTION(T) PROGRAM(A)\n", [("import:program-attribute+transaction", 1)]),
        (
            "DEFINE TRANSACTION(T) GROUP(G)\n* note\n       PROGRAM(A)\n",
            [("import:program-attribute+continued+transaction", 3)],
        ),
        ("DEFINE URIMAP(U)\n  PROGRAM(A)\n", [("import:program-attribute+continued+urimap", 2)]),
        (
            "DEFINE PROGRAM(A)\nDEFINE TRANSACTION(T) PROGRAM(A)\n",
            [("import:define-program", 1), ("import:program-attribute+transaction", 2)],
        ),
        ("DEFINE TRANSACTION(T) DESCRIPTION(RUNS PROGRAM(A) (ONCE))\n", []),
        ("* DEFINE PROGRAM(A)\n", []),
        ("DEFINE MAPSET(A) GROUP(A)\n", []),
        ("DELETE PROGRAM(A) GROUP(G)\nLIST GROUP(G)\n", []),
        # columns 73-80 are the sequence field
        ("DEFINE MAPSET(M)".ljust(72) + "PROGRAM(A)\n", []),
        ("//SYSIN DD *\n", []),
    ],
)
def test_csd_shapes(text, want):
    assert _keys_and_lines("csd", text) == want


@pytest.mark.parametrize(
    "text, keys",
    [
        # CALL forms
        ("CALL P1();\n", ["call:call"]),
        ("call p1 (1, 'a');\n", ["call:call"]),
        ("CALL P1;\n", ["call:call+no-arguments"]),
        ("CALL S1.P1();\n", ["call:call+qualified"]),
        ("CALL LOC1.S1.P1();\n", ["call:call+remote"]),
        ('CALL "P1"();\n', ["call:call+delimited"]),
        ('CALL S1."P1";\n', ["call:call+delimited+no-arguments+qualified"]),
        ("CALL\n  P1();\n", ["call:call"]),
        # function references
        ("SELECT F1(C1) FROM T1;\n", ["call:function"]),
        ('SELECT S1.F1(C1), "F2"(C1) FROM T1;\n', ["call:function+qualified", "call:function+delimited"]),
        ("SELECT LOC1.S1.F1(C1) FROM T1;\n", ["call:function+remote"]),
        ("SELECT S1.UPPER(C1) FROM T1;\n", ["call:function+qualified"]),  # a user's own UPPER
        ("SELECT F1(F2(1)) FROM TABLE(F3(1)) AS X;\n", ["call:function"] * 3),
        ("SELECT * FROM T1 JOIN T2 ON F1(T1.A) = T2.A;\n", ["call:function"]),
        # contexts
        (
            "CREATE PROCEDURE P0 () BEGIN DECLARE X INT; CALL P1(); SET X = F1(); END;\nCALL P2();\n",
            ["call:call+in-procedure", "call:function+in-procedure", "call:call"],
        ),
        (
            "CREATE OR REPLACE FUNCTION F0 (X INT) RETURNS INT RETURN F1(X);\nSELECT F2(1) FROM T;\n",
            ["call:function+in-function", "call:function"],
        ),
        (
            "CREATE TRIGGER TR AFTER INSERT ON T1 BEGIN ATOMIC CALL P1(); END;\nCALL P2();\n",
            ["call:call+in-trigger", "call:call"],
        ),
        (
            "CREATE PROCEDURE P0 () BEGIN IF A = 1 THEN CALL P1(); END IF; "
            "CASE B WHEN 1 THEN CALL P2(); END CASE; SET C = CASE WHEN 1 = 1 THEN 2 END; CALL P3(); END;\nCALL P4();\n",
            ["call:call+in-procedure"] * 3 + ["call:call"],
        ),
        # a named terminator
        (
            "--#SET TERMINATOR @\nCREATE PROCEDURE P0 () BEGIN CALL P1(); END@\nCALL P2()@\n",
            ["call:call+in-procedure", "call:call"],
        ),
        (
            "--#SET TERMINATOR !\nCREATE PROCEDURE P0 () CALL P1()!\nCALL P2()!\n",
            ["call:call+in-procedure", "call:call"],
        ),
        # import
        ("CONNECT TO SAMPLE;\n", ["import:connect"]),
        ("connect to sample user a using b;\n", ["import:connect"]),
    ],
)
def test_db2_sql_shapes(text, keys):
    assert _keys(mf.db2_sql_shapes(text.encode())) == keys


@pytest.mark.parametrize(
    "text",
    [
        "-- CALL P1();\n/* CALL P1();\n F1(1) */\n",
        "SELECT 'CALL P1() F1(1)' FROM T1;\n",
        "EXECUTE IMMEDIATE 'CALL P1()';\n",
        "CREATE TABLE T1 (A CHAR(2), B DECIMAL(15,2), FOREIGN KEY FK (A) REFERENCES S.T2 (A));\n",
        "CREATE UNIQUE INDEX S.X1\n  ON S.T1 (A ASC);\n",
        "CREATE VIEW V1 (A) AS SELECT COUNT(*) FROM T1;\n",
        "INSERT INTO T1 (A) VALUES (CHAR(1));\n",
        "GRANT SELECT ON T1 (A) TO PUBLIC;\n",
        "LABEL ON T1 (A IS 'x');\n",
        "WITH C1 (A) AS (SELECT 1 FROM T), C2 (B) AS (SELECT 2 FROM T) SELECT * FROM C1, C2;\n",
        "SELECT SYSFUN.F1(1), COALESCE(A, 0) FROM (VALUES (1)) AS X (A) WHERE A IN (1) AND EXISTS (SELECT 1 FROM T);\n",
        "CREATE FUNCTION S1.F1 (X INT) RETURNS VARCHAR(8) RETURN 'a';\n",
        "CREATE PROCEDURE S1.P1 (IN X INT) BEGIN DECLARE Y VARCHAR(8); END;\n",
        "CONNECT RESET;\nGRANT CONNECT TO PUBLIC;\n",
    ],
)
def test_db2_sql_text_that_invokes_nothing_gets_no_key(text):
    assert _keys(mf.db2_sql_shapes(text.encode())) == []


def test_db2_sql_lines_and_registration():
    source = b"/* a\n b */\nSELECT 'x\ny', F1(1) FROM T;\nCALL P1();\n"
    assert [(s.key, s.line) for s in mf.db2_sql_shapes(source)] == [("call:function", 4), ("call:call", 5)]
    suffixes, extract = miner.EXTRACTORS["db2_sql"]
    assert ".ddl" in suffixes
    assert [s.key for s in extract(b"CALL P1();")] == ["call:call"]


@pytest.mark.parametrize(
    "text, keys",
    [
        ("CALL p();\n", ["call:call"]),
        ('CALL s."P"();\n', ["call:call+delimited+qualified"]),
        ("SELECT f(1);\nSELECT * FROM s.g();\n", ["call:function", "call:function+qualified"]),
        ("UPDATE t SET a = f(a) WHERE g(b)::int > 0;\n", ["call:function", "call:function"]),
        ("DO $$ BEGIN PERFORM f(); CALL p(); END $$;\n", ["call:perform+in-do", "call:call+in-do"]),
        (
            "CREATE OR REPLACE FUNCTION o() RETURNS int AS $body$\nDECLARE x int;\nBEGIN\n  x := f(1);\n  RETURN g(x);\nEND;\n$body$ LANGUAGE plpgsql;\n",
            ["call:function+in-function"] * 2,
        ),
        ("CREATE FUNCTION o() RETURNS int LANGUAGE sql AS $$ SELECT f() $$;\n", ["call:function+in-function"]),
        ("CREATE PROCEDURE o() LANGUAGE sql BEGIN ATOMIC CALL p(); END;\n", ["call:call+in-procedure"]),
        ("CREATE PROCEDURE o() AS $$ BEGIN CALL p(); END $$ LANGUAGE plpgsql;\n", ["call:call+in-procedure"]),
        (
            "CREATE TRIGGER x AFTER INSERT ON t FOR EACH ROW EXECUTE FUNCTION f();\n",
            ["call:execute-function+in-trigger"],
        ),
        (
            "CREATE CONSTRAINT TRIGGER x AFTER UPDATE ON t EXECUTE PROCEDURE s.f();\n",
            ["call:execute-procedure+in-trigger+qualified"],
        ),
        (
            "BEGIN;\nCREATE FUNCTION o() RETURNS void AS $$ BEGIN PERFORM f(); END $$ LANGUAGE plpgsql;\nCOMMIT;\n",
            ["call:perform+in-function"],
        ),
        ("CREATE EXTENSION IF NOT EXISTS pgcrypto;\n", ["import:extension"]),
        (
            "\\i a.sql\n  \\ir b.sql\n\\include c.sql\n\\include_relative d.sql\n",
            ["import:psql-i", "import:psql-ir", "import:psql-include", "import:psql-include-relative"],
        ),
    ],
)
def test_postgresql_shapes(text, keys):
    assert _keys(mf.postgresql_shapes(text.encode())) == keys


@pytest.mark.parametrize(
    "text",
    [
        "-- CALL p();\n/* a /* nested */ f() */\n",
        "SELECT 'f()', E'it\\'s g()', $$ h() $$, $q$ CALL p() $q$;\n",
        "CREATE FUNCTION o() RETURNS void AS $$ BEGIN EXECUTE 'CALL p()'; EXECUTE format($f$ g() $f$); END $$;\n",
        "PREPARE s (int) AS SELECT 1;\nEXECUTE s(1);\n",
        "SELECT x::numeric(10, 2), CAST(y AS varchar(3)), now(), nextval('q'), pg_catalog.set_config('a', 'b', true);\n",
        "CREATE TABLE IF NOT EXISTS s.t (a varchar(2) DEFAULT gen_random_uuid(), b int REFERENCES u (id));\n",
        "CREATE INDEX i ON t USING gin (a);\nCOPY t (a, b) FROM stdin;\n",
        "DROP FUNCTION IF EXISTS f(int);\nGRANT EXECUTE ON FUNCTION f(int) TO r;\n",
        "BEGIN;\nCOMMIT;\n\\echo f()\n\\connect db\n",
    ],
)
def test_postgresql_text_that_invokes_nothing_gets_no_key(text):
    assert _keys(mf.postgresql_shapes(text.encode())) == []


@pytest.mark.parametrize(
    "text, keys",
    [
        (".read a.sql\n", ["import:dot-read"]),
        (".load ./ext\n", ["import:dot-load"]),
        (".import --csv data.csv t\n", ["import:dot-import"]),
        ("ATTACH 'o.db' AS o;\n", ["import:attach"]),
        ("attach database 'o.db' as o;\n", ["import:attach+database"]),
        ("SELECT load_extension('mod_spatialite');\n", ["import:load-extension"]),
        # no file to load, no call, and a dot command only at the left margin
        ("ATTACH ':memory:' AS m;\nATTACH '' AS t;\n", []),
        ("-- .read a.sql\n/* ATTACH 'x' AS y */\nSELECT '\n.read b.sql';\n  .read c.sql\n", []),
        ("SELECT f(1), count(*) FROM t;\nCREATE TRIGGER x AFTER INSERT ON t BEGIN SELECT g(); END;\n", []),
    ],
)
def test_sqlite_shapes(text, keys):
    assert _keys(mf.sqlite_shapes(text.encode())) == keys


def test_postgresql_and_sqlite_lines_and_registration():
    source = b"/* a\n b */\nCREATE FUNCTION o() RETURNS void AS $$\nBEGIN\n  PERFORM f();\nEND\n$$ LANGUAGE plpgsql;\n"
    assert [(s.key, s.line) for s in mf.postgresql_shapes(source)] == [("call:perform+in-function", 5)]
    suffixes, extract = miner.EXTRACTORS["postgresql"]
    assert ".pgsql" in suffixes
    assert [s.key for s in extract(b"CALL p();")] == ["call:call"]
    assert [(s.key, s.line) for s in mf.sqlite_shapes(b"\n.read a.sql\n")] == [("import:dot-read", 2)]
    assert [s.key for s in miner.EXTRACTORS["sqlite"][1](b".read a.sql\n")] == ["import:dot-read"]


# ------------------------------------------------------------------------- x86 / ARM / ... assembly, AGC, yacc (#10127)


@pytest.mark.parametrize(
    "text, keys",
    [
        ('%include "a.inc"\n', ["import:percent-include"]),
        ('  .include "a.s"\n', ["import:dot-include"]),
        ('blob: .incbin "a.bin"\n', ["import:incbin"]),
        ('incbin "a.bin"\n', ["import:incbin"]),
        ("INCLUDE macros.inc\n", ["import:include+unquoted"]),
        ("includelib kernel32.lib\n", ["import:includelib+unquoted"]),
        ('#include "a.h"\n', ["import:hash-include"]),
        ("# include <sys/a.h>\n", ["import:hash-include+angle"]),
        ("    call helper\n", ["call:call"]),
        ("L1: callq helper\n", ["call:call+suffix"]),
        ("    call helper@PLT\n", ["call:call+plt"]),
        ("    call near ptr helper\n", ["call:call+sized"]),
        ("    call nz, helper\n", ["call:call+conditional"]),
        ("    call *%eax\n", ["call:call+indirect"]),
        ("    call rax\n", ["call:call+indirect"]),
        ("    call dword ptr [ebx+4]\n", ["call:call+memory+sized"]),
        ("    call 1f\n", ["call:call+local-label"]),
        ("    call CNAME(memcpy)\n", ["call:call+wrapped"]),
        ("    bl helper\n", ["call:bl"]),
        ("    bleq helper\n", ["call:bl+conditional"]),
        ("    bl.w helper\n", ["call:bl+suffix"]),
        ("    blx r3\n", ["call:blx+indirect"]),
        ("    blr x8\n", ["call:blr+indirect"]),
        ("    jal helper\n", ["call:jal"]),
        ("    jal ra, helper\n", ["call:jal+link-register"]),
        ("    jalr t0\n", ["call:jalr+indirect"]),
        ("    bal helper\n", ["call:bal"]),
        ("    jsr helper ; comment\n", ["call:jsr"]),
        ("    bsr.w helper\n", ["call:bsr+suffix"]),
        ("    rcall helper\n", ["call:rcall"]),
        ("    tail helper\n", ["call:tail"]),
    ],
)
def test_assembly_forms(text, keys):
    assert _keys(miner.assembly_shapes(text.encode())) == keys


@pytest.mark.parametrize(
    "text",
    [
        "; call helper\n",
        "# call helper\n",
        "// call helper\n",
        '/* %include "a"\n   call helper */\n',
        '    .ascii "call helper"\n',
        "    jmp helper\n",
        "    blt helper\n",
        "    bls helper\n",
        "    ble helper\n",
        "    mov $helper, %eax\n",
        "    bsr %eax, %ecx\n",  # x86 bit scan
        "    bsr eax, ecx\n",
        "calls: .long 0\n",
        "    .globl call_me\n",
        "include_b: dd 0\n",
        "    ret\n",
    ],
)
def test_assembly_text_that_invokes_nothing_gets_no_key(text):
    assert _keys(miner.assembly_shapes(text.encode())) == []


def test_assembly_lines_after_a_block_comment():
    assert _keys_and_lines("assembly", "/* a\n b */\n\n    call f\n") == [("call:call", 4)]


def _agc(*lines: str) -> bytes:
    return "".join(f"{line}\n" for line in lines).encode()


@pytest.mark.parametrize(
    "source, keys",
    [
        (_agc("$LIB.agc  # a log section"), ["import:dollar-include"]),
        (_agc("\t\tTC\tSUB"), ["call:tc"]),
        (_agc("\t\tTCR\tSUB"), ["call:tcr"]),
        (_agc("GO\t\tTC\tSUB"), ["call:tc+labelled"]),
        (_agc(" +2\t\tTC\tSUB"), ["call:tc+labelled"]),
        (_agc("\t\tTC\tSUB +1"), ["call:tc+offset"]),
        (_agc("\t\tTC\tPOSTJUMP", "\t\tEBANK=\tX", "\t\tCADR\tSUB"), ["call:tc", "call:dispatch+cadr"]),
        (_agc("\t\tCALL", "\t\t\tSUB"), ["call:interpretive-call"]),
        (_agc("\t\tDLOAD\tCALL", "\t\t\tX", "\t\t\tSUB"), ["call:interpretive-call+paired"]),
        (_agc("\t\tSTCALL\tX", "\t\t\tSUB"), ["call:stcall"]),
    ],
)
def test_agc_forms(source, keys):
    assert _keys(miner.agc_shapes(source)) == keys


@pytest.mark.parametrize(
    "source",
    [
        _agc("# TC SUB", "# $LIB.agc"),
        _agc("\t\tTC\tQ"),
        _agc("\t\tTC\t+3"),
        _agc("\t\tTCF\tSUB"),
        _agc("\t\tBZF\tSUB"),
        _agc("\t\tCA\tSUB"),
        _agc("\t\tCOUNT*\t$$/SUB"),
        _agc("\t\tCADR\tSUB"),  # an address word that follows no dispatch helper
    ],
)
def test_agc_text_that_invokes_nothing_gets_no_key(source):
    assert _keys(miner.agc_shapes(source)) == []


@pytest.mark.parametrize(
    "text, keys",
    [
        ('%{\n#include "a.h"\n%}\n', ["import:include"]),
        ("  # include <a.h>\n", ["import:include+angle"]),
        ("%%\nr: A { f(); }\n%%\n", ["call:action"]),
        ("%{\nstatic void i(void) { f(); }\n%}\n%%\n%%\n", ["call:prologue"]),
        ("%%\n%%\nint main(void) { return f(); }\n", ["call:epilogue"]),
        ("%%\nr: A { p->f(); }\n%%\n", ["call:action+member"]),
        ("%%\n[0-9]+ { f(1); }\n%%\n", ["call:action"]),
    ],
)
def test_yacc_forms(text, keys):
    assert _keys(miner.yacc_shapes(text.encode())) == keys


@pytest.mark.parametrize(
    "text",
    [
        '/* #include "a.h" */\n',
        '// #include "a.h"\n',
        '%{\nchar *s = "#include \\"a.h\\"";\n%}\n',
        '%%\nr: A { puts_ = "f()"; /* g() */ }\n%%\n',
        "%%\nr: A { if (x) { while (y) {} } return sizeof(int); }\n%%\n",
        "%%\nr: f '(' g ')' ;\n%%\n",  # the grammar itself calls nothing
        "%{\nint f(int);\n%}\n%%\n",  # a prototype
        "%{\n#define M(a) { g(a); }\n%}\n%%\n",
    ],
)
def test_yacc_text_that_invokes_nothing_gets_no_key(text):
    assert _keys(miner.yacc_shapes(text.encode())) == []


@pytest.mark.parametrize(
    "lang, suffix, text, want",
    [
        ("assembly", ".S", "\n    bl helper\n", ("call:bl", 2)),
        ("agc_assembly", ".agc", "\n\t\tTC\tSUB\n", ("call:tc", 2)),
        ("yacc", ".l", "%%\n. { f(); }\n", ("call:action", 2)),
    ],
)
def test_the_miner_registers_assembly_agc_and_yacc(lang, suffix, text, want):
    assert suffix in miner.EXTRACTORS[lang][0]
    assert _keys_and_lines(lang, text) == [want]


@pytest.mark.parametrize(
    ("lang", "text", "keys"),
    [
        ("acs", '#include "a.acs"\n#import "b.acs"\n', ["import:include", "import:import"]),
        ("acs", "script 1 (void) { helper(); }\n", ["call:function+in-script"]),
        ("acs", "function void a(void) { helper(); }\n", ["call:function+in-function"]),
        ("acs", "script 1 (void) { ACS_Execute(2, 0); }\n", ["call:script-run+in-script"]),
        ("zscript", '#include "zs/a.zs"\n', ["import:include"]),
        ("zscript", "class A { void F() { Help(); } }", ["call:plain"]),
        ("zscript", "class A { void F() { self.Help(); } }", ["call:self"]),
        ("zscript", "class A { void F() { Super.Help(); } }", ["call:super"]),
        ("zscript", "class A { void F() { other.Help(); } }", ["call:member"]),
        ("zscript", "class A { States {\n Spawn: TNT1 A 1 A_Look; Loop; } }", ["call:state-action"]),
        ("zscript", "class A { States {\n Spawn: TNT1 A 1 A_Chase(); Stop; } }", ["call:state-action+parenthesized"]),
        ("m4", "include(`a.m4')\n", ["import:include+backtick"]),
        ("m4", "m4_include([a.m4])\n", ["import:m4_include+bracket"]),
        ("m4", "x sinclude(a.m4)\n", ["import:sinclude+mid-line+unquoted"]),
        ("m4", "define(`a', `b')\nfoo(1)\n", ["call:macro"]),
        ("m4", "AC_REQUIRE([FOO])\n", ["call:require"]),
        ("m4", "indir(`foo')\n", ["call:indirect"]),
        ("m4", "define(`foo', `x')\nfoo\n", ["call:bare"]),
    ],
)
def test_each_acs_zscript_and_m4_form_gets_its_key(lang, text, keys):
    assert _keys(miner.EXTRACTORS[lang][1](text.encode())) == keys


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        ("acs", '// helper();\n/* a(); */\n"b()"\n'),
        ("acs", "script 1 (void) { if (x) { while (y) {} } }\nfunction void a(void) {}\n"),
        ("zscript", '// Help();\n/* Help(); */\nstring s = "Help()";\n'),
        ("zscript", "class A { void Help() { if (x) {} return; } States { Spawn: TNT1 A -1; Wait; } }"),
        ("m4", "dnl foo(1) include(`a.m4')\n# foo(1)\n"),
        ("m4", "define(`foo', `x')\n"),
    ],
)
def test_acs_zscript_and_m4_text_that_calls_nothing_gets_no_key(lang, text):
    assert [k for k in _keys(miner.EXTRACTORS[lang][1](text.encode())) if k.startswith(("call:", "import:"))] == []


@pytest.mark.parametrize(("lang", "suffix"), [("acs", ".acs"), ("zscript", ".zs"), ("m4", ".m4")])
def test_the_miner_registers_acs_zscript_and_m4(lang, suffix):
    assert suffix in miner.EXTRACTORS[lang][0]
    assert lang in miner.GRAMMARLESS


@pytest.mark.parametrize(
    ("lang", "text", "keys"),
    [
        ("abap", "INCLUDE lib.\n", ["import:include"]),
        ("abap", "include /ns/lib if found.\n", ["import:include+if-found+namespace"]),
        ("abap", "TYPE-POOLS: abap, icon.\n", ["import:type-pools+chain", "import:type-pools+chain"]),
        ("abap", "PERFORM help.\n", ["call:perform"]),
        ("abap", "PERFORM: a, b.\n", ["call:perform+chain", "call:perform+chain"]),
        ("abap", "PERFORM help IN PROGRAM other IF FOUND.\n", ["call:perform+in-program"]),
        ("abap", "PERFORM help(other).\n", ["call:perform+external"]),
        ("abap", "CALL FUNCTION 'HELP'.\n", ["call:call-function+literal"]),
        ("abap", "CALL FUNCTION lv_name.\n", ["call:call-function+variable"]),
        ("abap", "CALL TRANSACTION 'SE38'.\n", ["call:call-transaction+literal"]),
        ("abap", "CALL METHOD obj->help.\n", ["call:call-method+instance"]),
        ("abap", "CALL METHOD zcl=>help( ).\n", ["call:call-method+static"]),
        ("abap", "obj->help( ).\n", ["call:method+instance"]),
        ("abap", "me->help( ).\n", ["call:method+me"]),
        ("abap", "super->help( ).\n", ["call:method+super"]),
        ("abap", "zcl=>help( ).\n", ["call:method+static"]),
        ("abap", "zcl=>get( )->help( ).\n", ["call:method+static", "call:method+chained+instance"]),
        ("abap", "obj->zif_a~help( ).\n", ["call:method+instance+interface"]),
        ("abap", "x = help( 1 ).\n", ["call:method+bare"]),
        ("abap", "x = |a { help( ) } b|.\n", ["call:method+bare"]),
        ("abap", "x = NEW zcl_a( ).\n", ["call:new"]),
        ("livecode", 'start using stack "lib"\n', ["import:start-using+quoted+stack"]),
        ("livecode", "start using stack (the folder)\n", ["import:start-using+expression+stack"]),
        ("livecode", 'require "lib"\n', ["import:require+quoted"]),
        ("livecode", 'include "a.lc"\n', ["import:include+quoted"]),
        ("livecode", "use com.livecode.foreign\n", ["import:use+unquoted"]),
        ("livecode", "   help 1\n", ["call:command"]),
        ("livecode", "if x then help\n", ["call:command+after-then"]),
        ("livecode", "get help()\n", ["call:function"]),
        ("livecode", 'send "help" to me in 2 seconds\n', ["call:send+delayed+literal+to"]),
        ("livecode", 'dispatch function "help" to stack s\n', ["call:dispatch+function+literal+to"]),
        ("livecode", "call tName of me\n", ["call:call+variable"]),
    ],
)
def test_each_abap_and_livecode_form_gets_its_key(lang, text, keys):
    assert _keys(miner.EXTRACTORS[lang][1](text.encode())) == keys


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        ("abap", "* PERFORM help.\n\" me->help( ).\n  x = 'help( )'. \" INCLUDE lib.\n"),
        ("abap", "x = |help( ) { y }|.\nWRITE `PERFORM help.`.\nx = 'CALL FUNCTION f'.\n"),
        ("abap", "INCLUDE TYPE ty.\nINCLUDE STRUCTURE st.\nPERFORM (lv_name).\n"),
        ("abap", "x = lines( t ).\nDATA(y) = VALUE ty( a = 1 ).\nMETHODS help IMPORTING VALUE(a) TYPE i.\n"),
        ("livecode", '-- help\n// help()\n# help\n/* help\nrequire "a" */\n'),
        ("livecode", 'put "help(); use lib" into t\non help\nend help\nx = 1\n'),
        ("livecode", "put a & \\\n   b into t\n"),
        ("livecode", "begin bytecode\n   register tResult\nend bytecode\n"),
    ],
)
def test_abap_and_livecode_text_that_calls_nothing_gets_no_key(lang, text):
    assert [k for k in _keys(miner.EXTRACTORS[lang][1](text.encode())) if k.startswith(("call:", "import:"))] == []


@pytest.mark.parametrize(("lang", "suffix"), [("abap", ".abap"), ("livecode", ".livecodescript")])
def test_the_miner_registers_abap_and_livecode(lang, suffix):
    assert suffix in miner.EXTRACTORS[lang][0]
    assert lang in miner.GRAMMARLESS


# ------------------------------------------------------------------------------------------------ project names


def test_fortran_text_the_grammar_cannot_parse_keeps_its_unit_and_its_keywords_are_no_calls():
    units = miner._ftn_units(
        b"module m\ncontains\nreal function f(x)\nend function\nsubroutine s\nif (a) then\nendif\nend\n"
    )
    assert [u for _, u in units] == [None, None, "in-function", None, "in-subroutine", None]
    assert miner._ftn_unit_at(units, 60, {"in-if"}) == {"in-if", "in-subroutine"}
    assert miner._ftn_unit_at(units, 60, {"in-program"}) == {"in-program"}
    broken = b"subroutine s(n)\n@@ ((\nx = IF (n)\ny = INTENT(n) + f(n)\nend subroutine s\n"
    assert {k for k in _keys(miner.fortran_shapes(broken)) if k.startswith("call:")} <= {"call:function+in-subroutine"}


@pytest.mark.parametrize(
    ("lang", "suffix", "caller", "array", "function"),
    [
        (
            "ada",
            ".adb",
            "with P; use P;\nprocedure App is\n   N : Integer;\nbegin\n   N := Rate (2);\nend App;\n",
            "package P is\n   Rate : Table;\nend P;\n",
            "function Rate (X : Integer) return Integer is\nbegin\n   return X;\nend Rate;\n",
        ),
        (
            "fortran",
            ".f90",
            "subroutine app(n)\n  use p\n  integer :: n\n  n = rate(2)\nend subroutine app\n",
            "module p\n  integer :: rate(4)\nend module p\n",
            "integer function rate(x)\n  integer :: x\n  rate = x\nend function rate\n",
        ),
        (
            "pli",
            ".pli",
            " APP: PROC;\n   DCL N FIXED BIN;\n   N = RATE(2);\n END APP;\n",
            " P: PROC;\n   DCL RATE(4) FIXED BIN;\n END P;\n",
            " RATE: PROC(X) RETURNS(FIXED BIN);\n   RETURN(X);\n END RATE;\n",
        ),
    ],
)
def test_an_array_of_another_file_is_no_call_unless_the_repository_has_a_procedure_of_that_name(
    tmp_path, lang, suffix, caller, array, function
):
    def calls(**files) -> list[str]:
        paths = []
        for name, text in files.items():
            paths.append(tmp_path / (name + suffix))
            paths[-1].write_text(text)
        extract = miner.EXTRACTORS[lang][1]
        with miner.project_names(lang, paths):
            return [k for k in _keys(extract(caller.encode())) if k.startswith("call:")]

    alone = [k for k in _keys(miner.EXTRACTORS[lang][1](caller.encode())) if k.startswith("call:")]
    assert len(alone) == 1
    assert calls(app=caller, p=array) == []
    assert calls(app=caller, p=array, rate=function) == alone
