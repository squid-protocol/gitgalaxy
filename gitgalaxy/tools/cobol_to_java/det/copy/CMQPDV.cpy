      * CMQPDV stand-in (GitGalaxy-written, NOT IBM's member). The MQPD
      * property descriptor, version 1 (MQPD_LENGTH_1, 24 bytes).
      * Source: IBM MQ 9.4 documentation, "MQPD - Property descriptor".
      * Message-handle verbs stay refused by name (register W6, W12).
        10 MQPD.
           15 MQPD-STRUCID          PIC X(4) VALUE 'PD  '.
           15 MQPD-VERSION          PIC S9(9) BINARY VALUE 1.
           15 MQPD-OPTIONS          PIC S9(9) BINARY VALUE 0.
           15 MQPD-SUPPORT          PIC S9(9) BINARY VALUE 1.
           15 MQPD-CONTEXT          PIC S9(9) BINARY VALUE 0.
           15 MQPD-COPYOPTIONS      PIC S9(9) BINARY VALUE 22.
