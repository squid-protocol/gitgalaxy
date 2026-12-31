package com.gitgalaxy.modernized.reportrequest;

import java.util.List;

/** The batch job that prints the transactions of a period: the JCL, line by line, ending with the reader's own mark. */
final class ReportJob {

    private static final String JCL = """
            //TRNRPT00 JOB 'TRAN REPORT',CLASS=A,MSGCLASS=0,
            // NOTIFY=&SYSUID
            //*
            //JOBLIB JCLLIB ORDER=('AWS.M2.CARDDEMO.PROC')
            //*
            //STEP10 EXEC PROC=TRANREPT
            //*
            //STEP05R.SYMNAMES DD *
            TRAN-CARD-NUM,263,16,ZD
            TRAN-PROC-DT,305,10,CH
            PARM-START-DATE,C'%1$s'
            PARM-END-DATE,C'%2$s'
            /*
            //STEP10R.DATEPARM DD *
            %1$s %2$s
            /*
            /*EOF
            """;

    private ReportJob() {
    }

    /** The job for the period from {@code start} to {@code end}, both as {@code YYYY-MM-DD}. */
    static List<String> lines(String start, String end) {
        return JCL.formatted(start, end).lines().toList();
    }
}
