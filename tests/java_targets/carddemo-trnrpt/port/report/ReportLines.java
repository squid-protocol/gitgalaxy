package com.gitgalaxy.modernized.report;

import com.gitgalaxy.modernized.batchjob.Text;
import com.gitgalaxy.modernized.batchjob.Transaction;

import java.math.BigDecimal;
import java.util.Locale;

/** What each line of the transaction report looks like (copybook CVTRA07Y). */
final class ReportLines {

    static final int WIDTH = 133;
    static final String BLANK = "";
    static final String RULE = "-".repeat(WIDTH);
    static final String COLUMN_TITLES = Text.fit("Transaction ID", 17) + Text.fit("Account ID", 12)
            + Text.fit("Transaction Type", 19) + Text.fit("Tran Category", 35) + Text.fit("Tran Source", 14)
            + "         Amount";

    private static final int TOTAL_LABEL_WIDTH = 97;
    private static final int AMOUNT_WIDTH = 14;

    private ReportLines() {
    }

    static String title(Period period) {
        return Text.fit("DALYREPT", 38) + Text.fit("Daily Transaction Report", 41) + "Date Range: " + period.start()
                + " to " + period.end();
    }

    static String detail(Transaction transaction, String accountId, String typeName, String categoryName) {
        return transaction.id() + " " + accountId
                + " " + transaction.type() + "-" + Text.fit(typeName, 15)
                + " " + transaction.category() + "-" + Text.fit(categoryName, 29)
                + " " + transaction.source() + "    " + amount(transaction.amount(), " ");
    }

    /** {@code label} is at its full width: dots run from its end to the amount. */
    static String total(String label, BigDecimal total) {
        return label + ".".repeat(TOTAL_LABEL_WIDTH - label.length()) + amount(total, "+");
    }

    /** The sign, then the amount with commas, right-aligned. Zero is all blank, and 0.05 is .05. */
    private static String amount(BigDecimal amount, String plus) {
        if (amount.signum() == 0) {
            return " ".repeat(1 + AMOUNT_WIDTH);
        }
        String digits = String.format(Locale.ROOT, "%,.2f", amount.abs()).replaceFirst("^0", "");
        return (amount.signum() < 0 ? "-" : plus) + " ".repeat(AMOUNT_WIDTH - digits.length()) + digits;
    }
}
