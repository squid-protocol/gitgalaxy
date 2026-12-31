package com.gitgalaxy.modernized.online;

/**
 * Where the transaction list stands, and what was picked from it. The transaction screens and the bill payment keep it
 * after the shared part of the {@link Session}, in {@link Session#more}.
 */
public final class ListPosition extends PagePosition {

    private static final int ID = Transaction.ID_WIDTH;

    public String selection = " ";
    public String selectedId = " ".repeat(ID);

    /** The same layout for every program; {@code prefix} is what its COMMAREA object calls it, such as cdemoCt00. */
    public static String[] layout(String prefix) {
        return new String[] {prefix + "TrnidFirst:16", prefix + "TrnidLast:16", prefix + "PageNum:#8",
            prefix + "NextPageFlg:1", prefix + "TrnSelFlg:1", prefix + "TrnSelected:16"};
    }

    public ListPosition() {
        super(ID);
    }

    public static ListPosition parse(String more) {
        ListPosition position = new ListPosition();
        position.firstId = more.substring(0, 16);
        position.lastId = more.substring(16, 32);
        position.page = more.substring(32, 40);
        position.hasNextPage = more.substring(40, 41);
        position.selection = more.substring(41, 42);
        position.selectedId = more.substring(42, 58);
        return position;
    }

    /** A session that stands at the beginning of the list. */
    public static Session newSession() {
        Session session = new Session();
        session.more = new ListPosition().format();
        return session;
    }

    public String format() {
        return Text.fit(firstId, ID) + Text.fit(lastId, ID) + Text.fit(page, 8) + Text.fit(hasNextPage, 1)
                + Text.fit(selection, 1) + Text.fit(selectedId, ID);
    }
}
