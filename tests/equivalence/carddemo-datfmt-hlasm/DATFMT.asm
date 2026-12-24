DATFMT   CSECT
         USING DATFMT,R15
         STM   R14,R12,12(R13)
         LA    R12,SAVE
         ST    R13,SAVE+4
         ST    R12,8(,R13)
         DROP  R15
         LR    R13,R12
         LR    R12,R15
         USING DATFMT,R12
         L     R2,0(R1)
         USING COREC,R2
         CLI   COINTYPE,C'1'
         BE    VALIDIN1
         CLI   COINTYPE,C'2'
         BE    VALIDIN2
         B     GOTOERR
VALIDIN1 EQU   *
         CLC   COINPDT+4(1),=C'-'
         BE    GOTOERR
         CLI   COOUTYPE,C'2'
         BE    GOTOERR
         MVC   COOUTDT(4),COINPDT
         MVI   COOUTDT+4,C'-'
         MVC   COOUTDT+5(2),COINPDT+4
         MVI   COOUTDT+7,C'-'
         MVC   COOUTDT+8(2),COINPDT+6
         SR    R15,R15
         B     EXITL
VALIDIN2 EQU   *
         CLI   COOUTYPE,C'1'
         BE    GOTOERR
         MVC   COOUTDT(4),COINPDT
         MVC   COOUTDT+4(2),COINPDT+5
         MVC   COOUTDT+6(2),COINPDT+8
         SR    R15,R15
         B     EXITL
GOTOERR  EQU   *
         MVC   COERMSG(13),=C'INVALID INPUT'
         LA    R15,8
EXITL    EQU   *
         L     R13,SAVE+4
         LM    R14,R12,12(R13)
         BR    R14
SAVE     DS    18F
         COPY  COCDATFT
R0       EQU   0
R1       EQU   1
R2       EQU   2
R12      EQU   12
R13      EQU   13
R14      EQU   14
R15      EQU   15
         END
