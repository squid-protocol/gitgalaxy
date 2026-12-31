package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.FieldCheck;

import java.util.EnumMap;
import java.util.Map;
import java.util.Set;

/** What one turn finds wrong: a check for every field, and the message. */
final class Findings {

    private final Map<FormField, FieldCheck> checks = new EnumMap<>(FormField.class);
    private String message = "";
    private boolean refused;

    /** No account has been asked for yet; nothing else is wrong. */
    Findings() {
        checks.put(FormField.ACCOUNT, FieldCheck.BLANK);
    }

    FieldCheck of(FormField field) {
        return checks.getOrDefault(field, FieldCheck.VALID);
    }

    boolean isValid(FormField field) {
        return of(field) == FieldCheck.VALID;
    }

    void mark(FormField field, FieldCheck check) {
        checks.put(field, check);
    }

    /** Marks nothing but what was found about the account number. */
    void forgetDetails() {
        checks.keySet().retainAll(Set.of(FormField.ACCOUNT));
    }

    /** The changes cannot be accepted. */
    void refuse(String complaint) {
        refused = true;
        complain(complaint);
    }

    void refuse(FormField field, FieldCheck check, String complaint) {
        mark(field, check);
        refuse(complaint);
    }

    boolean isRefused() {
        return refused;
    }

    /** The first complaint of a turn is the one shown. */
    void complain(String text) {
        if (message.isEmpty()) {
            message = text;
        }
    }

    /** Shows {@code text} whatever was to be shown before. */
    void say(String text) {
        message = text;
    }

    String message() {
        return message;
    }
}
