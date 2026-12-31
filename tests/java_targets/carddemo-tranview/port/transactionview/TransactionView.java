package com.gitgalaxy.modernized.transactionview;

import com.gitgalaxy.modernized.online.Conversation;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.ListPosition;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.Transaction;

/** Looks up one transaction by its id and shows all of it. */
public final class TransactionView implements Conversation {

    public static final String TRANSACTION = "CT01";
    public static final String PROGRAM = "COTRN01C";
    private static final String MAIN_MENU = "COMEN01C";
    private static final String TRANSACTION_LIST = "COTRN00C";
    private static final String TRANSACTION_ID = "TRNIDIN";

    /** What the lookup needs from outside. */
    public interface Terminal {

        String typedId();

        void fillInId(String id);

        void clearId();

        void clearDetails();

        void fillInDetails(Transaction transaction);

        /** Shows the screen with {@code message}, the cursor at {@code cursor} (null: where the map puts it). */
        void show(String message, String cursor);

        FileAnswer readTransaction(String id);

        void logFailure(FileAnswer answer);

        void leaveTo(String program, Session session);
    }

    private final Terminal terminal;

    public TransactionView(Terminal terminal) {
        this.terminal = terminal;
    }

    @Override
    public void open(Session session) {
        String selected = ListPosition.parse(session.more).selectedId;
        String message = "";
        if (!Text.isEmpty(selected)) {
            terminal.fillInId(selected);
            message = lookUp(selected);
            // the original sends the screen twice when it comes with a transaction
            terminal.show(message, TRANSACTION_ID);
        }
        terminal.show(message, TRANSACTION_ID);
    }

    @Override
    public void turn(Session session, String key) {
        switch (key) {
            case "ENTER" -> terminal.show(lookUp(terminal.typedId()), TRANSACTION_ID);
            case "PF3" -> terminal.leaveTo(Text.isEmpty(session.fromProgram) ? MAIN_MENU : session.fromProgram,
                    session);
            case "PF4" -> {
                terminal.clearId();
                terminal.clearDetails();
                terminal.show("", TRANSACTION_ID);
            }
            case "PF5" -> terminal.leaveTo(TRANSACTION_LIST, session);
            default -> terminal.show(Messages.INVALID_KEY, null);
        }
    }

    /** Fills in the transaction's details, or answers why it cannot. */
    private String lookUp(String id) {
        if (Text.isEmpty(id)) {
            return "Tran ID can NOT be empty...";
        }
        terminal.clearDetails();
        FileAnswer answer = terminal.readTransaction(id);
        switch (answer.response()) {
            case FileAnswer.NORMAL -> {
                terminal.fillInDetails(Transaction.parse(answer.record()));
                return "";
            }
            case FileAnswer.NOT_FOUND -> {
                return "Transaction ID NOT found...";
            }
            default -> {
                terminal.logFailure(answer);
                return "Unable to lookup Transaction...";
            }
        }
    }
}
