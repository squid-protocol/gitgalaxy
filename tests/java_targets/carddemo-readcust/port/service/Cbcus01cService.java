package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.MasterListing;
import com.gitgalaxy.modernized.batchjob.Masters;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBCUS01C: lists the customer file. */
@Service
public class Cbcus01cService {

    // The COBOL prints a record when it is read and again in its main loop.
    private static final MasterListing LISTING =
            new MasterListing("ERROR OPENING CUSTFILE", "ERROR READING CUSTOMER FILE", "ERROR CLOSING CUSTOMER FILE", 2);

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;

    public Cbcus01cService(Masters masters, DatasetResolver datasets, CobolFiles files) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm} is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        new BatchStep("CBCUS01C", files, datasets, dds)
                .run(step -> LISTING.print(step, step.keyedInOrder("CUSTFILE", masters.customers)));
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
