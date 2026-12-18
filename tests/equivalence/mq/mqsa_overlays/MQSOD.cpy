      * MQSOD overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSOD field names laid over the IBM
      * MQOD version 1 layout (MQOD_LENGTH_1, 168 bytes). Source: IBM
      * MQ documentation, "MQOD - Object descriptor". Level-estate
      * cases only: register W9, #11412.
           05  MQS-OD-STRUCID         PIC X(4) VALUE 'OD  '.
           05  MQS-OD-VERSION         PIC S9(9) BINARY VALUE 1.
           05  MQS-OBJTYPE            PIC S9(9) BINARY VALUE 1.
           05  MQS-OBJNAME            PIC X(48) VALUE SPACES.
           05  MQS-OBJQMGR            PIC X(48) VALUE SPACES.
           05  FILLER                 PIC X(48) VALUE 'CSQ.*'.
           05  FILLER                 PIC X(12) VALUE SPACES.
