package com.gitgalaxy.modernized.cardupdate;

/** How far the update of a card has come, and what the screen asks for next. */
public enum Stage {

    NO_CARD_YET('\0', "Please enter Account and Card Number"),
    SHOWN('S', "Details of selected card shown above"),
    CHANGES_REFUSED('E', "Update card details presented above."),
    TO_CONFIRM('N', "Changes validated.Press F5 to save"),
    SAVED('C', "Changes committed to database"),
    LOCK_FAILED('L', "Changes unsuccessful. Please try again"),
    SAVE_FAILED('F', "Changes unsuccessful. Please try again"),
    /** A code no program of CardDemo sets. */
    UNKNOWN('?', "");

    private final char code;
    private final String prompt;

    Stage(char code, String prompt) {
        this.code = code;
        this.prompt = prompt;
    }

    static Stage of(char code) {
        if (code == ' ') {
            return NO_CARD_YET;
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

    public String prompt() {
        return prompt;
    }

    boolean isFinished() {
        return this == SAVED || this == LOCK_FAILED || this == SAVE_FAILED;
    }
}
