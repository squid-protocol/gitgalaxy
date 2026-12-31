package com.gitgalaxy.modernized.online;

/**
 * What CardDemo's screens hand to each other between tasks (copybook COCOM01Y). A screen's own additions follow the
 * shared part, in {@link #more}. Numbers are kept as their digits, because a caller may send something else.
 */
public final class Session {

    public static final int SHARED_WIDTH = 160;
    public static final String ADMINISTRATOR = "A";

    private static final String USER = "U";
    private static final String MENU_TRANSACTION = "CM00";
    private static final String MENU_PROGRAM = "COMEN01C";
    private static final String FIRST_ENTRY = "0";
    private static final String RE_ENTRY = "1";

    public String fromTransaction = " ".repeat(4);
    public String fromProgram = " ".repeat(8);
    public String toTransaction = " ".repeat(4);
    public String toProgram = " ".repeat(8);
    public String userId = " ".repeat(8);
    public String userType = " ";
    public String context = FIRST_ENTRY;
    public String customerId = "0".repeat(9);
    public String firstName = " ".repeat(25);
    public String middleName = " ".repeat(25);
    public String lastName = " ".repeat(25);
    public String accountId = "0".repeat(11);
    public String accountStatus = " ";
    public String cardNumber = "0".repeat(16);
    public String lastMap = " ".repeat(7);
    public String lastMapset = " ".repeat(7);
    public String more = "";

    /** The session in a COMMAREA of any length; what is missing at the end is spaces. */
    public static Session parse(String area, int width) {
        String text = Text.fit(area, width);
        Session session = new Session();
        session.fromTransaction = text.substring(0, 4);
        session.fromProgram = text.substring(4, 12);
        session.toTransaction = text.substring(12, 16);
        session.toProgram = text.substring(16, 24);
        session.userId = text.substring(24, 32);
        session.userType = text.substring(32, 33);
        session.context = text.substring(33, 34);
        session.customerId = text.substring(34, 43);
        session.firstName = text.substring(43, 68);
        session.middleName = text.substring(68, 93);
        session.lastName = text.substring(93, 118);
        session.accountId = text.substring(118, 129);
        session.accountStatus = text.substring(129, 130);
        session.cardNumber = text.substring(130, 146);
        session.lastMap = text.substring(146, 153);
        session.lastMapset = text.substring(153, 160);
        session.more = text.substring(SHARED_WIDTH);
        return session;
    }

    public String format() {
        return Text.fit(fromTransaction, 4) + Text.fit(fromProgram, 8) + Text.fit(toTransaction, 4)
                + Text.fit(toProgram, 8) + Text.fit(userId, 8) + Text.fit(userType, 1) + Text.fit(context, 1)
                + Text.fit(customerId, 9) + Text.fit(firstName, 25) + Text.fit(middleName, 25)
                + Text.fit(lastName, 25) + Text.fit(accountId, 11) + Text.fit(accountStatus, 1)
                + Text.fit(cardNumber, 16) + Text.fit(lastMap, 7) + Text.fit(lastMapset, 7) + more;
    }

    /** Addresses the session to {@code program}, whose first turn comes next, from the screen that is being left. */
    public Session handOver(String program, String leavingTransaction, String leavingProgram) {
        toProgram = Text.fit(program, 8);
        fromTransaction = leavingTransaction;
        fromProgram = leavingProgram;
        firstEntry();
        return this;
    }

    public boolean isAdministrator() {
        return ADMINISTRATOR.equals(userType);
    }

    public boolean isReEntry() {
        return RE_ENTRY.equals(context);
    }

    public boolean isFirstEntry() {
        return FIRST_ENTRY.equals(context);
    }

    /**
     * Addresses the session to the program that started this one, or to the main menu when none did.
     * {@code transaction}, {@code program}, {@code map} and {@code mapset} are the screen that is left.
     */
    public void backToCaller(String transaction, String program, String map, String mapset) {
        toTransaction = Text.isEmpty(fromTransaction) ? MENU_TRANSACTION : fromTransaction;
        toProgram = Text.isEmpty(fromProgram) ? MENU_PROGRAM : fromProgram;
        leave(transaction, program, map, mapset);
    }

    /** Marks the screen that is left. An administrator goes on as a user: the programs set the type every time. */
    public void leave(String transaction, String program, String map, String mapset) {
        fromTransaction = transaction;
        fromProgram = program;
        userType = USER;
        firstEntry();
        lastMap = map;
        lastMapset = mapset;
    }

    public void firstEntry() {
        context = FIRST_ENTRY;
    }

    public void reEntry() {
        context = RE_ENTRY;
    }
}
