      * CMQODL stand-in (GitGalaxy-written, NOT IBM's member). Linkage
      * layout (no VALUE clauses) of MQOD version 1 (168 bytes). Source:
      * IBM MQ 9.4 documentation, "MQOD - Object descriptor" (W13).
        10 MQOD.
           15 MQOD-STRUCID          PIC X(4).
           15 MQOD-VERSION          PIC S9(9) BINARY.
           15 MQOD-OBJECTTYPE       PIC S9(9) BINARY.
           15 MQOD-OBJECTNAME       PIC X(48).
           15 MQOD-OBJECTQMGRNAME   PIC X(48).
           15 MQOD-DYNAMICQNAME     PIC X(48).
           15 MQOD-ALTERNATEUSERID  PIC X(12).
