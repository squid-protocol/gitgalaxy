      * MQSDLH overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSDLH field names laid over the IBM
      * MQDLH version 1 layout (MQDLH_LENGTH_1, 172 bytes). Source: IBM
      * MQ documentation, "MQDLH - Dead-letter header" (fields, initial
      * values). The estate's own values (Encoding 785, Format MQSTR)
      * are kept. Level-estate cases only: register W9, #11412.
           05  MQS-DLH-STRUCID        PIC X(4) VALUE 'DLH '.
           05  MQS-DLH-VERSION        PIC S9(9) BINARY VALUE 1.
           05  MQS-DLH-REASON         PIC S9(9) BINARY VALUE 0.
           05  MQS-DLH-DESTQ          PIC X(48) VALUE SPACES.
           05  MQS-DLH-DESTQMGR       PIC X(48) VALUE SPACES.
           05  MQS-DLH-ENCODING       PIC S9(9) BINARY VALUE 785.
           05  MQS-DLH-CCSID          PIC S9(9) BINARY VALUE 0.
           05  MQS-DLH-FORMAT         PIC X(8) VALUE 'MQSTR   '.
           05  MQS-DLH-APPLTYPE       PIC S9(9) BINARY VALUE 0.
           05  MQS-DLH-APPLNAME       PIC X(28) VALUE SPACES.
           05  MQS-DLH-PUTDATE        PIC X(8) VALUE SPACES.
           05  MQS-DLH-PUTTIME        PIC X(8) VALUE SPACES.
