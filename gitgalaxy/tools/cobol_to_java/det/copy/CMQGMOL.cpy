      * CMQGMOL stand-in (GitGalaxy-written, NOT IBM's member). Linkage
      * layout (no VALUE clauses) of MQGMO version 1 (72 bytes). Source:
      * IBM MQ 9.4 documentation, "MQGMO - Get-message options" (W13).
        10 MQGMO.
           15 MQGMO-STRUCID         PIC X(4).
           15 MQGMO-VERSION         PIC S9(9) BINARY.
           15 MQGMO-OPTIONS         PIC S9(9) BINARY.
           15 MQGMO-WAITINTERVAL    PIC S9(9) BINARY.
           15 MQGMO-SIGNAL1         PIC S9(9) BINARY.
           15 MQGMO-SIGNAL2         PIC S9(9) BINARY.
           15 MQGMO-RESOLVEDQNAME   PIC X(48).
