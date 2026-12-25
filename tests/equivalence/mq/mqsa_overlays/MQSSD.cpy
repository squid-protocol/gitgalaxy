      * MQSSD overlay: GitGalaxy-written, NOT IBM's member and not the
      * estate's. IBM's version 1 MQSD (312 bytes) under the estate's
      * MQS- names, the topic text after it: ObjectString points at it
      * by offset 312 for the whole 64-byte field (register W9, W18).
           05  MQS-SD-STRUCID         PIC X(4) VALUE 'SD  '.
           05  MQS-SD-VERSION         PIC S9(9) BINARY VALUE 1.
           05  MQS-SD-OPTIONS         PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-OBJECTNAME      PIC X(48) VALUE SPACES.
           05  MQS-SD-ALTUSERID       PIC X(12) VALUE SPACES.
           05  MQS-SD-ALTSECID        PIC X(40) VALUE LOW-VALUES.
           05  MQS-SD-SUBEXPIRY       PIC S9(9) BINARY VALUE -1.
           05  MQS-SD-OS-VSPTR        PIC X(4) VALUE LOW-VALUES.
           05  MQS-SD-OS-VSOFFSET     PIC S9(9) BINARY VALUE 312.
           05  MQS-SD-OS-VSBUFSIZE    PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-OS-VSLENGTH     PIC S9(9) BINARY VALUE 64.
           05  MQS-SD-OS-VSCCSID      PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SN-VSPTR        PIC X(4) VALUE LOW-VALUES.
           05  MQS-SD-SN-VSOFFSET     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SN-VSBUFSIZE    PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SN-VSLENGTH     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SN-VSCCSID      PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SU-VSPTR        PIC X(4) VALUE LOW-VALUES.
           05  MQS-SD-SU-VSOFFSET     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SU-VSBUFSIZE    PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SU-VSLENGTH     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SU-VSCCSID      PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SUBCORRELID     PIC X(24) VALUE LOW-VALUES.
           05  MQS-SD-PUBPRIORITY     PIC S9(9) BINARY VALUE -3.
           05  MQS-SD-PUBACCTTOKEN    PIC X(32) VALUE LOW-VALUES.
           05  MQS-SD-PUBAPPLIDDATA   PIC X(32) VALUE SPACES.
           05  MQS-SD-SS-VSPTR        PIC X(4) VALUE LOW-VALUES.
           05  MQS-SD-SS-VSOFFSET     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SS-VSBUFSIZE    PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SS-VSLENGTH     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SS-VSCCSID      PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-SUBLEVEL        PIC S9(9) BINARY VALUE 1.
           05  MQS-SD-RS-VSPTR        PIC X(4) VALUE LOW-VALUES.
           05  MQS-SD-RS-VSOFFSET     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-RS-VSBUFSIZE    PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-RS-VSLENGTH     PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-RS-VSCCSID      PIC S9(9) BINARY VALUE 0.
           05  MQS-SD-TOPICSTR        PIC X(64) VALUE SPACES.
           05  MQS-SD-SUBNAME         PIC X(48) VALUE SPACES.
