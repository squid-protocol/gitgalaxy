package com.gitgalaxy.modernized.online;

/**
 * Where the user list stands, and what was picked from it. The user list, update and delete screens keep it after the
 * shared part of the {@link Session}, in {@link Session#more}.
 */
public final class UserListPosition extends PagePosition {

    public static final int ID_WIDTH = 8;

    public String selection = " ";
    public String selectedId = " ".repeat(ID_WIDTH);

    public UserListPosition() {
        super(ID_WIDTH);
    }

    /** The same layout for every program; {@code prefix} is what its COMMAREA object calls it, such as cdemoCu00. */
    public static String[] layout(String prefix) {
        return new String[] {prefix + "UsridFirst:8", prefix + "UsridLast:8", prefix + "PageNum:#8",
            prefix + "NextPageFlg:1", prefix + "UsrSelFlg:1", prefix + "UsrSelected:8"};
    }

    public static UserListPosition parse(String more) {
        UserListPosition position = new UserListPosition();
        position.firstId = more.substring(0, 8);
        position.lastId = more.substring(8, 16);
        position.page = more.substring(16, 24);
        position.hasNextPage = more.substring(24, 25);
        position.selection = more.substring(25, 26);
        position.selectedId = more.substring(26, 34);
        return position;
    }

    /** A session that stands at the beginning of the list. */
    public static Session newSession() {
        Session session = new Session();
        session.more = new UserListPosition().format();
        return session;
    }

    public String format() {
        return Text.fit(firstId, ID_WIDTH) + Text.fit(lastId, ID_WIDTH) + Text.fit(page, 8) + Text.fit(hasNextPage, 1)
                + Text.fit(selection, 1) + Text.fit(selectedId, ID_WIDTH);
    }
}
