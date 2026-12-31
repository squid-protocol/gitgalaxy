package com.gitgalaxy.modernized.posting;

import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.Money;
import com.gitgalaxy.modernized.batchjob.Transaction;

import java.math.BigDecimal;
import java.util.Optional;

/** When an account accepts a transaction, and what the transaction does to it. */
public final class PostingRules {

    // The COBOL works out the cycle balance in a field with one digit less than the account's amounts.
    private static final int CYCLE_BALANCE_WIDTH = 11;

    private PostingRules() {
    }

    /** Why {@code account} refuses {@code transaction}. When it is both over limit and too late, it is too late. */
    public static Optional<Rejection> check(Account account, Transaction transaction) {
        if (transaction.originated().substring(0, 10).compareTo(account.expirationDate()) > 0) {
            return Optional.of(Rejection.ACCOUNT_EXPIRED);
        }
        // The cycle debit is negative, so subtracting it makes a refund use up the limit: a source defect that is kept.
        BigDecimal cycleBalance = account.cycleCredit().subtract(account.cycleDebit()).add(transaction.amount());
        if (Money.truncate(cycleBalance, CYCLE_BALANCE_WIDTH).compareTo(account.creditLimit()) > 0) {
            return Optional.of(Rejection.OVER_LIMIT);
        }
        return Optional.empty();
    }

    /** The account after a transaction of {@code amount}. */
    public static Account post(Account account, BigDecimal amount) {
        Account posted = account.withBalance(account.balance().add(amount));
        return amount.signum() >= 0
                ? posted.withCycleCredit(account.cycleCredit().add(amount))
                : posted.withCycleDebit(account.cycleDebit().add(amount));
    }
}
