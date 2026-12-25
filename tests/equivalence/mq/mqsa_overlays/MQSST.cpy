      * MQSST overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's field names for the status structure
      * of MQSTAT laid over the IBM MQSTS version 1 layout (224
      * bytes). Source: IBM MQ documentation, "MQSTS - Status
      * reporting structure". Level-estate cases only: register W9,
      * #11407.
           05  MQS-ST-STRUCID         PIC X(4) VALUE 'STAT'.
           05  MQS-ST-VERSION         PIC S9(9) BINARY VALUE 1.
           05  MQS-ST-COMPCODE        PIC S9(9) BINARY VALUE 0.
           05  MQS-ST-REASON          PIC S9(9) BINARY VALUE 0.
           05  MQS-ST-PUTOK           PIC S9(9) BINARY VALUE 0.
           05  MQS-ST-PUTWARN         PIC S9(9) BINARY VALUE 0.
           05  MQS-ST-PUTFAIL         PIC S9(9) BINARY VALUE 0.
           05  MQS-ST-OBJTYPE         PIC S9(9) BINARY VALUE 1.
           05  MQS-ST-OBJNAME         PIC X(48) VALUE SPACES.
           05  MQS-ST-OBJQMGR         PIC X(48) VALUE SPACES.
           05  MQS-ST-RESOBJ          PIC X(48) VALUE SPACES.
           05  MQS-ST-RESQMGR         PIC X(48) VALUE SPACES.
