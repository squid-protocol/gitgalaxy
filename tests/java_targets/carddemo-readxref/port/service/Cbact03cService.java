package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.MasterListing;
import com.gitgalaxy.modernized.batchjob.Masters;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBACT03C: lists the card cross-reference file. */
@Service
public class Cbact03cService {

    // The COBOL prints a record when it is read and again in its main loop.
    private static final MasterListing LISTING =
            new MasterListing("ERROR OPENING XREFFILE", "ERROR READING XREFFILE", "ERROR CLOSING XREFFILE", 2);

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;

    public Cbact03cService(Masters masters, DatasetResolver datasets, CobolFiles files) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm} is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        new BatchStep("CBACT03C", files, datasets, dds)
                .run(step -> LISTING.print(step, step.keyedInOrder("XREFFILE", masters.crossReferences)));
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
