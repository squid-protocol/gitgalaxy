      * MQSODM overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's field names for a model queue's
      * descriptor laid over the IBM MQOD version 1 layout
      * (MQOD_LENGTH_1, 168 bytes); DynamicQName starts as z/OS's
      * 'CSQ.*' until the program moves its own. Source: IBM MQ
      * documentation, "MQOD - Object descriptor". Level-estate cases
      * only: register W9, #11412.
           05  MQS-ODM-STRUCID        PIC X(4) VALUE 'OD  '.
           05  MQS-ODM-VERSION        PIC S9(9) BINARY VALUE 1.
           05  MQS-ODM-OBJTYPE        PIC S9(9) BINARY VALUE 1.
           05  MQS-ODM-OBJNAME        PIC X(48) VALUE SPACES.
           05  MQS-ODM-OBJQMGR        PIC X(48) VALUE SPACES.
           05  MQS-ODM-DYNQNAME       PIC X(48) VALUE 'CSQ.*'.
           05  FILLER                 PIC X(12) VALUE SPACES.
