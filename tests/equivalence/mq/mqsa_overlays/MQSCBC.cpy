      * MQSCBC overlay (GitGalaxy-written, NOT IBM's member). The
      * estate's own MQSCBC (a stand-in the estate wrote, 16 bytes: it
      * is not IBM's MQCBC layout) repeated here so a case whose only
      * copy_dirs is this directory finds it. The model never reads it:
      * the callback context is data the queue manager hands a consumer.
      * Level-estate cases only: register W9, #11412.
           05  MQS-CBC-CALLTYPE       PIC S9(9) COMP VALUE 0.
           05  MQS-CBC-COMPCODE       PIC S9(9) COMP VALUE 0.
           05  MQS-CBC-REASON         PIC S9(9) COMP VALUE 0.
           05  MQS-CBC-DATALENGTH     PIC S9(9) COMP VALUE 0.
