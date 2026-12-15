      * CMQSTSV stand-in (GitGalaxy-written, NOT IBM's member). The
      * MQSTS status reporting structure, version 1 (MQSTS_LENGTH_1,
      * 224 bytes). Source: IBM MQ 9.4 documentation, "MQSTS - Status
      * information". MQSTAT stays refused by name (register W6, W12).
        10 MQSTS.
           15 MQSTS-STRUCID         PIC X(4) VALUE 'STAT'.
           15 MQSTS-VERSION         PIC S9(9) BINARY VALUE 1.
           15 MQSTS-COMPCODE        PIC S9(9) BINARY VALUE 0.
           15 MQSTS-REASON          PIC S9(9) BINARY VALUE 0.
           15 MQSTS-PUTSUCCESSCOUNT PIC S9(9) BINARY VALUE 0.
           15 MQSTS-PUTWARNINGCOUNT PIC S9(9) BINARY VALUE 0.
           15 MQSTS-PUTFAILURECOUNT PIC S9(9) BINARY VALUE 0.
           15 MQSTS-OBJECTTYPE      PIC S9(9) BINARY VALUE 1.
           15 MQSTS-OBJECTNAME      PIC X(48) VALUE SPACES.
           15 MQSTS-OBJECTQMGRNAME  PIC X(48) VALUE SPACES.
           15 MQSTS-RESOLVEDOBJNAME PIC X(48) VALUE SPACES.
           15 MQSTS-RESOLVEDQMGR    PIC X(48) VALUE SPACES.
