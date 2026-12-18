      * MQSMD overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSMD field names laid over the IBM
      * MQMD version 1 layout (MQMD_LENGTH_1, 324 bytes) so the MQ
      * model GitGalaxy runs can read it. Source: IBM MQ documentation,
      * "MQMD - Message descriptor" (fields, initial values). The
      * estate's own values (MsgType, Format, Persistence) are kept.
      * Level-estate cases only: register W9, #11412.
           05  MQS-STRUCID            PIC X(4) VALUE 'MD  '.
           05  MQS-VERSION            PIC S9(9) BINARY VALUE 1.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  MQS-MSGTYPE            PIC S9(9) BINARY VALUE 8.
           05  FILLER                 PIC S9(9) BINARY VALUE -1.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 785.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  MQS-FORMAT             PIC X(8) VALUE 'MQSTR   '.
           05  FILLER                 PIC S9(9) BINARY VALUE -1.
           05  MQS-PERSIST            PIC S9(9) BINARY VALUE 1.
           05  MQS-MSGID              PIC X(24) VALUE LOW-VALUES.
           05  MQS-CORRELID           PIC X(24) VALUE LOW-VALUES.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  MQS-REPLYQ             PIC X(48) VALUE SPACES.
           05  FILLER                 PIC X(48) VALUE SPACES.
           05  FILLER                 PIC X(12) VALUE SPACES.
           05  FILLER                 PIC X(32) VALUE LOW-VALUES.
           05  FILLER                 PIC X(32) VALUE SPACES.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC X(28) VALUE SPACES.
           05  FILLER                 PIC X(8) VALUE SPACES.
           05  FILLER                 PIC X(8) VALUE SPACES.
           05  FILLER                 PIC X(4) VALUE SPACES.
