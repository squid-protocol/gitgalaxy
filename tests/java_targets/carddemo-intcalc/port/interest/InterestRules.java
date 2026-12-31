package com.gitgalaxy.modernized.interest;

import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.Money;
import com.gitgalaxy.modernized.batchjob.Transaction;

import java.math.BigDecimal;
import java.math.RoundingMode;

/** The month's interest on a balance, and how it reaches the account. */
public final class InterestRules {

    // Twelve months, and a rate in percent.
    private static final BigDecimal MONTHS_TIMES_PERCENT = BigDecimal.valueOf(1200);
    private static final String INTEREST_TYPE = "01";
    private static final String INTEREST_CATEGORY = "0005";

    private InterestRules() {
    }

    /** Parts of a cent are dropped, not rounded. */
    public static BigDecimal monthlyInterest(BigDecimal balance, BigDecimal yearlyRate) {
        BigDecimal interest = balance.multiply(yearlyRate).divide(MONTHS_TIMES_PERCENT, 2, RoundingMode.DOWN);
        return Money.truncate(interest, Transaction.AMOUNT_WIDTH);
    }

    /** The transaction that charges {@code interest} to {@code account}. */
    public static Transaction charge(String id, Account account, String cardNumber, BigDecimal interest, String now) {
        return new Transaction(id, INTEREST_TYPE, INTEREST_CATEGORY, "System", "Int. for a/c " + account.id(),
                interest, "000000000", "", "", "", cardNumber, now, now);
    }

    /** The account with its interest added and a new billing cycle begun. */
    public static Account closeCycle(Account account, BigDecimal interest) {
        return account.withBalance(account.balance().add(interest))
                .withCycleCredit(BigDecimal.ZERO)
                .withCycleDebit(BigDecimal.ZERO);
    }
}
