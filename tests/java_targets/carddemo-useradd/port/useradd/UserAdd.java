package com.gitgalaxy.modernized.useradd;

import com.gitgalaxy.modernized.online.Conversation;
import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.RequiredField;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.User;

/** Adding a user: every field has to be filled in, and the id has to be new. */
public final class UserAdd implements Conversation {

    public static final String TRANSACTION = "CU01";
    public static final String PROGRAM = "COUSR01C";
    public static final String ID_FIELD = "USERID";
    private static final String FIRST_NAME_FIELD = "FNAME";
    private static final String ADMINISTRATOR_MENU = "COADM01C";

    /** What adding a user needs from outside. */
    public interface Terminal {

        User typedUser();

        void fillIn(User user);

        /** Shows the screen with {@code message}, the cursor at {@code cursor}. */
        void show(String message, String cursor);

        void show(String message, String cursor, char colour);

        /** Puts the cursor at {@code field} from the next time the screen is shown. */
        void cursorAt(String field);

        FileAnswer add(User user);

        void leaveTo(String program, Session session);
    }

    private final Terminal terminal;

    public UserAdd(Terminal terminal) {
        this.terminal = terminal;
    }

    @Override
    public void open(Session session) {
        terminal.show("", FIRST_NAME_FIELD);
    }

    @Override
    public void turn(Session session, String key) {
        switch (key) {
            case "ENTER" -> addTyped(terminal.typedUser());
            case "PF3" -> terminal.leaveTo(ADMINISTRATOR_MENU, session);
            case "PF4" -> {
                clear();
                terminal.show("", FIRST_NAME_FIELD);
            }
            default -> terminal.show(Messages.INVALID_KEY, FIRST_NAME_FIELD);
        }
    }

    private void addTyped(User user) {
        RequiredField.firstEmpty(
                new RequiredField(FIRST_NAME_FIELD, "First Name", user.firstName()),
                new RequiredField("LNAME", "Last Name", user.lastName()),
                new RequiredField(ID_FIELD, "User ID", user.id()),
                new RequiredField("PASSWD", "Password", user.password()),
                new RequiredField("USRTYPE", "User Type", user.type()))
                .ifPresentOrElse(empty -> terminal.show(empty.message(), empty.name()), () -> add(user));
    }

    private void add(User user) {
        terminal.cursorAt(FIRST_NAME_FIELD);
        switch (terminal.add(user).response()) {
            case FileAnswer.NORMAL -> {
                clear();
                terminal.show("User " + user.shortId() + " has been added ...", FIRST_NAME_FIELD, Screen.GREEN);
            }
            case FileAnswer.DUPLICATE_KEY, FileAnswer.DUPLICATE_RECORD ->
                    terminal.show("User ID already exist...", ID_FIELD);
            default -> terminal.show("Unable to Add User...", FIRST_NAME_FIELD);
        }
    }

    private void clear() {
        terminal.fillIn(User.withId(""));
    }
}
