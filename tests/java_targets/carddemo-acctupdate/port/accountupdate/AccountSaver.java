package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.Customer;
import com.gitgalaxy.modernized.online.FileAnswer;

/** Saves the changes to an account and its customer, unless someone else has changed them in the meantime. */
final class AccountSaver {

    private final AccountUpdate.Terminal terminal;
    private final UpdateState state;
    private final Findings findings;

    AccountSaver(AccountUpdate.Terminal terminal, UpdateState state, Findings findings) {
        this.terminal = terminal;
        this.state = state;
        this.findings = findings;
    }

    /** Answers the stage this leads to. */
    Stage save(String accountId, String customerId) {
        FileAnswer account = terminal.readAccountForUpdate(accountId);
        if (!account.normal()) {
            // Source defect, kept: with an earlier message on the screen, an account that is not locked counts as saved
            boolean noticed = findings.message().isEmpty();
            findings.complain("Could not lock account record for update");
            return noticed ? Stage.LOCK_FAILED : Stage.SAVED;
        }
        FileAnswer customer = terminal.readCustomerForUpdate(customerId);
        if (!customer.normal()) {
            // Source defect, kept: a customer that is not locked always counts as saved, though nothing was written
            findings.complain("Could not lock customer record for update");
            return Stage.SAVED;
        }
        if (!state.shown.isStillIn(Account.parse(account.record()), Customer.parse(customer.record()))) {
            findings.say("Record changed by some one else. Please review");
            return Stage.SHOWN;
        }
        return rewrite();
    }

    private Stage rewrite() {
        if (!terminal.rewriteAccount(state.entered.account().toRecord()).normal()) {
            findings.say("Update of record failed");
            return Stage.SAVE_FAILED;
        }
        if (!terminal.rewriteCustomer(state.entered.customer().toRecord()).normal()) {
            findings.say("Update of record failed");
            terminal.rollback();
            return Stage.SAVE_FAILED;
        }
        return Stage.SAVED;
    }
}
