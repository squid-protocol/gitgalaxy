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
           SELECT I1-FILE ASSIGN TO SORTJNF1.
           SELECT I2-FILE ASSIGN TO SORTJNF2.
           SELECT O1-FILE ASSIGN TO OUT1.
           SELECT O2-FILE ASSIGN TO OUT2.
           SELECT S1-FILE ASSIGN TO SORTWK01.
           SELECT S2-FILE ASSIGN TO SORTWK02.
       DATA DIVISION.
       FILE SECTION.
       FD  I1-FILE.
       01  I1-REC PIC X(40).
       FD  I2-FILE.
       01  I2-REC PIC X(40).
       FD  O1-FILE.
       01  O1-REC PIC X(50).
       FD  O2-FILE.
       01  O2-REC PIC X(50).
       SD  S1-FILE.
       01  S1-REC PIC X(40).
       01  K1-1-R.
           05 K1-1 PIC X(10).
           05 FILLER PIC X(30).
       SD  S2-FILE.
       01  S2-REC PIC X(40).
       01  K2-1-R.
           05 K2-1 PIC X(10).
           05 FILLER PIC X(30).
       WORKING-STORAGE SECTION.
       01  W-EOF PIC X.
       01  W-DONE PIC X.
       01  W-ANY PIC X.
       01  N2 PIC 9(7).
       01  P2 PIC 9(7).
       01  J2 PIC 9(7).
       01  W-A PIC X(40).
       01  W-B PIC X(40).
       01  W-KEY1 PIC X(10).
       01  W-KEY2 PIC X(10).
       01  W-TAB.
           05 T-REC PIC X(40) OCCURS 50000 TIMES.
       01  W-J PIC X(50).
       01  C1-R REDEFINES W-J.
           05 FILLER PIC X(34).
           05 C1 PIC X(1).
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE 0 TO N2
           SORT S2-FILE
               ON ASCENDING KEY K2-1
               USING I2-FILE
               OUTPUT PROCEDURE LOAD-F2
           OPEN OUTPUT O1-FILE
           OPEN OUTPUT O2-FILE
           MOVE 1 TO P2
           SORT S1-FILE
               ON ASCENDING KEY K1-1
               USING I1-FILE
               OUTPUT PROCEDURE JOIN-F1
           CLOSE O1-FILE
           CLOSE O2-FILE
           GOBACK.
       LOAD-F2.
           MOVE 'N' TO W-EOF
           PERFORM UNTIL W-EOF = 'Y'
               RETURN S2-FILE INTO W-B
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END PERFORM KEEP-F2
               END-RETURN
           END-PERFORM.
       KEEP-F2.
           IF N2 = 50000
               DISPLAY 'DFSORT JOINKEYS: F2 is over the model''s table'
                   UPON SYSERR
               MOVE 16 TO RETURN-CODE
               STOP RUN
           END-IF
           ADD 1 TO N2
           MOVE W-B TO T-REC(N2).
       JOIN-F1.
           MOVE 'N' TO W-EOF
           PERFORM UNTIL W-EOF = 'Y'
               RETURN S1-FILE INTO W-A
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END PERFORM JOIN-REC
               END-RETURN
           END-PERFORM.
       JOIN-REC.
           MOVE W-A(1:10) TO W-KEY1(1:10)
           MOVE 'N' TO W-DONE
           PERFORM UNTIL W-DONE = 'Y'
               IF P2 > N2
                   MOVE 'Y' TO W-DONE
               ELSE
                   MOVE T-REC(P2) TO W-B
                   MOVE W-B(1:10) TO W-KEY2(1:10)
                   IF W-KEY2 < W-KEY1
                       ADD 1 TO P2
                   ELSE
                       MOVE 'Y' TO W-DONE
                   END-IF
               END-IF
           END-PERFORM
           MOVE P2 TO J2
           MOVE 'N' TO W-DONE
           PERFORM UNTIL W-DONE = 'Y'
               IF J2 > N2
                   MOVE 'Y' TO W-DONE
               ELSE
                   MOVE T-REC(J2) TO W-B
                   MOVE W-B(1:10) TO W-KEY2(1:10)
                   IF W-KEY2 = W-KEY1
                       PERFORM EMIT-PAIR
                       ADD 1 TO J2
                   ELSE
                       MOVE 'Y' TO W-DONE
                   END-IF
               END-IF
           END-PERFORM.
       EMIT-PAIR.
           MOVE W-A(1:40) TO W-J(1:40)
           MOVE W-B(11:10) TO W-J(41:10)
           MOVE 'N' TO W-ANY
           IF (C1 = 'A')
               WRITE O1-REC FROM W-J
               MOVE 'Y' TO W-ANY
           END-IF
           IF W-ANY = 'N'
               WRITE O2-REC FROM W-J
           END-IF.
