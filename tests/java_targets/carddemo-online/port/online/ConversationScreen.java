package com.gitgalaxy.modernized.online;

/** The screen of a {@link Conversation}, and the CICS side every such program has in common. */
public abstract class ConversationScreen {

    private static final String SIGN_ON = "COSGN00C";

    protected final OnlineTask online;
    protected final Screen screen = new Screen();
    private final ScreenMap map;
    private final String transaction;
    private final String program;

    protected ConversationScreen(OnlineTask online, ScreenMap map, String transaction, String program) {
        this.online = online;
        this.map = map;
        this.transaction = transaction;
        this.program = program;
    }

    /** Runs one task; a user without a session has to sign on, and goes there with {@code unknown}. */
    public void run(Conversation conversation, Session unknown) {
        if (online.isFirst()) {
            leaveTo(SIGN_ON, unknown);
        }
        Session session = online.session();
        if (session.isReEntry()) {
            map.receive(online, screen);
            conversation.turn(session, online.key());
        } else {
            session.reEntry();
            screen.clear();
            conversation.open(session);
        }
        online.returnTo(transaction, session);
    }

    /** The key that started this task; on a first turn, the one the user left the previous screen with. */
    public String key() {
        return online.key();
    }

    /** Shows the screen with {@code message}, the cursor at {@code cursor} too (null: no further field). */
    public void show(String message, String cursor) {
        send(message, cursor, "ERASE", "CURSOR");
    }

    /** The same, with the message in {@code colour}, which later messages of this task keep. */
    public void show(String message, String cursor, char colour) {
        screen.colour("ERRMSG", colour);
        show(message, cursor);
    }

    /** Puts the cursor at {@code field} from the next time the screen is shown. */
    public void cursorAt(String field) {
        screen.cursorAt(field);
    }

    protected final void send(String message, String cursor, String... options) {
        screen.header(transaction, program, online.now());
        screen.set("ERRMSG", message);
        if (cursor != null) {
            screen.cursorAt(cursor);
        }
        map.send(online, screen, options);
    }

    /** Hands the user over to {@code program} for good. */
    public void leaveTo(String nextProgram, Session session) {
        online.transferTo(nextProgram, session.handOver(nextProgram, transaction, program));
    }

    public void logFailure(FileAnswer answer) {
        online.logFailure(answer);
    }
}
