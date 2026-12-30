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
           SELECT I-FILE ASSIGN TO 'IN'.
           SELECT O2-FILE ASSIGN TO 'OUT'.
           SELECT O3-FILE ASSIGN TO 'RPT'.
           SELECT S-FILE ASSIGN TO SORTWK01.
       DATA DIVISION.
       FILE SECTION.
       FD  I-FILE.
       01  I-REC PIC X(40).
       FD  O2-FILE.
       01  O2-REC PIC X(40).
       FD  O3-FILE.
       01  O3-REC PIC X(121).
       SD  S-FILE.
       01  S-REC PIC X(40).
       01  K1-R.
           05 K1 PIC X(10).
           05 FILLER PIC X(30).
       01  K2-R.
           05 K2 PIC X(10).
           05 FILLER PIC X(30).
       WORKING-STORAGE SECTION.
       01  W-EOF PIC X.
       01  W-REC PIC X(40).
       01  W-HELD PIC X(40).
       01  W-N PIC 9(15).
       01  W-COUNT PIC 9(15).
       01  W-LINES PIC 9(3).
       01  W-LINE PIC X(121).
       PROCEDURE DIVISION.
       MAIN-PARA.
           OPEN OUTPUT O2-FILE
           CLOSE O2-FILE
           OPEN OUTPUT O3-FILE
           CLOSE O3-FILE
           PERFORM OP-1
           IF W-COUNT = 0
               MOVE 12 TO RETURN-CODE
               GOBACK
           END-IF
           PERFORM OP-2
           PERFORM OP-3
           GOBACK.
       OP-1.
           MOVE 0 TO W-COUNT
           OPEN INPUT I-FILE
           MOVE 'N' TO W-EOF
           PERFORM UNTIL W-EOF = 'Y'
               READ I-FILE
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END ADD 1 TO W-COUNT
               END-READ
           END-PERFORM
           CLOSE I-FILE.
       OP-2.
           SORT S-FILE ON ASCENDING KEY K1
               WITH DUPLICATES IN ORDER
               USING I-FILE
               OUTPUT PROCEDURE OUT-2.
       OUT-2.
           OPEN OUTPUT O2-FILE
           MOVE 'N' TO W-EOF
           MOVE 0 TO W-N
           MOVE 0 TO W-LINES
           PERFORM UNTIL W-EOF = 'Y'
               RETURN S-FILE INTO W-REC
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END PERFORM REC-2
               END-RETURN
           END-PERFORM
           CLOSE O2-FILE.
       REC-2.
           IF W-N > 0 AND W-REC(1:10) = W-HELD(1:10)
               ADD 1 TO W-N
               IF W-N = 2 WRITE O2-REC FROM W-HELD END-IF
               WRITE O2-REC FROM W-REC
           ELSE
               MOVE W-REC TO W-HELD
               MOVE 1 TO W-N
           END-IF.
       OP-3.
           SORT S-FILE ON ASCENDING KEY K2
               WITH DUPLICATES IN ORDER
               USING I-FILE
               OUTPUT PROCEDURE OUT-3.
       OUT-3.
           OPEN OUTPUT O3-FILE
           MOVE 'N' TO W-EOF
           MOVE 0 TO W-N
           MOVE 0 TO W-LINES
           PERFORM UNTIL W-EOF = 'Y'
               RETURN S-FILE INTO W-REC
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END PERFORM REC-3
               END-RETURN
           END-PERFORM
           IF W-N > 0 PERFORM LINE-3 END-IF
           CLOSE O3-FILE.
       REC-3.
           IF W-N > 0 AND W-REC(1:10) = W-HELD(1:10)
               ADD 1 TO W-N
           ELSE
               IF W-N > 0 PERFORM LINE-3 END-IF
               MOVE W-REC TO W-HELD
               MOVE 1 TO W-N
           END-IF.
       LINE-3.
           IF W-LINES = 0 OR W-LINES = 58
               PERFORM HEAD-3
           END-IF
           MOVE SPACES TO W-LINE
           MOVE W-HELD(1:10) TO W-LINE(2:10)
           MOVE W-N TO W-LINE(25:15)
           WRITE O3-REC FROM W-LINE
           ADD 1 TO W-LINES.
       HEAD-3.
           MOVE SPACES TO W-LINE
           MOVE '1' TO W-LINE(1:1)
           MOVE '(1,10,CH)' TO W-LINE(2:9)
           MOVE 'VALUE COUNT' TO W-LINE(25:11)
           WRITE O3-REC FROM W-LINE
           MOVE 1 TO W-LINES.
