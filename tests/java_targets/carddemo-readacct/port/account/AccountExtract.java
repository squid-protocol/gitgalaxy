package com.gitgalaxy.modernized.account;

import java.math.BigDecimal;
import java.util.List;

/**
 * The rules of CardDemo's READACCT job (CBACT01C): what each account of the master becomes in the job's three
 * extracts. Stateful across accounts: see {@link #extract(Account)} on the snapshot's cycle debit.
 */
public final class AccountExtract {

    /** The snapshot's cycle debit for an account with none. */
    static final BigDecimal NO_DEBIT_PLACEHOLDER = new BigDecimal("2525.00");
    static final int BALANCE_SLOTS = 5;

    /** The last cycle debit the snapshot column was given; null before the first (the column is then blank). */
    private BigDecimal snapshotDebit;

    /** An account's row in the snapshot extract (OUTFILE). `cycleDebit` null: the column is blank. */
    public record Snapshot(
            long id,
            String activeStatus,
            BigDecimal currentBalance,
            BigDecimal creditLimit,
            BigDecimal cashCreditLimit,
            String openDate,
            String expirationDate,
            String reissueDate,
            BigDecimal cycleCredit,
            BigDecimal cycleDebit,
            String groupId) {
    }

    /** One slot of the balance table. */
    public record BalanceSlot(BigDecimal balance, BigDecimal cycleDebit) {
        static final BalanceSlot EMPTY = new BalanceSlot(BigDecimal.ZERO, BigDecimal.ZERO);
    }

    /** An account's row in the balance-table extract (ARRYFILE): always five slots. */
    public record Balances(long id, List<BalanceSlot> slots) {
    }

    /** The short row of the variable-length extract (VBRCFILE). */
    public record StatusRow(long id, String activeStatus) {
    }

    /** The long row of the variable-length extract. */
    public record BalanceRow(long id, BigDecimal balance, BigDecimal creditLimit, String reissueYear) {
    }

    /** Everything one account produces, in the order the job writes it. */
    public record Rows(Snapshot snapshot, Balances balances, StatusRow statusRow, BalanceRow balanceRow) {
    }

    /**
     * The rows of one account. The snapshot's cycle debit is the placeholder 2525.00 for an account with no cycle
     * debit; for any other account the COBOL never sets the column, so it repeats the previous row's value (blank
     * if no row had one yet). That is a defect of the source, kept because the outputs must match.
     */
    public Rows extract(Account a) {
        if (a.cycleDebit().signum() == 0) {
            snapshotDebit = NO_DEBIT_PLACEHOLDER;
        }
        Snapshot snapshot = new Snapshot(a.id(), a.activeStatus(), a.currentBalance(), a.creditLimit(),
                a.cashCreditLimit(), a.openDate(), a.expirationDate(), ReissueDate.compact(a.reissueDate()),
                a.cycleCredit(), snapshotDebit, a.groupId());
        Balances balances = new Balances(a.id(), List.of(
                new BalanceSlot(a.currentBalance(), new BigDecimal("1005.00")),
                new BalanceSlot(a.currentBalance(), new BigDecimal("1525.00")),
                new BalanceSlot(new BigDecimal("-1025.00"), new BigDecimal("-2500.00")),
                BalanceSlot.EMPTY,
                BalanceSlot.EMPTY));
        return new Rows(snapshot, balances, new StatusRow(a.id(), a.activeStatus()),
                new BalanceRow(a.id(), a.currentBalance(), a.creditLimit(), a.reissueYear()));
    }
}
