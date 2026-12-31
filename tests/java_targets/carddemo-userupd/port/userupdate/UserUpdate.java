package com.gitgalaxy.modernized.userupdate;

import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.RequiredField;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.User;
import com.gitgalaxy.modernized.online.UserEditor;

import java.util.Optional;

/** Changing a user's name, password or type. */
public final class UserUpdate extends UserEditor {

    public static final String TRANSACTION = "CU02";
    public static final String PROGRAM = "COUSR02C";

    /** What the update needs beyond the lookup. */
    public interface Terminal extends UserEditor.Terminal {

        FileAnswer rewrite(User user);
    }

    private final Terminal terminal;

    public UserUpdate(Terminal terminal) {
        super(terminal, "Press PF5 key to save your updates ...");
        this.terminal = terminal;
    }

    /** Going back saves too; it leaves whether or not that worked. */
    @Override
    protected void beforeGoingBack() {
        change();
    }

    @Override
    protected void change() {
        User typed = terminal.typedUser();
        Optional<RequiredField> empty = RequiredField.firstEmpty(
                new RequiredField(ID_FIELD, "User ID", typed.id()),
                new RequiredField(NAME_FIELD, "First Name", typed.firstName()),
                new RequiredField("LNAME", "Last Name", typed.lastName()),
                new RequiredField("PASSWD", "Password", typed.password()),
                new RequiredField("USRTYPE", "User Type", typed.type()));
        if (empty.isPresent()) {
            showMissing(empty.get());
            return;
        }
        terminal.cursorAt(NAME_FIELD);
        FileAnswer answer = read(typed.id());
        // a user that could not be read is still written; the file then refuses it
        User stored = answer.normal() ? User.parse(answer.record()) : User.withId(typed.id());
        User changed = new User(stored.id(), typed.firstName(), typed.lastName(), typed.password(), typed.type(),
                stored.filler());
        if (changed.equals(stored)) {
            show("Please modify to update ...", null, Screen.RED);
        } else {
            rewrite(changed);
        }
    }

    private void rewrite(User user) {
        FileAnswer answer = terminal.rewrite(user);
        if (answer.normal()) {
            show("User " + user.shortId() + " has been updated ...", null, Screen.GREEN);
        } else {
            showFailure(answer, "Unable to Update User...");
        }
    }
}
