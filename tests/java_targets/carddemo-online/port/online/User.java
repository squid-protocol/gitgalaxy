package com.gitgalaxy.modernized.online;

/** A record of the user security file (copybook CSUSR01Y). Every field is at its full width. */
public record User(String id, String firstName, String lastName, String password, String type, String filler) {

    /** A user of whom no more than the id is known. */
    public static User withId(String id) {
        return new User(id, "", "", "", "", "");
    }

    public static User parse(String record) {
        return new User(record.substring(0, 8), record.substring(8, 28), record.substring(28, 48),
                record.substring(48, 56), record.substring(56, 57), record.substring(57, 80));
    }

    /** The id as the messages show it: up to its first space. */
    public String shortId() {
        int space = id.indexOf(' ');
        return space < 0 ? id : id.substring(0, space);
    }

    public String format() {
        return Text.fit(id, 8) + Text.fit(firstName, 20) + Text.fit(lastName, 20) + Text.fit(password, 8)
                + Text.fit(type, 1) + Text.fit(filler, 23);
    }
}
