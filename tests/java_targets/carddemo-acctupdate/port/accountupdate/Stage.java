package com.gitgalaxy.modernized.accountupdate;

/** How far the update of an account has come, and what the screen asks for next. */
public enum Stage {

    NO_ACCOUNT_YET('\0', Stage.SEARCH_PROMPT),
    SHOWN('S', "Update account details presented above."),
    CHANGES_REFUSED('E', "Update account details presented above."),
    TO_CONFIRM('N', "Changes validated.Press F5 to save"),
    SAVED('C', "Changes committed to database"),
    LOCK_FAILED('L', "Changes unsuccessful. Please try again"),
    SAVE_FAILED('F', "Changes unsuccessful. Please try again"),
    /** A code no program of CardDemo sets. */
    UNKNOWN('?', Stage.SEARCH_PROMPT);

    static final String SEARCH_PROMPT = "Enter or update id of account to update";

    private final char code;
    private final String prompt;

    Stage(char code, String prompt) {
        this.code = code;
        this.prompt = prompt;
    }

    static Stage of(char code) {
        if (code == ' ') {
            return NO_ACCOUNT_YET;
        }
        for (Stage stage : values()) {
            if (stage.code == code) {
                return stage;
            }
        }
        return UNKNOWN;
    }

    char code() {
        return code;
    }

    String prompt() {
        return prompt;
    }

    boolean isFinished() {
        return this == SAVED || this == LOCK_FAILED || this == SAVE_FAILED;
    }

    /** The user has typed changes: the screen keeps showing those. */
    boolean hasChanges() {
        return this == CHANGES_REFUSED || this == TO_CONFIRM || isFinished();
    }

    /** PF12 is offered: there are changes, and they are not saved. */
    public boolean canBeCancelled() {
        return hasChanges() && this != SAVED;
    }
}
