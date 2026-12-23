      * CMQCBDV stand-in (GitGalaxy-written, NOT IBM's member). The
      * MQCBD callback descriptor, version 1 (156 bytes on 31-bit
      * z/OS; 4-byte pointer slots). Source: IBM MQ 9.4 documentation,
      * "MQCBD - Callback descriptor". MQCB / MQCTL registration and
      * control are modelled; delivery is refused (W6, W17).
        10 MQCBD.
           15 MQCBD-STRUCID         PIC X(4) VALUE 'CBD '.
           15 MQCBD-VERSION         PIC S9(9) BINARY VALUE 1.
           15 MQCBD-CALLBACKTYPE    PIC S9(9) BINARY VALUE 1.
           15 MQCBD-OPTIONS         PIC S9(9) BINARY VALUE 0.
           15 MQCBD-CALLBACKAREA    PIC X(4) VALUE LOW-VALUES.
           15 MQCBD-CALLBACKFUNC    PIC X(4) VALUE LOW-VALUES.
           15 MQCBD-CALLBACKNAME    PIC X(128) VALUE SPACES.
           15 MQCBD-MAXMSGLENGTH    PIC S9(9) BINARY VALUE -1.
