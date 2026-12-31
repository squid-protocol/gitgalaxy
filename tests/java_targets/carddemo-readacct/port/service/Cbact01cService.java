package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.accountextract.AccountExtract;
import com.gitgalaxy.modernized.accountextract.ExtractRecords;
import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.Masters;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBACT01C: lists the account file and writes three extracts of it. */
@Service
public class Cbact01cService {

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;

    public Cbact01cService(Masters masters, DatasetResolver datasets, CobolFiles files) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
    }

    /** The step's RETURN-CODE, or a CobolAbend. {@code parm} is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        new BatchStep("CBACT01C", files, datasets, dds).run(step -> new AccountExtract(step,
                step.sequential("OUTFILE", ExtractRecords.SNAPSHOT),
                step.sequential("ARRYFILE", ExtractRecords.BALANCE_TABLE),
                step.variable("VBRCFILE", ExtractRecords.SHORTEST_ROW, ExtractRecords.LONGEST_ROW))
                .run(step.keyedInOrder("ACCTFILE", masters.accounts)));
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
