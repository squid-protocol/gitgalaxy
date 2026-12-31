package com.gitgalaxy.modernized.online;

/** A screen with the fields of one user, and the user file behind it. The delete screen has no password field. */
public class UserScreen extends ConversationScreen {

    private final CardDemoFile<?> users;
    private final String idField;

    public UserScreen(OnlineTask online, ScreenMap map, String transaction, String program, CardDemoFile<?> users,
            String idField) {
        super(online, map, transaction, program);
        this.users = users;
        this.idField = idField;
    }

    public User typedUser() {
        return new User(screen.get(idField, 8), screen.get("FNAME", 20), screen.get("LNAME", 20),
                screen.get("PASSWD", 8), screen.get("USRTYPE", 1), "");
    }

    public void fillIn(User user) {
        screen.set(idField, user.id());
        screen.set("FNAME", user.firstName());
        screen.set("LNAME", user.lastName());
        screen.set("PASSWD", user.password());
        screen.set("USRTYPE", user.type());
    }

    public FileAnswer add(User user) {
        return online.write(users, user.id(), user.format());
    }

    public FileAnswer readForUpdate(String id) {
        return online.readForUpdate(users, id);
    }

    public FileAnswer rewrite(User user) {
        return online.rewrite(users, user.format());
    }

    /** Deletes the user that {@link #readForUpdate} read. */
    public FileAnswer delete(String id) {
        return online.deleteHeld(users, id);
    }
}
