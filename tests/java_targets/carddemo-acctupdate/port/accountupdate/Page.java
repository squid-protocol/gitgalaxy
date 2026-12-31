package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.FieldCheck;

import java.util.Map;

/**
 * What the update screen shows. A field with no value in {@code values} is not sent; {@code marked} fields are
 * pointed out to the user as {@code BLANK} or {@code WRONG}.
 */
public record Page(Stage stage, String prompt, Map<FormField, String> values, Map<FormField, FieldCheck> marked,
        FormField cursor, String message) { }
