package com.gitgalaxy.modernized.userdelete;

import com.gitgalaxy.modernized.online.FileAnswer;
import com.gitgalaxy.modernized.online.RequiredField;
import com.gitgalaxy.modernized.online.Screen;
import com.gitgalaxy.modernized.online.Text;
import com.gitgalaxy.modernized.online.User;
import com.gitgalaxy.modernized.online.UserEditor;

/** Deleting a user. */
public final class UserDelete extends UserEditor {

    public static final String TRANSACTION = "CU03";
    public static final String PROGRAM = "COUSR03C";

    /** What the delete needs beyond the lookup. */
    public interface Terminal extends UserEditor.Terminal {

        /** Deletes the user that was read last. */
        FileAnswer delete(String id);
    }

    private final Terminal terminal;

    public UserDelete(Terminal terminal) {
        super(terminal, "Press PF5 key to delete this user ...");
        this.terminal = terminal;
    }

    @Override
    protected void change() {
        String id = terminal.typedUser().id();
        if (Text.isEmpty(id)) {
            showMissing(new RequiredField(ID_FIELD, "User ID", id));
            return;
        }
        terminal.cursorAt(ID_FIELD);
        // a user that could not be read is still deleted; the file then refuses it
        read(id);
        FileAnswer answer = terminal.delete(id);
        if (answer.normal()) {
            terminal.fillIn(User.withId(""));
            show("User " + User.withId(id).shortId() + " has been deleted ...", null, Screen.GREEN);
        } else {
            showFailure(answer, "Unable to Update User...");
        }
    }
}
