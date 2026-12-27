       IDENTIFICATION DIVISION.
       PROGRAM-ID. IEBGENER.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT I1-FILE ASSIGN TO SYSUT1.
           SELECT O-FILE ASSIGN TO SYSUT2.
           SELECT S-FILE ASSIGN TO SORTWK01.
       DATA DIVISION.
       FILE SECTION.
       FD  I1-FILE.
       01  I1-REC PIC X(80).
       FD  O-FILE.
       01  O-REC PIC X(80).
       SD  S-FILE.
       01  S-REC PIC X(80).
       WORKING-STORAGE SECTION.
       01  W-EOF PIC X.
       01  W-REC PIC X(80).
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
                   NOT AT END
                       WRITE O-REC FROM W-REC
               END-READ
           END-PERFORM
           CLOSE I1-FILE.
