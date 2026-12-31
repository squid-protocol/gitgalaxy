package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batch.MainframeClock;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.posting.DailyPosting;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBTRN02C: posts the day's transactions. */
@Service
public class Cbtrn02cService {

    private static final int SOME_REJECTED = 4;

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;
    private final MainframeClock clock;

    public Cbtrn02cService(Masters masters, DatasetResolver datasets, CobolFiles files, MainframeClock clock) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
        this.clock = clock;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm} is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        BatchStep step = new BatchStep("CBTRN02C", files, datasets, dds);
        DailyPosting posting = new DailyPosting(step, masters, clock);
        step.run(started -> posting.run());
        return posting.hasRejects() ? SOME_REJECTED : 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
