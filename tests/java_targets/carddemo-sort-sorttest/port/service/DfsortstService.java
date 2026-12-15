package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.transaction.TransactionSort;
import com.gitgalaxy.modernized.transaction.TransactionSort.Transaction;
import java.util.ArrayList;
import java.util.List;
import org.springframework.stereotype.Service;

/**
 * CardDemo job SORTTEST, step STEP05R (a DFSORT step, lowered to the COBOL program DFSORTST): reads SORTIN, keeps
 * the transactions processed on 2022-06-02, and writes them to SORTOUT in card-number order. The rules are
 * {@link TransactionSort}'s; this class is the step: the input procedure (READ-ALL), the sort and the output
 * procedure (WRITE-ALL) as three plain methods.
 *
 * <p>The det port opens and closes each file without looking at the status of OPEN and CLOSE, and stops (a Hole)
 * on any READ or WRITE status other than success or end of file. This target keeps both behaviours.
 *
 * <p>Target design (proto/java-like, tests/java_targets/carddemo-sort-sorttest): written by hand from the COBOL and
 * proved against the same equivalence case as the rule-based port.
 */
@Service
public class DfsortstService {

    private final DatasetResolver datasets;
    private final CobolFiles files;
    private final TransactionSort rules = new TransactionSort();

    public DfsortstService(DatasetResolver datasets, CobolFiles files) {
        this.datasets = datasets;
        this.files = files;
    }

    /** The step: RETURN-CODE 0. `parm` is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        SortFiles io = new SortFiles(files, datasets, dds);
        SortRecords records = new SortRecords(CobolRecords.charset());
        List<Transaction> kept = readAll(io, records);
        writeAll(io, rules.sorted(kept));
        return 0;
    }

    /** INPUT PROCEDURE READ-ALL: release every record the INCLUDE keeps. */
    private List<Transaction> readAll(SortFiles io, SortRecords records) {
        io.openInput();
        List<Transaction> kept = new ArrayList<>();
        for (SortFiles.Read read = io.next(); !read.status().equals("10"); read = io.next()) {
            if (!read.status().startsWith("0")) {
                throw new IllegalStateException("READ I1-FILE: FILE STATUS " + read.status()
                        + " with no FILE STATUS, handling phrase or declarative: IBM abends (not modelled)");
            }
            if (rules.includes(records.processDate(read.record()))) {
                kept.add(records.transaction(read.record()));
            }
        }
        io.closeInput();
        return kept;
    }

    /** OUTPUT PROCEDURE WRITE-ALL: return the records in key order and write each. */
    private void writeAll(SortFiles io, List<Transaction> sorted) {
        io.openOutput();
        for (Transaction t : sorted) {
            String status = io.write(t.record());
            if (!status.startsWith("0")) {
                throw new IllegalStateException("WRITE O-FILE: FILE STATUS " + status
                        + " with no FILE STATUS, handling phrase or declarative: IBM abends (not modelled)");
            }
        }
        io.closeOutput();
    }
}
