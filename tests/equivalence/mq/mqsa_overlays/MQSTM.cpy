      * MQSTM overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSTM field names laid over the IBM
      * MQTM version 1 layout (MQTM_LENGTH_1, 684 bytes). Source: IBM
      * MQ documentation, "MQTM - Trigger message" (fields, initial
      * values). Level-estate cases only: register W9, #11412.
           05  MQS-TM-STRUCID         PIC X(4) VALUE 'TM  '.
           05  MQS-TM-VERSION         PIC S9(9) BINARY VALUE 1.
           05  MQS-TM-QNAME           PIC X(48) VALUE SPACES.
           05  MQS-TM-PROCESS         PIC X(48) VALUE SPACES.
           05  MQS-TM-TRIGDATA        PIC X(64) VALUE SPACES.
           05  MQS-TM-APPTYPE         PIC S9(9) BINARY VALUE 0.
           05  MQS-TM-APPLID          PIC X(256) VALUE SPACES.
           05  MQS-TM-ENVDATA         PIC X(128) VALUE SPACES.
           05  MQS-TM-USERDATA        PIC X(128) VALUE SPACES.
