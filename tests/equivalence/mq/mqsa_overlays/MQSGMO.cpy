      * MQSGMO overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSGMO field names laid over the IBM
      * MQGMO version 1 layout (MQGMO_LENGTH_1, 72 bytes). Source: IBM
      * MQ documentation, "MQGMO - Get-message options". MQS-GMO-MATCH
      * has no field in version 1 (MatchOptions is version 2); it sits
      * past the 72-byte structure the model reads, so it is inert
      * (MQSAGET never sets it). Level-estate cases only: register W9,
      * #11412.
           05  MQS-GMO-STRUCID        PIC X(4) VALUE 'GMO '.
           05  MQS-GMO-VERSION        PIC S9(9) BINARY VALUE 1.
           05  MQS-GMO-OPTIONS        PIC S9(9) BINARY VALUE 0.
           05  MQS-GMO-WAITINT        PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC X(48) VALUE SPACES.
           05  MQS-GMO-MATCH          PIC S9(9) BINARY VALUE 0.
