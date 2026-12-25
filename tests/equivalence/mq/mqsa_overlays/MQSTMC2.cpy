      * MQSTMC2 overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSTMC2 field names laid over the IBM
      * MQTMC2 version 2 layout (MQTMC2_LENGTH_2, 732 bytes, all
      * character). Source: IBM MQ documentation, "MQTMC2 - Trigger
      * message (character format)". Level-estate cases only:
      * register W9, #11412.
           05  MQS-TMC-STRUCID        PIC X(4) VALUE 'TMC '.
           05  MQS-TMC-VERSION        PIC X(4) VALUE '   2'.
           05  MQS-TMC-QNAME          PIC X(48) VALUE SPACES.
           05  MQS-TMC-PROCESS        PIC X(48) VALUE SPACES.
           05  MQS-TMC-TRIGDATA       PIC X(64) VALUE SPACES.
           05  MQS-TMC-APPTYPE        PIC X(4) VALUE SPACES.
           05  MQS-TMC-APPLID         PIC X(256) VALUE SPACES.
           05  MQS-TMC-ENVDATA        PIC X(128) VALUE SPACES.
           05  MQS-TMC-USERDATA       PIC X(128) VALUE SPACES.
           05  MQS-TMC-QMGRNAME       PIC X(48) VALUE SPACES.
