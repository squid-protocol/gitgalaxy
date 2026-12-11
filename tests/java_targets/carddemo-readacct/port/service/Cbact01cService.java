package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.account.Account;
import com.gitgalaxy.modernized.account.AccountExtract;
import com.gitgalaxy.modernized.batch.CobolAbend;
import com.gitgalaxy.modernized.batch.CobolFiles;
import com.gitgalaxy.modernized.batch.DatasetResolver;
import com.gitgalaxy.modernized.batch.Dd;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.repository.vsam.AccountRecordRepository;
import java.nio.charset.Charset;
import java.util.List;
import org.springframework.stereotype.Service;

/**
 * CardDemo job READACCT, step STEP05 (CBACT01C): lists every account of the master in key order and writes three
 * extracts of it -- a snapshot per account (OUTFILE), a balance table (ARRYFILE) and two variable-length rows
 * (VBRCFILE). The rules are account.AccountExtract's; this class is the step. Any file error other than the end
 * of the master is reported and ends the step with user abend 999.
 *
 * <p>Target design (proto/java-like, tests/java_targets/carddemo-readacct): written by hand from the COBOL and
 * proved against the same equivalence case as the rule-based port.
 */
@Service
public class Cbact01cService {

    static final int ABEND_CODE = 999;

    private final AccountRecordRepository accounts;
    private final DatasetResolver datasets;
    private final CobolFiles files;

    public Cbact01cService(AccountRecordRepository accounts, DatasetResolver datasets, CobolFiles files) {
        this.accounts = accounts;
        this.datasets = datasets;
        this.files = files;
    }

    /** The step: RETURN-CODE 0, or a CobolAbend. `parm` is not used. */
    public int runBatch(List<Dd> dds, String parm) {
        Charset cs = CobolRecords.charset();
        ReadacctListing listing = new ReadacctListing(cs);
        ReadacctRecords records = new ReadacctRecords(cs);
        listing.line("START OF EXECUTION OF PROGRAM CBACT01C");
        try (ReadacctFiles io = new ReadacctFiles(files, datasets, dds, accounts, cs)) {
            opened(io.openAccounts(), "ERROR OPENING ACCTFILE", false, listing);
            opened(io.openSnapshots(), "ERROR OPENING OUTFILE", true, listing);
            opened(io.openBalances(), "ERROR OPENING ARRAYFILE", true, listing);
            opened(io.openRows(), "ERROR OPENING VBRC FILE", true, listing);

            AccountExtract extract = new AccountExtract();
            for (ReadacctFiles.Read read = io.nextAccount(); !read.status().equals("10"); read = io.nextAccount()) {
                if (!read.status().equals("00")) {
                    throw abend("ERROR READING ACCOUNT FILE", read.status(), listing);
                }
                Account account = records.account(read.record());
                listing.account(account);
                AccountExtract.Rows rows = extract.extract(account);
                written(io.writeSnapshot(records.snapshot(rows.snapshot())), listing);
                written(io.writeBalances(records.balances(rows.balances())), listing);
                byte[] statusRow = records.statusRow(rows.statusRow());
                byte[] balanceRow = records.balanceRow(rows.balanceRow());
                listing.rows(statusRow, balanceRow);
                written(io.writeRow(statusRow), listing);
                written(io.writeRow(balanceRow), listing);
                listing.record(read.record());
            }

            String closed = io.closeAccounts();
            if (!closed.equals("00")) {
                throw abend("ERROR CLOSING ACCOUNT FILE", closed, listing);
            }
        }
        listing.line("END OF EXECUTION OF PROGRAM CBACT01C");
        return 0;
    }

    private static void opened(String status, String message, boolean showStatus, ReadacctListing listing) {
        if (!status.equals("00")) {
            throw abend(showStatus ? message + status : message, status, listing);
        }
    }

    /** A WRITE is fine with "00" and with "10". */
    private static void written(String status, ReadacctListing listing) {
        if (!status.equals("00") && !status.equals("10")) {
            throw abend("ACCOUNT FILE WRITE STATUS IS:" + status, status, listing);
        }
    }

    private static CobolAbend abend(String message, String status, ReadacctListing listing) {
        listing.line(message);
        listing.fileStatus(status);
        listing.line("ABENDING PROGRAM");
        return CobolAbend.user(ABEND_CODE, "CEE3ABD");
    }
}
