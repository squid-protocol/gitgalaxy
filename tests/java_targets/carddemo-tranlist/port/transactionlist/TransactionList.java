package com.gitgalaxy.modernized.transactionlist;

import com.gitgalaxy.modernized.online.Conversation;
import com.gitgalaxy.modernized.online.ListPosition;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Pager;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.Transaction;

import java.util.List;
import java.util.Set;

/** The list of transactions: pages of ten in the order of their ids, and the way to the screen that shows one. */
public final class TransactionList implements Conversation {

    public static final String TRANSACTION = "CT00";
    public static final String PROGRAM = "COTRN00C";
    private static final String MAIN_MENU = "COMEN01C";
    private static final String TRANSACTION_VIEW = "COTRN01C";
    private static final Set<String> KEYS_THAT_LIST_ALL = Set.of("ENTER", "PF3", "PF7");

    /** A row of the list as it came back from the terminal: what was typed in front of it, and its transaction. */
    public record Row(String action, String transactionId) { }

    /** What the list needs beyond its pages. */
    public interface Terminal extends Pager.Terminal {

        List<Row> rows();

        /** The id the user asked to start from. */
        String typedSearch();

        /** The key that started the task. */
        String key();

        void leaveTo(String program, Session session);
    }

    private final Terminal terminal;

    public TransactionList(Terminal terminal) {
        this.terminal = terminal;
    }

    /** Lists the first page; the screen is then sent once more. */
    @Override
    public void open(Session session) {
        ListPosition position = ListPosition.parse(session.more);
        Pager pager = pager(position);
        choose(session, position, pager);
        pager.showAgain();
        session.more = position.format();
    }

    @Override
    public void turn(Session session, String key) {
        ListPosition position = ListPosition.parse(session.more);
        Pager pager = pager(position);
        switch (key) {
            case "ENTER" -> choose(session, position, pager);
            case "PF3" -> terminal.leaveTo(MAIN_MENU, session);
            case "PF7" -> pager.showPreviousPage();
            case "PF8" -> pager.showNextPage();
            default -> terminal.show(Messages.INVALID_KEY);
        }
        session.more = position.format();
    }

    private Pager pager(ListPosition position) {
        return new Pager(terminal, position, Transaction.ID_WIDTH, "Unable to lookup transaction...");
    }

    /** Shows the transaction of the first row with something typed in front of it; without one, lists again. */
    private void choose(Session session, ListPosition position, Pager pager) {
        Row chosen = terminal.rows().stream().filter(row -> !Text.isEmpty(row.action())).findFirst()
                .orElse(new Row("", ""));
        position.selection = chosen.action();
        position.selectedId = chosen.transactionId();
        if (!Text.isEmpty(chosen.action()) && !Text.isEmpty(chosen.transactionId())) {
            if (chosen.action().equalsIgnoreCase("S")) {
                session.more = position.format();
                terminal.leaveTo(TRANSACTION_VIEW, session);
            }
            pager.remark("Invalid selection. Valid value is S");
        }
        listFrom(terminal.typedSearch(), pager);
    }

    private void listFrom(String search, Pager pager) {
        if (Text.isEmpty(search) || search.matches("[0-9]+")) {
            // a user who came here with another key, such as PF5, does not see the first record
            pager.showFirstPage(search, !KEYS_THAT_LIST_ALL.contains(terminal.key()));
        } else {
            pager.remark("Tran ID must be Numeric ...");
            pager.showAgain();
            pager.startOnly(" ".repeat(Transaction.ID_WIDTH));
        }
    }
}
