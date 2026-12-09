       CBL CICS('SP,EDF')
       IDENTIFICATION DIVISION.
       PROGRAM-ID. CUSTCALL.
      * A stand-in caller (#9630): no CBSA program LINKs CUSTCTRL, so
      * this one does, with a LENGTH shorter than CUSTCTRL's
      * DFHCOMMAREA, and survives the abend of the LINKed program so
      * the area it handed back can be read.
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-LEN PIC S9(4) COMP VALUE 100.
       LINKAGE SECTION.
       01 DFHCOMMAREA.
          03 CA-BYTES PIC X(259).
       PROCEDURE DIVISION USING DFHCOMMAREA.
       P010.
           EXEC CICS HANDLE ABEND LABEL(P900) END-EXEC.
           EXEC CICS LINK PROGRAM('CUSTCTRL')
                COMMAREA(DFHCOMMAREA)
                LENGTH(WS-LEN)
           END-EXEC.
           EXEC CICS RETURN END-EXEC.
       P900.
           EXEC CICS RETURN END-EXEC.
