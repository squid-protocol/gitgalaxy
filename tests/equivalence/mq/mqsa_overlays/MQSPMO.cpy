      * MQSPMO overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSPMO field names laid over the IBM
      * MQPMO version 1 layout (MQPMO_LENGTH_1, 128 bytes). Source:
      * IBM MQ documentation, "MQPMO - Put-message options".
      * Level-estate cases only: register W9, #11412.
           05  MQS-PMO-STRUCID        PIC X(4) VALUE 'PMO '.
           05  MQS-PMO-VERSION        PIC S9(9) BINARY VALUE 1.
           05  MQS-PMO-OPTIONS        PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE -1.
           05  MQS-PMO-CONTEXT        PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC X(48) VALUE SPACES.
           05  FILLER                 PIC X(48) VALUE SPACES.
