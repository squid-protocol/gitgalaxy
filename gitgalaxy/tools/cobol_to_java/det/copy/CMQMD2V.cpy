      * CMQMD2V stand-in (GitGalaxy-written, NOT IBM's member). The
      * MQMD message descriptor, version 2 (MQMD_LENGTH_2, 364 bytes),
      * with z/OS initial values (Encoding MQENC_NATIVE = 785). Source:
      * IBM MQ 9.4 documentation, "MQMD - Message descriptor". Grouping
      * and segmentation options stay refused (register W12).
        10 MQMD2.
           15 MQMD2-STRUCID         PIC X(4) VALUE 'MD  '.
           15 MQMD2-VERSION         PIC S9(9) BINARY VALUE 2.
           15 MQMD2-REPORT          PIC S9(9) BINARY VALUE 0.
           15 MQMD2-MSGTYPE         PIC S9(9) BINARY VALUE 8.
           15 MQMD2-EXPIRY          PIC S9(9) BINARY VALUE -1.
           15 MQMD2-FEEDBACK        PIC S9(9) BINARY VALUE 0.
           15 MQMD2-ENCODING        PIC S9(9) BINARY VALUE 785.
           15 MQMD2-CODEDCHARSETID  PIC S9(9) BINARY VALUE 0.
           15 MQMD2-FORMAT          PIC X(8) VALUE SPACES.
           15 MQMD2-PRIORITY        PIC S9(9) BINARY VALUE -1.
           15 MQMD2-PERSISTENCE     PIC S9(9) BINARY VALUE 2.
           15 MQMD2-MSGID           PIC X(24) VALUE LOW-VALUES.
           15 MQMD2-CORRELID        PIC X(24) VALUE LOW-VALUES.
           15 MQMD2-BACKOUTCOUNT    PIC S9(9) BINARY VALUE 0.
           15 MQMD2-REPLYTOQ        PIC X(48) VALUE SPACES.
           15 MQMD2-REPLYTOQMGR     PIC X(48) VALUE SPACES.
           15 MQMD2-USERIDENTIFIER  PIC X(12) VALUE SPACES.
           15 MQMD2-ACCOUNTINGTOKEN PIC X(32) VALUE LOW-VALUES.
           15 MQMD2-APPLIDENTITYDATA PIC X(32) VALUE SPACES.
           15 MQMD2-PUTAPPLTYPE     PIC S9(9) BINARY VALUE 0.
           15 MQMD2-PUTAPPLNAME     PIC X(28) VALUE SPACES.
           15 MQMD2-PUTDATE         PIC X(8) VALUE SPACES.
           15 MQMD2-PUTTIME         PIC X(8) VALUE SPACES.
           15 MQMD2-APPLORIGINDATA  PIC X(4) VALUE SPACES.
           15 MQMD2-GROUPID         PIC X(24) VALUE LOW-VALUES.
           15 MQMD2-MSGSEQNUMBER    PIC S9(9) BINARY VALUE 1.
           15 MQMD2-OFFSET          PIC S9(9) BINARY VALUE 0.
           15 MQMD2-MSGFLAGS        PIC S9(9) BINARY VALUE 0.
           15 MQMD2-ORIGINALLENGTH  PIC S9(9) BINARY VALUE -1.
