      * MQSCTLO overlay (GitGalaxy-written, NOT IBM's member). The
      * estate's own MQSCTLO (a stand-in the estate wrote, 4 bytes: it
      * is not IBM's MQCTLO layout) repeated
      * here so a case whose only copy_dirs is this directory finds it.
      * The model never reads it: MQCB and MQCTL are modelled only as
      * failing calls (register W6). Level-estate cases only: register
      * W9, #11412.
           05  MQS-CTLO-OPTIONS           PIC S9(9) COMP VALUE 0.
