package com.gitgalaxy.modernized.online;

/** What an edit found in a field the user filled in, or did not. */
public enum FieldCheck {
    VALID, BLANK, WRONG;

    /** Checks a number that must fill its field; zeros count as nothing typed. */
    public static FieldCheck number(String typed) {
        if (Text.isEmpty(typed) || Text.isZeros(typed)) {
            return BLANK;
        }
        return Text.isNumeric(typed) ? VALID : WRONG;
    }
}
