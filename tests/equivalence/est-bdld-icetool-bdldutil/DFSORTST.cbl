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
           SELECT I1-FILE ASSIGN TO INDD.
           SELECT O-FILE ASSIGN TO OUTDD.
           SELECT S-FILE ASSIGN TO SORTWK01.
       DATA DIVISION.
       FILE SECTION.
       FD  I1-FILE.
       01  I1-REC PIC X(40).
       FD  O-FILE.
       01  O-REC PIC X(40).
       SD  S-FILE.
       01  S-REC PIC X(40).
       WORKING-STORAGE SECTION.
       01  W-EOF PIC X.
       01  W-REC PIC X(40).
       01  C1-R REDEFINES W-REC.
           05 FILLER PIC X(34).
           05 C1 PIC X(1).
       PROCEDURE DIVISION.
       MAIN-PARA.
           OPEN OUTPUT O-FILE
           PERFORM READ-ALL
           CLOSE O-FILE
           GOBACK.
       READ-ALL.
           OPEN INPUT I1-FILE
           MOVE 'N' TO W-EOF
           PERFORM UNTIL W-EOF = 'Y'
               READ I1-FILE INTO W-REC
                   AT END MOVE 'Y' TO W-EOF
                   NOT AT END IF NOT (C1 = 'X')
                       WRITE O-REC FROM W-REC
                   END-IF
               END-READ
           END-PERFORM
           CLOSE I1-FILE.
