      * MQSCNO overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSCNO field names laid over the IBM
      * MQCNO version 2 layout. MQS-CNO-APPNAME has no IBM field in
      * version 2: it stays as a trailing stand-in. Source: IBM MQ
      * documentation, "MQCNO - Connect options". Level-estate cases
      * only: register W9, W12, #11412.
           05  MQS-CNO-STRUCID        PIC X(4) VALUE 'CNO '.
           05  MQS-CNO-VERSION        PIC S9(9) BINARY VALUE 2.
           05  MQS-CNO-OPTIONS        PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC X(4) VALUE LOW-VALUES.
           05  MQS-CNO-APPNAME        PIC X(28) VALUE SPACES.
