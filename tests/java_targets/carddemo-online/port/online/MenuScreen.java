package com.gitgalaxy.modernized.online;

import java.util.List;

/** The screen of a {@link Menu}: up to twelve option lines, and the field the number is typed in. */
public abstract class MenuScreen extends ConversationScreen implements Menu.Terminal {

    protected MenuScreen(OnlineTask online, ScreenMap map, String transaction, String program) {
        super(online, map, transaction, program);
    }

    /** Runs one task of {@code menu}; a user without a session has to sign on. */
    public void run(Menu menu) {
        Session session = new Session();
        if (online.isFirst()) {
            session.fromProgram = Menu.SIGN_ON;
            menu.signOn(session);
            online.returnTo(menu.transaction, session);
        }
        run(menu, session);
    }

    @Override
    public String typedOption() {
        return screen.get("OPTION", 2);
    }

    @Override
    public void echoOption(String number) {
        screen.set("OPTION", number);
    }

    @Override
    public void show(List<String> options, String message) {
        for (int i = 0; i < options.size(); i++) {
            screen.set("OPTN" + Text.digits(i + 1L, 3), options.get(i));
        }
        send(message, null, "ERASE");
    }

    @Override
    public void show(List<String> options, String message, char colour) {
        screen.colour("ERRMSG", colour);
        show(options, message);
    }
}
