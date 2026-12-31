package com.gitgalaxy.modernized.online;

/** What the update and the delete screen share: a user is looked up first, and changed with a second key. */
public abstract class UserEditor implements Conversation {

    public static final String ID_FIELD = "USRIDIN";
    protected static final String NAME_FIELD = "FNAME";
    private static final String ADMINISTRATOR_MENU = "COADM01C";

    /** What the two screens need from outside. */
    public interface Terminal {

        User typedUser();

        void fillIn(User user);

        /** Shows the screen; the cursor goes to {@code cursor} too (null: no further field). */
        void show(String message, String cursor);

        void show(String message, String cursor, char colour);

        /** Puts the cursor at {@code field} from the next time the screen is shown. */
        void cursorAt(String field);

        FileAnswer readForUpdate(String id);

        void logFailure(FileAnswer answer);

        void leaveTo(String program, Session session);
    }

    private final Terminal terminal;
    private final String lookedUpMessage;
    private String lastMessage = "";

    protected UserEditor(Terminal terminal, String lookedUpMessage) {
        this.terminal = terminal;
        this.lookedUpMessage = lookedUpMessage;
    }

    /** Looks up the user picked from the list, if any. The screen is then sent once more, as it stands. */
    @Override
    public final void open(Session session) {
        String picked = UserListPosition.parse(session.more).selectedId;
        if (!Text.isEmpty(picked)) {
            terminal.fillIn(User.withId(picked));
            lookUp();
        }
        show(lastMessage, ID_FIELD);
    }

    @Override
    public final void turn(Session session, String key) {
        switch (key) {
            case "ENTER" -> lookUp();
            case "PF3" -> {
                beforeGoingBack();
                goBack(session);
            }
            case "PF4" -> {
                terminal.fillIn(User.withId(""));
                show("", ID_FIELD);
            }
            case "PF5" -> change();
            case "PF12" -> terminal.leaveTo(ADMINISTRATOR_MENU, session);
            default -> show(Messages.INVALID_KEY, null);
        }
    }

    /** What PF3 does before it leaves the screen. */
    protected void beforeGoingBack() {
    }

    /** Carries out the change the screen is for. */
    protected abstract void change();

    private void goBack(Session session) {
        boolean unknown = Text.isEmpty(session.fromProgram);
        terminal.leaveTo(unknown ? ADMINISTRATOR_MENU : session.fromProgram, session);
    }

    private void lookUp() {
        String id = terminal.typedUser().id();
        if (Text.isEmpty(id)) {
            showMissing(new RequiredField(ID_FIELD, "User ID", id));
            return;
        }
        terminal.fillIn(User.withId(id));
        terminal.cursorAt(ID_FIELD);
        FileAnswer answer = read(id);
        if (answer.normal()) {
            terminal.fillIn(User.parse(answer.record()));
            show(lastMessage, null);
        }
    }

    /** Reads the user to change them, and says on the screen how that went. */
    protected final FileAnswer read(String id) {
        FileAnswer answer = terminal.readForUpdate(id);
        if (answer.normal()) {
            show(lookedUpMessage, null, Screen.NEUTRAL);
        } else {
            showFailure(answer, "Unable to lookup User...");
        }
        return answer;
    }

    protected final void showMissing(RequiredField field) {
        show(field.message(), field.name());
    }

    protected final void showFailure(FileAnswer answer, String message) {
        if (answer.response() == FileAnswer.NOT_FOUND) {
            show("User ID NOT found...", ID_FIELD);
        } else {
            terminal.logFailure(answer);
            show(message, NAME_FIELD);
        }
    }

    protected final void show(String message, String cursor) {
        lastMessage = message;
        terminal.show(message, cursor);
    }

    protected final void show(String message, String cursor, char colour) {
        lastMessage = message;
        terminal.show(message, cursor, colour);
    }
}
