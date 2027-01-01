package com.gitgalaxy.modernized.accountextract;

import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.Money;

import java.math.BigDecimal;
import java.util.List;

/** What the listing shows of one account. */
final class AccountListing {

    private static final int AMOUNT = 12;

    private AccountListing() {
    }

    static List<String> lines(Account account) {
        return List.of(
                "ACCT-ID                 :" + account.id(),
                "ACCT-ACTIVE-STATUS      :" + account.activeStatus(),
                "ACCT-CURR-BAL           :" + amount(account.balance()),
                "ACCT-CREDIT-LIMIT       :" + amount(account.creditLimit()),
                "ACCT-CASH-CREDIT-LIMIT  :" + amount(account.cashCreditLimit()),
                "ACCT-OPEN-DATE          :" + account.openDate(),
                "ACCT-EXPIRAION-DATE     :" + account.expirationDate(),
                "ACCT-REISSUE-DATE       :" + account.reissueDate(),
                "ACCT-CURR-CYC-CREDIT    :" + amount(account.cycleCredit()),
                "ACCT-CURR-CYC-DEBIT     :" + amount(account.cycleDebit()),
                "ACCT-GROUP-ID           :" + account.group(),
                "-------------------------------------------------");
    }

    private static String amount(BigDecimal amount) {
        return Money.format(amount, AMOUNT);
    }
}
