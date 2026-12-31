package com.gitgalaxy.modernized.report;

import com.gitgalaxy.modernized.batchjob.Money;
import com.gitgalaxy.modernized.batchjob.Transaction;

import java.math.BigDecimal;
import java.util.function.Consumer;

/** The report as it is written: its pages, and its totals per page, per card and overall. */
public final class TransactionReport {

    private static final int PAGE_LENGTH = 20;

    private final Period period;
    private final Consumer<String> printer;

    private int lines;
    private BigDecimal pageTotal = BigDecimal.ZERO;
    private BigDecimal cardTotal = BigDecimal.ZERO;
    private BigDecimal grandTotal = BigDecimal.ZERO;

    public TransactionReport(Period period, Consumer<String> printer) {
        this.period = period;
        this.printer = printer;
    }

    public void add(Transaction transaction, String accountId, String typeName, String categoryName) {
        if (lines == 0) {
            startPage();
        }
        // Total and rule lines count too, so a page only ends when a transaction falls on a multiple of 20.
        if (lines % PAGE_LENGTH == 0) {
            endPage();
            startPage();
        }
        pageTotal = sum(pageTotal, transaction.amount());
        cardTotal = sum(cardTotal, transaction.amount());
        print(ReportLines.detail(transaction, accountId, typeName, categoryName));
    }

    /** Ends the lines of one card, when there are any. The report calls this the account's total. */
    public void endCard() {
        if (lines > 0) {
            printTotal("Account Total", cardTotal);
            cardTotal = BigDecimal.ZERO;
        }
    }

    /**
     * Ends the report after its last transaction. The COBOL adds that transaction's amount to the totals a second
     * time, and prints no total for its card.
     */
    public void finish(Transaction last) {
        pageTotal = sum(pageTotal, last.amount());
        endPage();
        print(ReportLines.total("Grand Total", grandTotal));
    }

    public BigDecimal pageTotal() {
        return pageTotal;
    }

    private void startPage() {
        print(ReportLines.title(period));
        print(ReportLines.BLANK);
        print(ReportLines.COLUMN_TITLES);
        print(ReportLines.RULE);
    }

    private void endPage() {
        printTotal("Page Total ", pageTotal);
        grandTotal = sum(grandTotal, pageTotal);
        pageTotal = BigDecimal.ZERO;
    }

    private void printTotal(String label, BigDecimal total) {
        print(ReportLines.total(label, total));
        print(ReportLines.RULE);
    }

    private void print(String line) {
        printer.accept(line);
        lines++;
    }

    private static BigDecimal sum(BigDecimal total, BigDecimal amount) {
        return Money.truncate(total.add(amount), Transaction.AMOUNT_WIDTH);
    }
}
