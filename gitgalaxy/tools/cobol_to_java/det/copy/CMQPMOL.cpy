      * CMQPMOL stand-in (GitGalaxy-written, NOT IBM's member). Linkage
      * layout (no VALUE clauses) of MQPMO version 1 (128 bytes).
      * Source: IBM MQ 9.4 documentation, "MQPMO - Put-message options".
        10 MQPMO.
           15 MQPMO-STRUCID         PIC X(4).
           15 MQPMO-VERSION         PIC S9(9) BINARY.
           15 MQPMO-OPTIONS         PIC S9(9) BINARY.
           15 MQPMO-TIMEOUT         PIC S9(9) BINARY.
           15 MQPMO-CONTEXT         PIC S9(9) BINARY.
           15 MQPMO-KNOWNDESTCOUNT  PIC S9(9) BINARY.
           15 MQPMO-UNKNOWNDESTCOUNT PIC S9(9) BINARY.
           15 MQPMO-INVALIDDESTCOUNT PIC S9(9) BINARY.
           15 MQPMO-RESOLVEDQNAME   PIC X(48).
           15 MQPMO-RESOLVEDQMGRNAME PIC X(48).
