package com.gitgalaxy.modernized.accountextract;

import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.Money;
import com.gitgalaxy.modernized.batchjob.Text;

import java.math.BigDecimal;

/** The layouts of the extracts' records. */
public final class ExtractRecords {

    public static final int SNAPSHOT = 107;
    public static final int BALANCE_TABLE = 110;
    public static final int SHORTEST_ROW = 10;
    public static final int LONGEST_ROW = 80;

    private static final int AMOUNT = 12;
    private static final int PACKED_AMOUNT = 7;
    private static final int DATE = 10;

    private ExtractRecords() {
    }

    /** {@code debit} null: the column stays blank. */
    static String snapshot(Account account, BigDecimal debit) {
        return account.id() + account.activeStatus() + amount(account.balance()) + amount(account.creditLimit())
                + amount(account.cashCreditLimit()) + account.openDate() + account.expirationDate()
                + Text.fit(compact(account.reissueDate()), DATE) + amount(account.cycleCredit())
                + (debit == null ? " ".repeat(PACKED_AMOUNT) : Money.packed(debit, PACKED_AMOUNT)) + account.group();
    }

    /** Five pairs of a balance and a cycle debit; three are filled in, partly with fixed test values. */
    static String balanceTable(Account account) {
        return account.id() + pair(account.balance(), "1005.00") + pair(account.balance(), "1525.00")
                + pair(new BigDecimal("-1025.00"), "-2500.00") + pair(BigDecimal.ZERO, "0") + pair(BigDecimal.ZERO, "0");
    }

    static String statusRow(Account account) {
        return account.id() + account.activeStatus();
    }

    static String balanceRow(Account account) {
        return account.id() + amount(account.balance()) + amount(account.creditLimit())
                + account.reissueDate().substring(0, 4);
    }

    private static String pair(BigDecimal balance, String debit) {
        return amount(balance) + Money.packed(new BigDecimal(debit), PACKED_AMOUNT);
    }

    private static String amount(BigDecimal amount) {
        return Money.format(amount, AMOUNT);
    }

    /** {@code YYYY-MM-DD} without its dashes, unchecked, as CardDemo's date routine COBDATFT does it. */
    private static String compact(String date) {
        return date.substring(0, 4) + date.substring(5, 7) + date.substring(8, 10);
    }
}
