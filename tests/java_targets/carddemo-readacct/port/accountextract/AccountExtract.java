package com.gitgalaxy.modernized.accountextract;

import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.BatchFile;
import com.gitgalaxy.modernized.batchjob.BatchStep;

import java.math.BigDecimal;

/** Lists every account and writes it to three extracts: a snapshot, a balance table and two rows of unequal length. */
public final class AccountExtract {

    private static final BigDecimal NO_DEBIT_PLACEHOLDER = new BigDecimal("2525.00");

    private final BatchStep step;
    private final BatchFile snapshots;
    private final BatchFile balanceTables;
    private final BatchFile rows;

    /** The last cycle debit a snapshot was given; null before the first. */
    private BigDecimal snapshotDebit;

    public AccountExtract(BatchStep step, BatchFile snapshots, BatchFile balanceTables, BatchFile rows) {
        this.step = step;
        this.snapshots = snapshots;
        this.balanceTables = balanceTables;
        this.rows = rows;
    }

    public void run(BatchFile accounts) {
        step.require(accounts.openInput(), "ERROR OPENING ACCTFILE");
        open(snapshots, "ERROR OPENING OUTFILE");
        open(balanceTables, "ERROR OPENING ARRAYFILE");
        open(rows, "ERROR OPENING VBRC FILE");
        String readError = "ERROR READING ACCOUNT FILE";
        for (String record = step.next(accounts, readError); record != null; record = step.next(accounts, readError)) {
            extract(new Account(record));
            step.print(record);
        }
        step.require(accounts.close(), "ERROR CLOSING ACCOUNT FILE");
    }

    /** The message for an extract names the file status as well. */
    private void open(BatchFile extract, String message) {
        extract.openOutput();
        step.require(extract, message + extract.status());
    }

    private void extract(Account account) {
        AccountListing.lines(account).forEach(step::print);
        ExtractRows extracted = ExtractRows.of(account, debitFor(account));
        write(snapshots, ExtractRecords.format(extracted.snapshot()));
        write(balanceTables, ExtractRecords.format(extracted.balances()));
        String statusRow = ExtractRecords.format(extracted.statusRow());
        String balanceRow = ExtractRecords.format(extracted.balanceRow());
        step.print("VBRC-REC1:" + statusRow);
        step.print("VBRC-REC2:" + balanceRow);
        write(rows, statusRow);
        write(rows, balanceRow);
    }

    /**
     * Source defect, kept: the snapshot's cycle debit is only set for an account that has none. Any other account
     * repeats the value of the one before it.
     */
    private BigDecimal debitFor(Account account) {
        if (account.cycleDebit().signum() == 0) {
            snapshotDebit = NO_DEBIT_PLACEHOLDER;
        }
        return snapshotDebit;
    }

    /** The COBOL lets the end-of-file status pass here too. */
    private void write(BatchFile extract, String record) {
        extract.write(record);
        if (!BatchFile.END.equals(extract.status())) {
            step.require(extract, "ACCOUNT FILE WRITE STATUS IS:" + extract.status());
        }
    }
}
