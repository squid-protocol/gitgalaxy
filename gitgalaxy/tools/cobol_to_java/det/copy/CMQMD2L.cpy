      * CMQMD2L stand-in (GitGalaxy-written, NOT IBM's member). Linkage
      * layout (no VALUE clauses) of MQMD version 2 (364 bytes). Source:
      * IBM MQ 9.4 documentation, "MQMD - Message descriptor" (W13).
        10 MQMD2.
           15 MQMD2-STRUCID         PIC X(4).
           15 MQMD2-VERSION         PIC S9(9) BINARY.
           15 MQMD2-REPORT          PIC S9(9) BINARY.
           15 MQMD2-MSGTYPE         PIC S9(9) BINARY.
           15 MQMD2-EXPIRY          PIC S9(9) BINARY.
           15 MQMD2-FEEDBACK        PIC S9(9) BINARY.
           15 MQMD2-ENCODING        PIC S9(9) BINARY.
           15 MQMD2-CODEDCHARSETID  PIC S9(9) BINARY.
           15 MQMD2-FORMAT          PIC X(8).
           15 MQMD2-PRIORITY        PIC S9(9) BINARY.
           15 MQMD2-PERSISTENCE     PIC S9(9) BINARY.
           15 MQMD2-MSGID           PIC X(24).
           15 MQMD2-CORRELID        PIC X(24).
           15 MQMD2-BACKOUTCOUNT    PIC S9(9) BINARY.
           15 MQMD2-REPLYTOQ        PIC X(48).
           15 MQMD2-REPLYTOQMGR     PIC X(48).
           15 MQMD2-USERIDENTIFIER  PIC X(12).
           15 MQMD2-ACCOUNTINGTOKEN PIC X(32).
           15 MQMD2-APPLIDENTITYDATA PIC X(32).
           15 MQMD2-PUTAPPLTYPE     PIC S9(9) BINARY.
           15 MQMD2-PUTAPPLNAME     PIC X(28).
           15 MQMD2-PUTDATE         PIC X(8).
           15 MQMD2-PUTTIME         PIC X(8).
           15 MQMD2-APPLORIGINDATA  PIC X(4).
           15 MQMD2-GROUPID         PIC X(24).
           15 MQMD2-MSGSEQNUMBER    PIC S9(9) BINARY.
           15 MQMD2-OFFSET          PIC S9(9) BINARY.
           15 MQMD2-MSGFLAGS        PIC S9(9) BINARY.
           15 MQMD2-ORIGINALLENGTH  PIC S9(9) BINARY.
