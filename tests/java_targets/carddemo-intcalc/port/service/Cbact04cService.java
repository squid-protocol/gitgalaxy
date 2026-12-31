package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batch.MainframeClock;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.interest.InterestRun;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBACT04C: charges the month's interest. */
@Service
public class Cbact04cService {

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;
    private final MainframeClock clock;

    public Cbact04cService(Masters masters, DatasetResolver datasets, CobolFiles files, MainframeClock clock) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
        this.clock = clock;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm}: the run date, which starts the id of every charge. */
    public int runBatch(List<Dd> dds, String parm) {
        BatchStep step = new BatchStep("CBACT04C", files, datasets, dds);
        String runDate = parm == null ? "" : parm;
        step.run(started -> new InterestRun(started, masters, clock, runDate).run());
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
