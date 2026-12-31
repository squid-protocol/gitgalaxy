package com.gitgalaxy.modernized.signon;

import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.Messages;
import com.gitgalaxy.modernized.online.Session;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.User;

import java.util.Locale;

/** The sign-on rules: who the user is, and which menu they go to. */
public final class SignOn {

    public static final String TRANSACTION = "CC00";
    public static final String PROGRAM = "COSGN00C";
    private static final String ADMINISTRATOR_MENU = "COADM01C";
    private static final String USER_MENU = "COMEN01C";

    /** What the sign-on needs from outside. */
    public interface Terminal {

        /** What the user typed; both fields are as they were when nothing was. */
        Credentials receive();

        /** Shows the sign-on screen with {@code message}, the cursor at {@code cursor} (null: where the map puts it). */
        void show(String message, String cursor);

        /** Leaves the application with a last line of text. */
        void sayGoodbye(String message);

        FileAnswer readUser(String userId);

        /** Hands over to a menu; comes back only when it cannot be started. */
        void openMenu(String program, Session session);
    }

    public record Credentials(String userId, String password) { }

    private final Terminal terminal;
    private final Session session = new Session();

    public SignOn(Terminal terminal) {
        this.terminal = terminal;
    }

    /** One turn at the terminal. The session it answers goes to the next turn. */
    public Session turn(String key) {
        switch (key) {
            case "ENTER" -> signOn(terminal.receive());
            case "PF3" -> terminal.sayGoodbye(Messages.THANK_YOU);
            default -> terminal.show(Messages.INVALID_KEY, null);
        }
        return session;
    }

    private void signOn(Credentials typed) {
        String userId = typed.userId().toUpperCase(Locale.ROOT);
        String password = typed.password().toUpperCase(Locale.ROOT);
        session.userId = userId;
        if (Text.isEmpty(userId)) {
            terminal.show("Please enter User ID ...", "USERID");
        } else if (Text.isEmpty(password)) {
            terminal.show("Please enter Password ...", "PASSWD");
        } else {
            checkPassword(userId, password);
        }
    }

    private void checkPassword(String userId, String password) {
        FileAnswer answer = terminal.readUser(userId);
        switch (answer.response()) {
            case FileAnswer.NORMAL -> {
                User user = User.parse(answer.record());
                if (user.password().equals(password)) {
                    openMenu(user);
                } else {
                    terminal.show("Wrong Password. Try again ...", "PASSWD");
                }
            }
            case FileAnswer.NOT_FOUND -> terminal.show("User not found. Try again ...", "USERID");
            default -> terminal.show("Unable to verify the User ...", "USERID");
        }
    }

    private void openMenu(User user) {
        session.fromTransaction = TRANSACTION;
        session.fromProgram = PROGRAM;
        session.userType = user.type();
        session.firstEntry();
        terminal.openMenu(session.isAdministrator() ? ADMINISTRATOR_MENU : USER_MENU, session);
    }
}
