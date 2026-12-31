package com.gitgalaxy.modernized.userlist;

import com.gitgalaxy.modernized.online.Conversation;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Pager;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.UserListPosition;

import java.util.List;
import java.util.Set;

/** The list of users: pages of ten, and the way to the screens that update or delete one of them. */
public final class UserList implements Conversation {

    public static final String TRANSACTION = "CU00";
    public static final String PROGRAM = "COUSR00C";
    private static final String UPDATE = "COUSR02C";
    private static final String DELETE = "COUSR03C";
    private static final String ADMINISTRATOR_MENU = "COADM01C";
    private static final Set<String> KEYS_THAT_LIST_ALL = Set.of("ENTER", "PF3", "PF7");

    /** A row of the list as it came back from the terminal: what was typed in front of it, and its user. */
    public record Row(String action, String userId) { }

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

    public UserList(Terminal terminal) {
        this.terminal = terminal;
    }

    /** Lists the first page; the screen is then sent once more. */
    @Override
    public void open(Session session) {
        UserListPosition position = UserListPosition.parse(session.more);
        Pager pager = pager(position);
        choose(session, position, pager);
        pager.showAgain();
        session.more = position.format();
    }

    @Override
    public void turn(Session session, String key) {
        UserListPosition position = UserListPosition.parse(session.more);
        Pager pager = pager(position);
        switch (key) {
            case "ENTER" -> choose(session, position, pager);
            case "PF3" -> terminal.leaveTo(ADMINISTRATOR_MENU, session);
            case "PF7" -> pager.showPreviousPage();
            case "PF8" -> pager.showNextPage();
            default -> terminal.show(Messages.INVALID_KEY);
        }
        session.more = position.format();
    }

    private Pager pager(UserListPosition position) {
        return new Pager(terminal, position, UserListPosition.ID_WIDTH, "Unable to lookup User...");
    }

    /** Goes to the screen for the first row with something typed in front of it; without one, lists again. */
    private void choose(Session session, UserListPosition position, Pager pager) {
        Row chosen = terminal.rows().stream().filter(row -> !Text.isEmpty(row.action())).findFirst()
                .orElse(new Row("", ""));
        position.selection = chosen.action();
        position.selectedId = chosen.userId();
        if (!Text.isEmpty(chosen.action()) && !Text.isEmpty(chosen.userId())) {
            session.more = position.format();
            switch (chosen.action()) {
                case "U", "u" -> terminal.leaveTo(UPDATE, session);
                case "D", "d" -> terminal.leaveTo(DELETE, session);
                default -> pager.remark("Invalid selection. Valid values are U and D");
            }
        }
        // a user who came here with another key, such as PF5, does not see the first record
        pager.showFirstPage(terminal.typedSearch(), !KEYS_THAT_LIST_ALL.contains(terminal.key()));
    }
}
