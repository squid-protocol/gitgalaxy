package com.gitgalaxy.modernized.interest;

import com.gitgalaxy.modernized.batch.MainframeClock;
import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.BatchFile;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.CategoryBalance;
import com.gitgalaxy.modernized.batchjob.CrossReference;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.batchjob.Money;
import com.gitgalaxy.modernized.batchjob.Text;
import com.gitgalaxy.modernized.batchjob.Timestamp;
import com.gitgalaxy.modernized.batchjob.Transaction;

import java.math.BigDecimal;

/** One run over the category balances, which come in account order: a charge per balance, a total per account. */
public final class InterestRun {

    private static final int ACCOUNT_ID_OFFSET = 25;

    private final BatchStep step;
    private final MainframeClock clock;
    private final String runDate;
    private final BatchFile balances;
    private final BatchFile crossReferences;
    private final BatchFile disclosureGroups;
    private final BatchFile accounts;
    private final BatchFile charges;

    private Account account;
    private String cardNumber;
    private BigDecimal accountInterest;
    private int chargesWritten;

    /** {@code runDate}: ten characters that start the id of every charge. */
    public InterestRun(BatchStep step, Masters masters, MainframeClock clock, String runDate) {
        this.step = step;
        this.clock = clock;
        this.runDate = Text.fit(runDate, 10);
        balances = step.keyedInOrder("TCATBALF", masters.categoryBalances);
        crossReferences = step.keyed("XREFFILE", masters.crossReferences);
        disclosureGroups = step.keyed("DISCGRP", masters.disclosureGroups);
        accounts = step.keyed("ACCTFILE", masters.accounts);
        charges = step.sequential("TRANSACT", Transaction.LENGTH);
    }

    public void run() {
        open();
        for (String record = nextBalance(); record != null; record = nextBalance()) {
            step.print(record);
            CategoryBalance balance = CategoryBalance.parse(record);
            if (account == null || !account.id().equals(balance.accountId())) {
                updateAccount();
                startAccount(balance.accountId());
            }
            chargeInterest(balance);
        }
        // The COBOL never gets to update the last account: its interest is charged but not added to its balance.
        close();
    }

    private String nextBalance() {
        return step.next(balances, "ERROR READING TRANSACTION CATEGORY FILE");
    }

    private void startAccount(String accountId) {
        String accountRecord = find(accounts, 0, accountId, "ERROR READING ACCOUNT FILE");
        String owner = find(crossReferences, ACCOUNT_ID_OFFSET, accountId, "ERROR READING XREF FILE");
        account = new Account(accountRecord);
        cardNumber = CrossReference.parse(owner).cardNumber();
        accountInterest = BigDecimal.ZERO;
    }

    private String find(BatchFile file, int keyOffset, String accountId, String error) {
        String record = file.find(keyOffset, accountId);
        if (file.invalidKey()) {
            step.print("ACCOUNT NOT FOUND: " + accountId);
        }
        step.require(file, error);
        return record;
    }

    private void updateAccount() {
        if (account != null) {
            Account updated = InterestRules.closeCycle(account, accountInterest);
            step.require(accounts.rewrite(updated.record()), "ERROR RE-WRITING ACCOUNT FILE");
        }
    }

    private void chargeInterest(CategoryBalance balance) {
        BigDecimal rate = disclosureGroup(balance).yearlyRate();
        if (rate.signum() == 0) {
            return;
        }
        BigDecimal interest = InterestRules.monthlyInterest(balance.balance(), rate);
        accountInterest = Money.truncate(accountInterest.add(interest), Transaction.AMOUNT_WIDTH);
        chargesWritten++;
        String id = runDate + Text.digits(chargesWritten, 6);
        Transaction charge =
                InterestRules.charge(id, account, cardNumber, interest, Timestamp.format(clock.now()));
        step.require(charges.write(charge.format()), "ERROR WRITING TRANSACTION RECORD");
    }

    private DisclosureGroup disclosureGroup(CategoryBalance balance) {
        String record = disclosureGroups.find(key(account.group(), balance));
        if (disclosureGroups.invalidKey()) {
            step.print("DISCLOSURE GROUP RECORD MISSING");
            step.print("TRY WITH DEFAULT GROUP CODE");
        }
        if (BatchFile.NOT_FOUND.equals(disclosureGroups.status())) {
            record = disclosureGroups.find(key(DisclosureGroup.DEFAULT, balance));
            step.require(disclosureGroups, "ERROR READING DEFAULT DISCLOSURE GROUP");
        }
        step.require(disclosureGroups, "ERROR READING DISCLOSURE GROUP FILE");
        return DisclosureGroup.parse(record);
    }

    private static String key(String group, CategoryBalance balance) {
        return DisclosureGroup.key(group, balance.type(), balance.category());
    }

    private void open() {
        step.require(balances.openInput(), "ERROR OPENING TRANSACTION CATEGORY BALANCE");
        crossReferences.openInput();
        step.require(crossReferences, "ERROR OPENING CROSS REF FILE" + crossReferences.status());
        step.require(disclosureGroups.openInput(), "ERROR OPENING DALY REJECTS FILE");
        step.require(accounts.openUpdate(), "ERROR OPENING ACCOUNT MASTER FILE");
        step.require(charges.openOutput(), "ERROR OPENING TRANSACTION FILE");
    }

    private void close() {
        step.require(balances.close(), "ERROR CLOSING TRANSACTION BALANCE FILE");
        step.require(crossReferences.close(), "ERROR CLOSING CROSS REF FILE");
        step.require(disclosureGroups.close(), "ERROR CLOSING DISCLOSURE GROUP FILE");
        step.require(accounts.close(), "ERROR CLOSING ACCOUNT FILE");
        step.require(charges.close(), "ERROR CLOSING TRANSACTION FILE");
    }
}
