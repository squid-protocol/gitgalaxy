      * MQSCBDF overlay (GitGalaxy-written, NOT IBM's member). The
      * estate's own MQSCBDF (a stand-in the estate wrote, not IBM's
      * MQCBD layout) with one change: it declares FUNCTION-POINTER,
      * which GnuCOBOL does not compile, so this says PROCEDURE-POINTER.
      * The model never reads the descriptor: MQSACBF's MQCB is a
      * failing call (register W6). Level-estate cases only: register
      * W9, #11412.
           05  MQS-CBDF-OPTIONS           PIC S9(9) COMP VALUE 0.
           05  MQS-CBDF-TYPE              PIC S9(9) COMP VALUE 1.
           05  MQS-CBDF-FUNCTION          PROCEDURE-POINTER.
           05  MQS-CBDF-NAME              PIC X(128) VALUE SPACES.
