package com.gitgalaxy.modernized.posting;

import com.gitgalaxy.modernized.batch.MainframeClock;
import com.gitgalaxy.modernized.batchjob.Account;
import com.gitgalaxy.modernized.batchjob.BatchFile;
import com.gitgalaxy.modernized.batchjob.BatchStep;
import com.gitgalaxy.modernized.batchjob.CategoryBalance;
import com.gitgalaxy.modernized.batchjob.CrossReference;
import com.gitgalaxy.modernized.batchjob.Masters;
import com.gitgalaxy.modernized.batchjob.Text;
import com.gitgalaxy.modernized.batchjob.Timestamp;
import com.gitgalaxy.modernized.batchjob.Transaction;

import java.util.Optional;

/** One run over the day's transactions: each is posted to its account, or written to the rejects with a reason. */
public final class DailyPosting {

    private static final int REJECT_LENGTH = 430;

    private final BatchStep step;
    private final MainframeClock clock;
    private final BatchFile daily;
    private final BatchFile transactions;
    private final BatchFile crossReferences;
    private final BatchFile rejects;
    private final BatchFile accounts;
    private final BatchFile balances;

    // Kept between transactions: after a read error the COBOL goes on with the record it read before.
    private CrossReference owner = CrossReference.NONE;
    private Account account = Account.NONE;
    // A new balance record takes over the unused bytes of the balance read or written before it.
    private String balanceFiller = " ".repeat(22);

    private int processed;
    private int rejected;

    public DailyPosting(BatchStep step, Masters masters, MainframeClock clock) {
        this.step = step;
        this.clock = clock;
        daily = step.sequential("DALYTRAN", Transaction.LENGTH);
        transactions = step.keyed("TRANFILE", masters.transactions);
        crossReferences = step.keyed("XREFFILE", masters.crossReferences);
        rejects = step.sequential("DALYREJS", REJECT_LENGTH);
        accounts = step.keyed("ACCTFILE", masters.accounts);
        balances = step.keyed("TCATBALF", masters.categoryBalances);
    }

    public void run() {
        open();
        for (String record = nextDaily(); record != null; record = nextDaily()) {
            processed++;
            process(record);
        }
        close();
        step.print("TRANSACTIONS PROCESSED :" + Text.digits(processed, 9));
        step.print("TRANSACTIONS REJECTED  :" + Text.digits(rejected, 9));
    }

    public boolean hasRejects() {
        return rejected > 0;
    }

    private String nextDaily() {
        return step.next(daily, "ERROR READING DALYTRAN FILE");
    }

    private void process(String record) {
        Transaction transaction = Transaction.parse(record);
        Optional<Rejection> rejection = validate(transaction);
        if (rejection.isPresent()) {
            rejected++;
            step.require(rejects.write(record + rejection.get().trailer()), "ERROR WRITING TO REJECTS FILE");
        } else {
            post(transaction);
        }
    }

    private Optional<Rejection> validate(Transaction transaction) {
        String ownerRecord = crossReferences.find(transaction.cardNumber());
        if (crossReferences.invalidKey()) {
            return Optional.of(Rejection.INVALID_CARD);
        }
        if (ownerRecord != null) {
            owner = CrossReference.parse(ownerRecord);
        }
        String accountRecord = accounts.find(owner.accountId());
        if (accounts.invalidKey()) {
            return Optional.of(Rejection.ACCOUNT_NOT_FOUND);
        }
        if (accountRecord == null) {
            return Optional.empty();
        }
        account = new Account(accountRecord);
        return PostingRules.check(account, transaction);
    }

    private void post(Transaction transaction) {
        String now = Timestamp.format(clock.now());
        addToCategoryBalance(transaction);
        account = PostingRules.post(account, transaction.amount());
        // The COBOL does not look at the result, so the posting goes on when the account was not updated.
        accounts.rewrite(account.record());
        step.require(transactions.write(transaction.processedAt(now).format()), "ERROR WRITING TO TRANSACTION FILE");
    }

    private void addToCategoryBalance(Transaction transaction) {
        String key = CategoryBalance.key(owner.accountId(), transaction.type(), transaction.category());
        String record = balances.find(key);
        if (balances.invalidKey()) {
            step.print("TCATBAL record not found for key : " + key + ".. Creating.");
        }
        if (BatchFile.NOT_FOUND.equals(balances.status())) {
            CategoryBalance opened = CategoryBalance.opened(key, balanceFiller).add(transaction.amount());
            step.require(balances.write(opened.format()), "ERROR WRITING TRANSACTION BALANCE FILE");
            return;
        }
        step.require(balances, "ERROR READING TRANSACTION BALANCE FILE");
        CategoryBalance balance = CategoryBalance.parse(record).add(transaction.amount());
        balanceFiller = balance.filler();
        step.require(balances.rewrite(balance.format()), "ERROR REWRITING TRANSACTION BALANCE FILE");
    }

    private void open() {
        step.require(daily.openInput(), "ERROR OPENING DALYTRAN");
        step.require(transactions.openOutput(), "ERROR OPENING TRANSACTION FILE");
        step.require(crossReferences.openInput(), "ERROR OPENING CROSS REF FILE");
        step.require(rejects.openOutput(), "ERROR OPENING DALY REJECTS FILE");
        step.require(accounts.openUpdate(), "ERROR OPENING ACCOUNT MASTER FILE");
        step.require(balances.openUpdate(), "ERROR OPENING TRANSACTION BALANCE FILE");
    }

    private void close() {
        step.require(daily.close(), "ERROR CLOSING DALYTRAN FILE");
        step.require(transactions.close(), "ERROR CLOSING TRANSACTION FILE");
        step.require(crossReferences.close(), "ERROR CLOSING CROSS REF FILE");
        if (!rejects.close().ok()) {
            // The COBOL reports the cross-reference file's status here.
            throw step.stop("ERROR CLOSING DAILY REJECTS FILE", crossReferences.status());
        }
        step.require(accounts.close(), "ERROR CLOSING ACCOUNT FILE");
        step.require(balances.close(), "ERROR CLOSING TRANSACTION BALANCE FILE");
    }
}
