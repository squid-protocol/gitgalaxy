      * MQSSRO overlay: GitGalaxy-written, NOT IBM's member and not the
      * estate's. IBM's version 1 MQSRO (16 bytes) under the estate's
      * MQS- names (register W9, W18).
           05  MQS-SRO-STRUCID        PIC X(4) VALUE 'SRO '.
           05  MQS-SRO-VERSION        PIC S9(9) BINARY VALUE 1.
           05  MQS-SRO-OPTIONS        PIC S9(9) BINARY VALUE 0.
           05  MQS-SRO-NUMPUBS        PIC S9(9) BINARY VALUE 0.
