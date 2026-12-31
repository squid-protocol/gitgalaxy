package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.report.ReportRun;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBTRN03C: prints the transaction report. */
@Service
public class Cbtrn03cService {

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;

    public Cbtrn03cService(Masters masters, DatasetResolver datasets, CobolFiles files) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm} is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        new BatchStep("CBTRN03C", files, datasets, dds).run(step -> new ReportRun(step, masters).run());
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
