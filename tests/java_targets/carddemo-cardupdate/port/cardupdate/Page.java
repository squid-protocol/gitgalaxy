package com.gitgalaxy.modernized.cardupdate;

import com.gitgalaxy.modernized.online.FieldCheck;

import java.util.Map;

/**
 * What the update screen shows. A field with no value in {@code values} is not sent; {@code marked} fields are
 * pointed out to the user as {@code BLANK} or {@code WRONG}.
 */
public record Page(Stage stage, Map<Field, String> values, Map<Field, FieldCheck> marked, Field cursor,
        String message) {

    /** The fields of the screen, in the order they are read. */
    public enum Field { ACCOUNT, CARD_NUMBER, NAME, ACTIVE_STATUS, EXPIRY_MONTH, EXPIRY_YEAR, EXPIRY_DAY }
}
