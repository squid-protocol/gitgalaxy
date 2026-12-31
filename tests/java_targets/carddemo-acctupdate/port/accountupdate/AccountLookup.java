package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.CrossReference;
import com.gitgalaxy.modernized.online.Customer;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;

/** Finds an account through its card, and the customer who holds it. */
final class AccountLookup {

    private final AccountUpdate.Terminal terminal;
    private final Session session;
    private final UpdateState state;
    private final Findings findings;

    AccountLookup(AccountUpdate.Terminal terminal, Session session, UpdateState state, Findings findings) {
        this.terminal = terminal;
        this.session = session;
        this.state = state;
        this.findings = findings;
    }

    /** Remembers what it finds as the details shown. */
    void find(String accountId) {
        boolean shownBefore = state.stage != Stage.NO_ACCOUNT_YET;
        state.shown = Details.of(accountId);
        boolean customerFound = false;
        FileAnswer card = terminal.readCrossReference(accountId);
        if (card.normal()) {
            customerFound = readDetails(accountId, CrossReference.parse(card.record()), shownBefore);
        } else {
            findings.mark(FormField.ACCOUNT, FieldCheck.WRONG);
            fail(card, "CXACAIX", "Account:" + accountId + " not found in Cross ref file.  Resp:", " Reas:");
        }
        if (customerFound || shownBefore) {
            state.stage = Stage.SHOWN;
        }
    }

    /** Source defect, kept: a record that is not there does not stop the search; zeros and spaces stand in for it. */
    private boolean readDetails(String accountId, CrossReference card, boolean shownBefore) {
        session.customerId = card.customerId();
        session.cardNumber = Text.digits(Text.enteredNumber(card.cardNumber()), 16);
        Account account = readAccount(accountId);
        Customer customer = readCustomer();
        AccountDetails noAccount = customer != null || shownBefore ? AccountDetails.of(Account.NONE)
                : AccountDetails.UNREAD;
        remember(account == null ? noAccount : AccountDetails.of(account),
                CustomerDetails.of(customer == null ? Customer.NONE : customer));
        return customer != null;
    }

    private void remember(AccountDetails account, CustomerDetails customer) {
        session.accountId = account.id();
        session.accountStatus = account.activeStatus();
        session.customerId = customer.id();
        session.firstName = customer.firstName();
        session.middleName = customer.middleName();
        session.lastName = customer.lastName();
        state.shown = new Details(account, customer);
    }

    private Account readAccount(String accountId) {
        FileAnswer answer = terminal.readAccount(accountId);
        if (answer.normal()) {
            return Account.parse(answer.record());
        }
        findings.mark(FormField.ACCOUNT, FieldCheck.WRONG);
        fail(answer, "ACCTDAT", "Account:" + accountId + " not found in Acct Master file.Resp:", " Reas:");
        return null;
    }

    private Customer readCustomer() {
        FileAnswer answer = terminal.readCustomer(session.customerId);
        if (answer.normal()) {
            return Customer.parse(answer.record());
        }
        fail(answer, "CUSTDAT", "CustId:" + session.customerId + " not found in customer master.Resp: ", " REAS:");
        return null;
    }

    /** A record that is not there keeps an earlier message; any other failure replaces it. */
    private void fail(FileAnswer answer, String file, String notFound, String reason) {
        if (answer.response() == FileAnswer.NOT_FOUND) {
            findings.complain(notFound + Messages.code(answer.response()) + reason + Messages.code(answer.reason()));
        } else {
            findings.say(Messages.fileError("READ", file, answer));
        }
    }
}
