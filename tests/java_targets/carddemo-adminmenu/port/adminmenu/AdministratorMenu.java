package com.gitgalaxy.modernized.adminmenu;

import com.gitgalaxy.modernized.online.Menu;

import java.util.List;

/** The menu for administrators. */
public final class AdministratorMenu extends Menu {

    public static final String TRANSACTION = "CA00";
    public static final String PROGRAM = "COADM01C";

    private static final List<Option> OPTIONS = List.of(
            new Option("User List (Security)", "COUSR00C"),
            new Option("User Add (Security)", "COUSR01C"),
            new Option("User Update (Security)", "COUSR02C"),
            new Option("User Delete (Security)", "COUSR03C"),
            new Option("Transaction Type List/Update (Db2)", "COTRTLIC"),
            new Option("Transaction Type Maintenance (Db2)", "COTRTUPC"));

    public AdministratorMenu(Terminal terminal) {
        super(TRANSACTION, PROGRAM, OPTIONS, terminal);
    }
}
