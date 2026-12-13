      * CMQCNOV stand-in (GitGalaxy-written, NOT IBM's member). The
      * MQCNO connect options structure, version 1 only
      * (MQCNO_LENGTH_1, 12 bytes). Source: IBM MQ 9.4 documentation,
      * "MQCNO - Connect options" (fields, initial values). See
      * register W12.
        10 MQCNO.
           15 MQCNO-STRUCID         PIC X(4) VALUE 'CNO '.
           15 MQCNO-VERSION         PIC S9(9) BINARY VALUE 1.
           15 MQCNO-OPTIONS         PIC S9(9) BINARY VALUE 0.
