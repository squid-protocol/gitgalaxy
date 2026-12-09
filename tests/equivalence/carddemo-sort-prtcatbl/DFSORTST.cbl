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
       01  I1-REC PIC X(50).
       FD  O-FILE.
       01  O-REC PIC X(41).
       SD  S-FILE.
       01  S-REC.
           05 K1-X PIC X(11).
           05 K1 REDEFINES K1-X PIC S9(11).
           05 K2-X PIC X(2).
           05 K2 REDEFINES K2-X PIC X(2).
           05 K3-X PIC X(4).
           05 K3 REDEFINES K3-X PIC S9(4).
           05 S-DATA PIC X(50).
       WORKING-STORAGE SECTION.
       01  W-EOF PIC X.
       01  W-REC PIC X(50).
       01  W-OUT PIC X(41).
       01  E1-X PIC X(11).
       01  E1-N REDEFINES E1-X PIC S9(11).
       01  E1-U PIC 9(11).
       PROCEDURE DIVISION.
       MAIN-PARA.
           SORT S-FILE ON ASCENDING KEY K1
               ON ASCENDING KEY K2
               ON ASCENDING KEY K3
               INPUT PROCEDURE READ-ALL
               OUTPUT PROCEDURE WRITE-ALL
           GOBACK.
       WRITE-ALL.
           OPEN OUTPUT O-FILE
           MOVE 'N' TO W-EOF
           PERFORM UNTIL W-EOF = 'Y'
               RETURN S-FILE
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END
                       MOVE S-DATA TO W-REC
                       PERFORM BUILD-OUT
                       WRITE O-REC FROM W-OUT
               END-RETURN
           END-PERFORM
           CLOSE O-FILE.
       READ-ALL.
           OPEN INPUT I1-FILE
           MOVE 'N' TO W-EOF
           PERFORM UNTIL W-EOF = 'Y'
               READ I1-FILE INTO W-REC
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END
                       MOVE W-REC TO S-DATA
                       MOVE W-REC(1:11) TO K1-X
                       MOVE W-REC(12:2) TO K2-X
                       MOVE W-REC(14:4) TO K3-X
                       RELEASE S-REC
               END-READ
           END-PERFORM
           CLOSE I1-FILE.
       BUILD-OUT.
           MOVE W-REC(1:11) TO W-OUT(1:11)
           MOVE SPACES TO W-OUT(12:1)
           MOVE W-REC(12:2) TO W-OUT(13:2)
           MOVE SPACES TO W-OUT(15:1)
           MOVE W-REC(14:4) TO W-OUT(16:4)
           MOVE SPACES TO W-OUT(20:1)
           MOVE W-REC(18:11) TO E1-X
           MOVE E1-N TO E1-U
           MOVE E1-U(1:9) TO W-OUT(21:9)
           MOVE '.' TO W-OUT(30:1)
           MOVE E1-U(10:2) TO W-OUT(31:2)
           MOVE SPACES TO W-OUT(33:9).
