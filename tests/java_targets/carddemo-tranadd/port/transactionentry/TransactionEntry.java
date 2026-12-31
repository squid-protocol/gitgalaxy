package com.gitgalaxy.modernized.transactionentry;

import com.gitgalaxy.modernized.online.Conversation;
import com.gitgalaxy.modernized.online.CrossReference;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.ListPosition;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Rejection;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.Transaction;

import java.math.BigDecimal;
import java.util.function.Consumer;

/** Checks a transaction typed on the screen and, once the user has confirmed it, adds it to the file. */
public final class TransactionEntry implements Conversation {

    public static final String TRANSACTION = "CT02";
    public static final String PROGRAM = "COTRN02C";
    private static final String MAIN_MENU = "COMEN01C";
    private static final String ACCOUNT_ID = "ACTIDIN";
    private static final String CARD_NUMBER = "CARDNIN";

    /** What the entry needs from outside. */
    public interface Terminal {

        String typedAccountId();

        String typedCardNumber();

        TransactionForm typedTransaction();

        String typedConfirmation();

        void fillInAccountId(String accountId);

        void fillInCardNumber(String cardNumber);

        void fillInAmount(BigDecimal amount);

        void fillInTransaction(Transaction transaction);

        void clearFields();

        void cursorAt(String field);

        /** Shows the screen with {@code message}, the cursor at {@code cursor} (null: where the map puts it). */
        void show(String message, String cursor);

        /** The same, with the message in {@code colour}. */
        void show(String message, String cursor, char colour);

        FileAnswer readCardOf(String accountId);

        FileAnswer readAccountOf(String cardNumber);

        /** The transaction with the highest id; {@code report} is told what goes wrong. */
        Transaction lastTransaction(Consumer<String> report);

        FileAnswer addTransaction(Transaction transaction);

        /** Whether {@code date}, as {@code YYYY-MM-DD}, exists. */
        boolean isDate(String date);

        void logFailure(FileAnswer answer);

        void leaveTo(String program, Session session);
    }

    private final Terminal terminal;

    public TransactionEntry(Terminal terminal) {
        this.terminal = terminal;
    }

    @Override
    public void open(Session session) {
        String selectedCard = ListPosition.parse(session.more).selectedId;
        if (Text.isEmpty(selectedCard)) {
            terminal.show("", ACCOUNT_ID);
        } else {
            terminal.cursorAt(ACCOUNT_ID);
            terminal.fillInCardNumber(selectedCard);
            answer(this::enter);
        }
    }

    @Override
    public void turn(Session session, String key) {
        switch (key) {
            case "ENTER" -> answer(this::enter);
            case "PF3" -> terminal.leaveTo(Text.isEmpty(session.fromProgram) ? MAIN_MENU : session.fromProgram,
                    session);
            case "PF4" -> {
                terminal.clearFields();
                terminal.show("", ACCOUNT_ID);
            }
            case "PF5" -> answer(this::copyLastTransaction);
            default -> terminal.show(Messages.INVALID_KEY, null);
        }
    }

    private void answer(Runnable request) {
        try {
            request.run();
        } catch (Rejection rejection) {
            terminal.show(rejection.getMessage(), rejection.field);
        }
    }

    private void copyLastTransaction() {
        findCardAndAccount();
        terminal.fillInTransaction(lastTransaction());
        enter();
    }

    private void enter() {
        findCardAndAccount();
        checkTransaction(terminal.typedTransaction());
        switch (terminal.typedConfirmation()) {
            case "Y", "y" -> add(terminal.typedTransaction());
            case "N", "n", " ", "\0" -> throw new Rejection("Confirm to add this transaction...", "CONFIRM");
            default -> throw new Rejection("Invalid value. Valid values are (Y/N)...", "CONFIRM");
        }
    }

    /** The user gives an account or a card; the other one is looked up. An account counts first. */
    private void findCardAndAccount() {
        String accountId = terminal.typedAccountId();
        String cardNumber = terminal.typedCardNumber();
        if (!Text.isEmpty(accountId)) {
            requireNumeric(accountId, "Account ID", ACCOUNT_ID);
            FileAnswer answer = terminal.readCardOf(accountId);
            requireFound(answer, "Account ID NOT found...", "Unable to lookup Acct in XREF AIX file...", ACCOUNT_ID);
            terminal.fillInCardNumber(CrossReference.parse(answer.record()).cardNumber());
        } else if (!Text.isEmpty(cardNumber)) {
            requireNumeric(cardNumber, "Card Number", CARD_NUMBER);
            FileAnswer answer = terminal.readAccountOf(cardNumber);
            requireFound(answer, "Card Number NOT found...", "Unable to lookup Card # in XREF file...", CARD_NUMBER);
            terminal.fillInAccountId(CrossReference.parse(answer.record()).accountId());
        } else {
            throw new Rejection("Account or Card Number must be entered...", ACCOUNT_ID);
        }
    }

    private void requireFound(FileAnswer answer, String notFound, String unexpected, String field) {
        if (answer.response() == FileAnswer.NOT_FOUND) {
            throw new Rejection(notFound, field);
        }
        if (!answer.normal()) {
            terminal.logFailure(answer);
            throw new Rejection(unexpected, field);
        }
    }

    private void checkTransaction(TransactionForm form) {
        requireEntered(form.type(), "Type CD", "TTYPCD");
        requireEntered(form.category(), "Category CD", "TCATCD");
        requireEntered(form.source(), "Source", "TRNSRC");
        requireEntered(form.description(), "Description", "TDESC");
        requireEntered(form.amount(), "Amount", "TRNAMT");
        requireEntered(form.originated(), "Orig Date", "TORIGDT");
        requireEntered(form.processed(), "Proc Date", "TPROCDT");
        requireEntered(form.merchantId(), "Merchant ID", "MID");
        requireEntered(form.merchantName(), "Merchant Name", "MNAME");
        requireEntered(form.merchantCity(), "Merchant City", "MCITY");
        requireEntered(form.merchantZip(), "Merchant Zip", "MZIP");

        requireNumeric(form.type(), "Type CD", "TTYPCD");
        requireNumeric(form.category(), "Category CD", "TCATCD");
        requireFormat(form.amount(), "[-+][0-9]{8}\\.[0-9]{2}", "Amount should be in format -99999999.99", "TRNAMT");
        requireFormat(form.originated(), "[0-9]{4}-[0-9]{2}-[0-9]{2}", "Orig Date should be in format YYYY-MM-DD",
                "TORIGDT");
        requireFormat(form.processed(), "[0-9]{4}-[0-9]{2}-[0-9]{2}", "Proc Date should be in format YYYY-MM-DD",
                "TPROCDT");
        terminal.fillInAmount(new BigDecimal(form.amount()));
        requireDate(form.originated(), "Orig Date", "TORIGDT");
        requireDate(form.processed(), "Proc Date", "TPROCDT");
        requireNumeric(form.merchantId(), "Merchant ID", "MID");
    }

    private static void requireEntered(String value, String name, String field) {
        if (Text.isEmpty(value)) {
            throw new Rejection(name + " can NOT be empty...", field);
        }
    }

    private static void requireNumeric(String value, String name, String field) {
        requireFormat(value, "[0-9]+", name + " must be Numeric...", field);
    }

    private static void requireFormat(String value, String format, String message, String field) {
        if (!value.matches(format)) {
            throw new Rejection(message, field);
        }
    }

    private void requireDate(String value, String name, String field) {
        if (!terminal.isDate(value)) {
            throw new Rejection(name + " - Not a valid date...", field);
        }
    }

    private Transaction lastTransaction() {
        return terminal.lastTransaction(problem -> {
            throw new Rejection(problem, ACCOUNT_ID);
        });
    }

    private void add(TransactionForm form) {
        Transaction last = lastTransaction();
        Transaction added = new Transaction(last.nextId(), form.type(), form.category(), form.source(),
                form.description(), new BigDecimal(form.amount()), form.merchantId(), form.merchantName(),
                form.merchantCity(), form.merchantZip(), terminal.typedCardNumber(), form.originated(),
                form.processed(), last.filler());
        FileAnswer answer = terminal.addTransaction(added);
        switch (answer.response()) {
            case FileAnswer.NORMAL -> {
                terminal.clearFields();
                terminal.show("Transaction added successfully.  Your Tran ID is " + added.id() + ".", ACCOUNT_ID,
                        Screen.GREEN);
            }
            case FileAnswer.DUPLICATE_KEY, FileAnswer.DUPLICATE_RECORD ->
                    throw new Rejection("Tran ID already exist...", ACCOUNT_ID);
            default -> {
                terminal.logFailure(answer);
                throw new Rejection("Unable to Add Transaction...", ACCOUNT_ID);
            }
        }
    }
}
