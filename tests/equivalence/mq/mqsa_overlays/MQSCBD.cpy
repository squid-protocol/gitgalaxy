      * MQSCBD overlay (GitGalaxy-written, NOT IBM's member). The
      * estate's own MQSCBD (a stand-in the estate wrote, 136 bytes: it
      * is not IBM's MQCBD layout) repeated
      * here so a case whose only copy_dirs is this directory finds it.
      * The model never reads it: MQCB and MQCTL are modelled only as
      * failing calls (register W6). Level-estate cases only: register
      * W9, #11412.
           05  MQS-CBD-OPTIONS            PIC S9(9) COMP VALUE 0.
           05  MQS-CBD-TYPE               PIC S9(9) COMP VALUE 1.
           05  MQS-CBD-NAME               PIC X(128) VALUE 'MQSACB2'.
