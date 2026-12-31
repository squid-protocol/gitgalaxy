package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.dto.contract.Cbstm03bLkM03bArea;
import com.gitgalaxy.modernized.statementfiles.FileRequests;
import com.gitgalaxy.modernized.statementfiles.StatementFiles;

import java.util.List;

import org.springframework.stereotype.Service;

/** CBSTM03B: the subprogram that opens, reads and closes the statement job's files for its caller. */
@Service
public class Cbstm03bService {

    private final Masters masters;
    private final DatasetResolver datasets;
    private final CobolFiles files;
    private FileRequests requests;
    private byte[] callerBytes;

    public Cbstm03bService(Masters masters, DatasetResolver datasets, CobolFiles files) {
        this.masters = masters;
        this.datasets = datasets;
        this.files = files;
        this.requests = newRun();
    }

    private FileRequests newRun() {
        return new FileRequests(new StatementFiles(new BatchStep("CBSTM03B", files, datasets, List.of()), masters));
    }

    /** The next call's request block as the caller's own bytes: they are read, and the answer is written into them too. */
    public void withCallAreas(byte[]... areas) {
        callerBytes = areas == null ? null : areas[0];
    }

    /** Carries out the request in {@code area} and puts the file status, and the record read, into it. */
    public int handleCall(Cbstm03bLkM03bArea area) {
        byte[] bytes = callerBytes;
        callerBytes = null;
        if (bytes != null) {
            RequestBlock.read(bytes, area);
        }
        requests.answer(RequestBlock.request(area)).ifPresent(answer -> {
            RequestBlock.put(answer, area);
            if (bytes != null) {
                RequestBlock.write(area, bytes);
            }
        });
        return 0;
    }

    /** Run without a caller there is no request, so nothing happens. */
    public int runBatch(List<Dd> dds, String parm) {
        requests = newRun();
        return 0;
    }

    public int runProgram() {
        return runBatch(List.of(), "");
    }
}
