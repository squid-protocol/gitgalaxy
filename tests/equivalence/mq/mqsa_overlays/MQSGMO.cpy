      * MQSGMO overlay (GitGalaxy-written, NOT IBM's member, NOT the
      * estate's). The estate's MQSGMO field names laid over the IBM
      * MQGMO version 2 layout (MQGMO_LENGTH_2, 80 bytes), Version 2
      * as the estate's own member declares it. Source: IBM MQ
      * documentation, "MQGMO - Get-message options". MatchOptions
      * starts at MQMO_NONE; GroupStatus, SegmentStatus and
      * Segmentation (bytes 76-78) are set by the get. Level-estate
      * cases only: register W9, W16, #11412.
           05  MQS-GMO-STRUCID        PIC X(4) VALUE 'GMO '.
           05  MQS-GMO-VERSION        PIC S9(9) BINARY VALUE 2.
           05  MQS-GMO-OPTIONS        PIC S9(9) BINARY VALUE 0.
           05  MQS-GMO-WAITINT        PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC S9(9) BINARY VALUE 0.
           05  FILLER                 PIC X(48) VALUE SPACES.
           05  MQS-GMO-MATCH          PIC S9(9) BINARY VALUE 0.
           05  MQS-GMO-GROUPSTATUS    PIC X(1) VALUE ' '.
           05  MQS-GMO-SEGSTATUS      PIC X(1) VALUE ' '.
           05  MQS-GMO-SEGMENTATION   PIC X(1) VALUE ' '.
           05  FILLER                 PIC X(1) VALUE ' '.
