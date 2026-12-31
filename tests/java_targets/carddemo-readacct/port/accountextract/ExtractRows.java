package com.gitgalaxy.modernized.accountextract;

import com.gitgalaxy.modernized.batchjob.Account;

import java.math.BigDecimal;
import java.util.List;

/** What one account becomes in the three extracts, in the order they are written. */
record ExtractRows(Snapshot snapshot, Balances balances, StatusRow statusRow, BalanceRow balanceRow) {

    /** The account as it stands. {@code cycleDebit} null: the column is blank. */
    record Snapshot(Account account, BigDecimal cycleDebit) { }

    /** The balance table: always five slots. */
    record Balances(String id, List<BalanceSlot> slots) { }

    record BalanceSlot(BigDecimal balance, BigDecimal cycleDebit) {
        static final BalanceSlot EMPTY = new BalanceSlot(BigDecimal.ZERO, BigDecimal.ZERO);
    }

    record StatusRow(String id, String activeStatus) { }

    record BalanceRow(String id, BigDecimal balance, BigDecimal creditLimit, String reissueYear) { }

    /** Source behaviour: part of the balance table is fixed test values. */
    static ExtractRows of(Account account, BigDecimal snapshotDebit) {
        Balances balances = new Balances(account.id(), List.of(
                new BalanceSlot(account.balance(), new BigDecimal("1005.00")),
                new BalanceSlot(account.balance(), new BigDecimal("1525.00")),
                new BalanceSlot(new BigDecimal("-1025.00"), new BigDecimal("-2500.00")),
                BalanceSlot.EMPTY,
                BalanceSlot.EMPTY));
        return new ExtractRows(new Snapshot(account, snapshotDebit), balances,
                new StatusRow(account.id(), account.activeStatus()),
                new BalanceRow(account.id(), account.balance(), account.creditLimit(),
                        account.reissueDate().substring(0, 4)));
    }
}
