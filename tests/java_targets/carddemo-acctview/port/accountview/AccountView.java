package com.gitgalaxy.modernized.accountview;

import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.CrossReference;
import com.gitgalaxy.modernized.online.Customer;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;

/** The account view rules: an account, found through its card, and the customer who holds it. */
public final class AccountView {

    public static final String TRANSACTION = "CAVW";
    public static final String PROGRAM = "COACTVWC";
    private static final String MAP_NAME = "CACTVWA";
    private static final String MAPSET_NAME = "COACTVW";

    /** What the account view needs from outside. */
    public interface Terminal {

        /** The account number as typed. */
        String receive();

        void show(Page page);

        FileAnswer readCrossReference(String accountId);

        FileAnswer readAccount(String accountId);

        FileAnswer readCustomer(String customerId);

        /** Hands over to the program the session names. */
        void leave(Session session);

        /** Ends the conversation with a line of text. */
        void giveUp(String message);
    }

    /** What the screen shows; {@code account} and {@code customer} are null when there is none to show. */
    public record Page(String accountId, FieldCheck accountCheck, boolean searched, Account account,
            Customer customer, String message) { }

    private final Terminal terminal;
    private final Session session;

    private String accountId = "";
    private FieldCheck accountCheck = FieldCheck.BLANK;
    private Account account;
    private Customer customer;
    private String message = "";

    public AccountView(Terminal terminal, Session session) {
        this.terminal = terminal;
        this.session = session;
    }

    /** One turn at the terminal. Any key but PF3 acts as ENTER. */
    public void turn(String key) {
        if (key.equals("PF3")) {
            session.backToCaller(TRANSACTION, PROGRAM, MAP_NAME, MAPSET_NAME);
            terminal.leave(session);
        } else if (session.isFirstEntry()) {
            show();
        } else if (session.isReEntry()) {
            accountId = Text.typedOrUnsent(terminal.receive());
            checkAccountId();
            if (accountCheck == FieldCheck.VALID) {
                findAccount();
            }
            show();
        } else {
            terminal.giveUp("UNEXPECTED DATA SCENARIO");
        }
    }

    private void checkAccountId() {
        if (Text.isEmpty(accountId)) {
            accountCheck = FieldCheck.BLANK;
            message = "No input received";
        } else if (FieldCheck.number(accountId) != FieldCheck.VALID) {
            accountCheck = FieldCheck.WRONG;
            message = "Account Filter must  be a non-zero 11 digit number";
        } else {
            accountCheck = FieldCheck.VALID;
        }
        session.accountId = accountCheck == FieldCheck.VALID ? accountId : "0".repeat(11);
    }

    private void findAccount() {
        FileAnswer answer = terminal.readCrossReference(accountId);
        if (!answer.normal()) {
            accountCheck = FieldCheck.WRONG;
            fail(answer, "CXACAIX", "Account:" + accountId + " not found in Cross ref file.  Resp:", " Reas:");
            return;
        }
        CrossReference card = CrossReference.parse(answer.record());
        session.customerId = card.customerId();
        session.cardNumber = Text.digits(Text.enteredNumber(card.cardNumber()), 16);
        readAccount();
        readCustomer();
    }

    /** Source defect, kept: the customer is read, and shown, even when the account is not there. */
    private void readAccount() {
        FileAnswer answer = terminal.readAccount(accountId);
        if (answer.normal()) {
            account = Account.parse(answer.record());
        } else {
            accountCheck = FieldCheck.WRONG;
            fail(answer, "ACCTDAT", "Account:" + accountId + " not found in Acct Master file.Resp:", " Reas:");
        }
    }

    private void readCustomer() {
        FileAnswer answer = terminal.readCustomer(session.customerId);
        if (answer.normal()) {
            customer = Customer.parse(answer.record());
        } else {
            fail(answer, "CUSTDAT", "CustId:" + session.customerId + " not found in customer master.Resp: ", " REAS:");
        }
    }

    /** A record that is not there keeps an earlier message; any other failure replaces it. */
    private void fail(FileAnswer answer, String file, String notFound, String reason) {
        if (answer.response() != FileAnswer.NOT_FOUND) {
            message = Messages.fileError("READ", file, answer);
        } else if (message.isEmpty()) {
            message = notFound + Messages.code(answer.response()) + reason + Messages.code(answer.reason());
        }
    }

    private void show() {
        Account shown = account == null && customer != null ? Account.NONE : account;
        terminal.show(new Page(accountId, accountCheck, session.isReEntry(), shown, customer, message));
        session.reEntry();
    }
}
