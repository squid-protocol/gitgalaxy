package com.gitgalaxy.modernized.mainmenu;

import com.gitgalaxy.modernized.online.Menu;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.Session;

import java.util.List;

/** The menu for ordinary users. One of its programs belongs to a module that not every region has. */
public final class MainMenu extends Menu {

    public static final String TRANSACTION = "CM00";
    public static final String PROGRAM = "COMEN01C";
    private static final String PENDING_AUTHORIZATIONS = "COPAUS0C";

    private static final List<Option> OPTIONS = List.of(
            new Option("Account View", "COACTVWC"),
            new Option("Account Update", "COACTUPC"),
            new Option("Credit Card List", "COCRDLIC"),
            new Option("Credit Card View", "COCRDSLC"),
            new Option("Credit Card Update", "COCRDUPC"),
            new Option("Transaction List", "COTRN00C"),
            new Option("Transaction View", "COTRN01C"),
            new Option("Transaction Add", "COTRN02C"),
            new Option("Transaction Reports", "CORPT00C"),
            new Option("Bill Payment", "COBIL00C"),
            new Option("Pending Authorization View", PENDING_AUTHORIZATIONS));

    /** What this menu needs beyond what every menu does. */
    public interface Terminal extends Menu.Terminal {

        boolean isInstalled(String program);
    }

    private final Terminal terminal;

    public MainMenu(Terminal terminal) {
        super(TRANSACTION, PROGRAM, OPTIONS, terminal);
        this.terminal = terminal;
    }

    @Override
    protected void start(Option option, Session session) {
        if (option.program().equals(PENDING_AUTHORIZATIONS) && !terminal.isInstalled(option.program())) {
            show("This option " + option.name() + " is not installed...", Screen.RED);
        } else {
            super.start(option, session);
        }
    }
}
