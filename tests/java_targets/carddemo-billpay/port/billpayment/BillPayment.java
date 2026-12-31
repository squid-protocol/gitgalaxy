package com.gitgalaxy.modernized.billpayment;

import com.gitgalaxy.modernized.online.Conversation;
import com.gitgalaxy.modernized.online.CrossReference;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.ListPosition;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.Transaction;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.function.Consumer;

/** Pays the whole balance of an account, once the user has confirmed it. */
public final class BillPayment implements Conversation {

    public static final String TRANSACTION = "CB00";
    public static final String PROGRAM = "COBIL00C";
    private static final String MAIN_MENU = "COMEN01C";
    private static final String ACCOUNT_ID = "ACTIDIN";
    private static final String CONFIRMATION = "CONFIRM";

    /** A transaction's amount has nine digits before the point, an account's balance ten. */
    private static final BigDecimal AMOUNT_LIMIT = BigDecimal.valueOf(1_000_000_000);
    private static final DateTimeFormatter TIMESTAMP =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss.'000000'", Locale.ROOT);

    /** What the payment needs from outside. */
    public interface Terminal {

        String typedAccountId();

        String typedConfirmation();

        void fillInAccountId(String accountId);

        void fillInBalance(BigDecimal balance);

        void clearFields();

        void cursorAt(String field);

        /** Shows the screen with {@code message}, the cursor at {@code cursor} (null: where the map puts it). */
        void show(String message, String cursor);

        /** The same with the message in {@code colour}, as is everything shown after it in this turn. */
        void show(String message, String cursor, char colour);

        FileAnswer openAccount(String accountId);

        FileAnswer saveAccount(String record);

        FileAnswer readCardOf(String accountId);

        /** The transaction with the highest id; {@code report} is told what goes wrong. */
        Transaction lastTransaction(Consumer<String> report);

        FileAnswer addTransaction(Transaction transaction);

        LocalDateTime now();

        void logFailure(FileAnswer answer);

        void leaveTo(String program, Session session);
    }

    private final Terminal terminal;
    private String message = "";

    public BillPayment(Terminal terminal) {
        this.terminal = terminal;
    }

    @Override
    public void open(Session session) {
        String selected = ListPosition.parse(session.more).selectedId;
        if (!Text.isEmpty(selected)) {
            terminal.cursorAt(ACCOUNT_ID);
            terminal.fillInAccountId(selected);
            handleRequest();
        }
        // after a selected account this sends the same screen a second time, as the original does
        terminal.show(message, ACCOUNT_ID);
    }

    @Override
    public void turn(Session session, String key) {
        switch (key) {
            case "ENTER" -> handleRequest();
            case "PF3" -> terminal.leaveTo(Text.isEmpty(session.fromProgram) ? MAIN_MENU : session.fromProgram,
                    session);
            case "PF4" -> clear();
            default -> terminal.show(Messages.INVALID_KEY, null);
        }
    }

    private void clear() {
        terminal.clearFields();
        terminal.show("", ACCOUNT_ID);
    }

    private void handleRequest() {
        String typed = terminal.typedAccountId();
        if (Text.isEmpty(typed)) {
            report("Acct ID can NOT be empty...", ACCOUNT_ID);
            return;
        }
        String accountId = Text.digits(Text.enteredNumber(typed), 11);
        switch (terminal.typedConfirmation()) {
            case "Y", "y" -> {
                AccountBalance balance = openBalanceDue(accountId);
                if (balance != null) {
                    pay(accountId, balance);
                }
            }
            case "N", "n" -> clear();
            case " ", "\0" -> {
                if (openBalanceDue(accountId) != null) {
                    report("Confirm to make a bill payment...", CONFIRMATION);
                }
            }
            default -> report("Invalid value. Valid values are (Y/N)...", CONFIRMATION);
        }
    }

    /** Reads the account and fills in its balance; answers null, and says why, when there is nothing to pay. */
    private AccountBalance openBalanceDue(String accountId) {
        FileAnswer answer = terminal.openAccount(accountId);
        if (!answer.normal()) {
            reportFailure(answer, "Unable to lookup Account...");
            terminal.fillInBalance(BigDecimal.ZERO);
            return null;
        }
        AccountBalance balance = new AccountBalance(answer.record());
        terminal.fillInBalance(balance.amount());
        if (balance.amount().signum() <= 0) {
            report("You have nothing to pay...", ACCOUNT_ID);
            return null;
        }
        return balance;
    }

    /** No step stops the payment when it fails: the original reports it and goes on with the next one. */
    private void pay(String accountId, AccountBalance balance) {
        String cardNumber = cardOf(accountId);
        Transaction last = terminal.lastTransaction(problem -> report(problem, ACCOUNT_ID));
        Transaction payment = payment(last, cardNumber, balance.amount().remainder(AMOUNT_LIMIT));
        record(payment);
        FileAnswer saved = terminal.saveAccount(balance.less(payment.amount()).record());
        if (!saved.normal()) {
            reportFailure(saved, "Unable to Update Account...");
        }
        terminal.show(message, null);
    }

    private String cardOf(String accountId) {
        FileAnswer answer = terminal.readCardOf(accountId);
        if (!answer.normal()) {
            reportFailure(answer, "Unable to lookup XREF AIX file...");
        }
        return answer.record() == null ? "" : CrossReference.parse(answer.record()).cardNumber();
    }

    private Transaction payment(Transaction last, String cardNumber, BigDecimal amount) {
        String now = terminal.now().format(TIMESTAMP);
        return new Transaction(last.nextId(), "02", "0002", "POS TERM", "BILL PAYMENT - ONLINE", amount, "999999999",
                "BILL PAYMENT", "N/A", "N/A", cardNumber, now, now, last.filler());
    }

    private void record(Transaction payment) {
        FileAnswer answer = terminal.addTransaction(payment);
        switch (answer.response()) {
            case FileAnswer.NORMAL -> {
                terminal.clearFields();
                message = "Payment successful.  Your Transaction ID is " + payment.id() + ".";
                terminal.show(message, ACCOUNT_ID, Screen.GREEN);
            }
            case FileAnswer.DUPLICATE_KEY, FileAnswer.DUPLICATE_RECORD ->
                    report("Tran ID already exist...", ACCOUNT_ID);
            default -> {
                terminal.logFailure(answer);
                report("Unable to Add Bill pay Transaction...", ACCOUNT_ID);
            }
        }
    }

    private void reportFailure(FileAnswer answer, String unexpected) {
        if (answer.response() == FileAnswer.NOT_FOUND) {
            report("Account ID NOT found...", ACCOUNT_ID);
        } else {
            terminal.logFailure(answer);
            report(unexpected, ACCOUNT_ID);
        }
    }

    private void report(String problem, String cursor) {
        message = problem;
        terminal.show(message, cursor);
    }
}
