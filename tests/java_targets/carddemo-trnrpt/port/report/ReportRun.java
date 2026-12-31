package com.gitgalaxy.modernized.report;

import com.gitgalaxy.modernized.batchjob.BatchFile;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.CrossReference;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.batchjob.Money;
import com.gitgalaxy.modernized.batchjob.Transaction;

/** One run over the transactions, which come in card order: looks up the names each line shows, and prints it. */
public final class ReportRun {

    private static final int PERIOD_LENGTH = 80;

    private final BatchStep step;
    private final BatchFile transactions;
    private final BatchFile output;
    private final BatchFile crossReferences;
    private final BatchFile types;
    private final BatchFile categories;
    private final BatchFile periods;

    // Kept between transactions: after a read error the COBOL goes on with what it read before.
    private CrossReference owner = CrossReference.NONE;
    private String typeName = "";
    private String categoryName = "";

    private String cardNumber = CrossReference.NONE.cardNumber();

    public ReportRun(BatchStep step, Masters masters) {
        this.step = step;
        transactions = step.sequential("TRANFILE", Transaction.LENGTH);
        output = step.sequential("TRANREPT", ReportLines.WIDTH);
        crossReferences = step.keyed("CARDXREF", masters.crossReferences);
        types = step.keyed("TRANTYPE", masters.transactionTypes);
        categories = step.keyed("TRANCATG", masters.transactionCategories);
        periods = step.sequential("DATEPARM", PERIOD_LENGTH);
    }

    public void run() {
        open();
        String record = step.next(periods, "ERROR READING DATEPARM FILE");
        if (record != null) {
            Period period = Period.parse(record);
            step.print("Reporting from " + period.start() + " to " + period.end());
            write(period);
        }
        close();
    }

    private void write(Period period) {
        TransactionReport report = new TransactionReport(period, this::printLine);
        Transaction last = Transaction.NONE;
        for (String record = nextTransaction(); record != null; record = nextTransaction()) {
            last = Transaction.parse(record);
            if (!period.contains(last)) {
                // A NEXT SENTENCE in the COBOL leaves the loop here: the report stops short, without totals.
                return;
            }
            step.print(record);
            list(last, report);
        }
        if (period.contains(last)) {
            step.print("TRAN-AMT " + Money.format(last.amount(), Transaction.AMOUNT_WIDTH));
            step.print("WS-PAGE-TOTAL" + Money.format(report.pageTotal(), Transaction.AMOUNT_WIDTH));
            report.finish(last);
        }
    }

    private String nextTransaction() {
        return step.next(transactions, "ERROR READING TRANSACTION FILE");
    }

    private void list(Transaction transaction, TransactionReport report) {
        if (!transaction.cardNumber().equals(cardNumber)) {
            report.endCard();
            cardNumber = transaction.cardNumber();
            String record = find(crossReferences, cardNumber, "INVALID CARD NUMBER : ");
            owner = record == null ? owner : CrossReference.parse(record);
        }
        String type = find(types, transaction.type(), "INVALID TRANSACTION TYPE : ");
        typeName = type == null ? typeName : type.substring(2, 52);
        String category = find(categories, transaction.type() + transaction.category(), "INVALID TRAN CATG KEY : ");
        categoryName = category == null ? categoryName : category.substring(6, 56);
        report.add(transaction, owner.accountId(), typeName, categoryName);
    }

    /** The record with this key, or null after a read error. A key that is not there stops the step. */
    private String find(BatchFile file, String key, String notFound) {
        String record = file.find(key);
        if (file.invalidKey()) {
            throw step.stop(notFound + key, BatchFile.NOT_FOUND);
        }
        return record;
    }

    private void printLine(String line) {
        step.require(output.write(line), "ERROR WRITING REPTFILE");
    }

    private void open() {
        step.require(transactions.openInput(), "ERROR OPENING TRANFILE");
        step.require(output.openOutput(), "ERROR OPENING REPTFILE");
        step.require(crossReferences.openInput(), "ERROR OPENING CROSS REF FILE");
        step.require(types.openInput(), "ERROR OPENING TRANSACTION TYPE FILE");
        step.require(categories.openInput(), "ERROR OPENING TRANSACTION CATG FILE");
        step.require(periods.openInput(), "ERROR OPENING DATE PARM FILE");
    }

    private void close() {
        step.require(transactions.close(), "ERROR CLOSING POSTED TRANSACTION FILE");
        step.require(output.close(), "ERROR CLOSING REPORT FILE");
        step.require(crossReferences.close(), "ERROR CLOSING CROSS REF FILE");
        step.require(types.close(), "ERROR CLOSING TRANSACTION TYPE FILE");
        step.require(categories.close(), "ERROR CLOSING TRANSACTION CATG FILE");
        step.require(periods.close(), "ERROR CLOSING DATE PARM FILE");
    }
}
