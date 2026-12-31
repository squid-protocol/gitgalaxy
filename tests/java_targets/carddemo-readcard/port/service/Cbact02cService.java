package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.MasterListing;
import com.gitgalaxy.modernized.batchjob.Masters;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBACT02C: lists the card file. */
@Service
public class Cbact02cService {

    private static final MasterListing LISTING =
            new MasterListing("ERROR OPENING CARDFILE", "ERROR READING CARDFILE", "ERROR CLOSING CARDFILE", 1);

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;

    public Cbact02cService(Masters masters, DatasetResolver datasets, CobolFiles files) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm} is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        new BatchStep("CBACT02C", files, datasets, dds)
                .run(step -> LISTING.print(step, step.keyedInOrder("CARDFILE", masters.cards)));
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
