       IDENTIFICATION DIVISION.
       PROGRAM-ID. DFSORTST.
       ENVIRONMENT DIVISION.
       CONFIGURATION SECTION.
       OBJECT-COMPUTER. GG
           PROGRAM COLLATING SEQUENCE IS EB.
       SPECIAL-NAMES.
           ALPHABET EB IS EBCDIC.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT I1-FILE ASSIGN TO SORTIN.
           SELECT O-FILE ASSIGN TO SORTOUT.
           SELECT S-FILE ASSIGN TO SORTWK01.
       DATA DIVISION.
       FILE SECTION.
       FD  I1-FILE.
       01  I1-REC PIC X(40).
       FD  O-FILE.
       01  O-REC PIC X(40).
       SD  S-FILE.
       01  S-REC PIC X(40).
       01  K1-R.
           05 K1 PIC X(10).
           05 FILLER PIC X(30).
       WORKING-STORAGE SECTION.
       01  W-EOF PIC X.
       01  W-REC PIC X(40).
       01  W-IN PIC X(40).
       01  SUM1-R REDEFINES W-IN.
           05 FILLER PIC X(20).
           05 SUM1 PIC S9(5).
       01  W-ACC PIC X(40).
       01  ACC1-R REDEFINES W-ACC.
           05 FILLER PIC X(20).
           05 ACC1 PIC S9(5).
       01  W-HAVE PIC X.
       01  W-MANY PIC X.
       01  U1-N PIC 9(5).
       01  U1-X REDEFINES U1-N PIC X(5).
       01  W-OUT PIC X(40).
       PROCEDURE DIVISION.
       MAIN-PARA.
           SORT S-FILE ON ASCENDING KEY K1 WITH DUPLICATES IN ORDER
               INPUT PROCEDURE READ-ALL
               OUTPUT PROCEDURE WRITE-ALL
           GOBACK.
       WRITE-ALL.
           OPEN OUTPUT O-FILE
           MOVE 'N' TO W-EOF
           MOVE 'N' TO W-HAVE
           PERFORM UNTIL W-EOF = 'Y'
               RETURN S-FILE INTO W-IN
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END PERFORM SUM-REC
               END-RETURN
           END-PERFORM
           IF W-HAVE = 'Y' PERFORM SUM-EMIT END-IF
           CLOSE O-FILE.
       SUM-REC.
           IF W-HAVE = 'Y' AND W-IN(1:10) = W-ACC(1:10)
               IF W-IN(11:10) NOT = W-ACC(11:10) PERFORM SUM-UNDEFINED
               END-IF
               MOVE 'Y' TO W-MANY
                   ADD SUM1 TO ACC1 ON SIZE ERROR PERFORM SUM-OVERFLOW
               END-ADD
           ELSE
               IF W-HAVE = 'Y' PERFORM SUM-EMIT END-IF
               MOVE W-IN TO W-ACC
               MOVE 'Y' TO W-HAVE
               MOVE 'N' TO W-MANY
           END-IF.
       SUM-EMIT.
           IF W-MANY = 'Y' AND ACC1 NOT < 0
               MOVE ACC1 TO U1-N
               MOVE U1-X TO W-ACC(21:5)
           END-IF
           PERFORM BUILD-OUT
           WRITE O-REC FROM W-OUT.
       SUM-OVERFLOW.
           DISPLAY 'DFSORT SUM: a sum does not fit its field' UPON
               SYSERR
           MOVE 16 TO RETURN-CODE
           STOP RUN.
       SUM-UNDEFINED.
           DISPLAY 'DFSORT SUM: record kept unpredictable (no EQUALS)'
               UPON SYSERR
           MOVE 16 TO RETURN-CODE
           STOP RUN.
       READ-ALL.
           OPEN INPUT I1-FILE
           MOVE 'N' TO W-EOF
           PERFORM UNTIL W-EOF = 'Y'
               READ I1-FILE INTO W-REC
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END
                       PERFORM BUILD-IN
                       RELEASE S-REC FROM W-IN
               END-READ
           END-PERFORM
           CLOSE I1-FILE.
       BUILD-IN.
           MOVE W-REC(1:40) TO W-IN(1:40).
       BUILD-OUT.
           MOVE W-ACC(1:25) TO W-OUT(1:25)
           MOVE SPACES TO W-OUT(26:15).
