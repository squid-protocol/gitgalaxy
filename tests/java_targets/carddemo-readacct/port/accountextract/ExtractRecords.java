package com.gitgalaxy.modernized.accountextract;

import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.Money;
import com.gitgalaxy.modernized.batchjob.Text;

import java.math.BigDecimal;
import java.util.stream.Collectors;

/** The extracts' rows as the records of their files. */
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

    static String format(ExtractRows.Snapshot row) {
        Account account = row.account();
        return account.id() + account.activeStatus() + amount(account.balance()) + amount(account.creditLimit())
                + amount(account.cashCreditLimit()) + account.openDate() + account.expirationDate()
                + Text.fit(compact(account.reissueDate()), DATE) + amount(account.cycleCredit())
                + (row.cycleDebit() == null ? " ".repeat(PACKED_AMOUNT) : packed(row.cycleDebit())) + account.group();
    }

    static String format(ExtractRows.Balances row) {
        return row.id() + row.slots().stream().map(slot -> amount(slot.balance()) + packed(slot.cycleDebit()))
                .collect(Collectors.joining());
    }

    static String format(ExtractRows.StatusRow row) {
        return row.id() + row.activeStatus();
    }

    static String format(ExtractRows.BalanceRow row) {
        return row.id() + amount(row.balance()) + amount(row.creditLimit()) + row.reissueYear();
    }

    private static String packed(BigDecimal amount) {
        return Money.packed(amount, PACKED_AMOUNT);
    }

    private static String amount(BigDecimal amount) {
        return Money.format(amount, AMOUNT);
    }

    /** {@code YYYY-MM-DD} without its dashes, unchecked, as CardDemo's date routine COBDATFT does it. */
    private static String compact(String date) {
        return date.substring(0, 4) + date.substring(5, 7) + date.substring(8, 10);
    }
}
