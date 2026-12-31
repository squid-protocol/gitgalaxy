package com.gitgalaxy.modernized.online;

import java.util.Optional;
import java.util.stream.Stream;

/** A field the user has to fill in: its name on the screen, what the messages call it, and what was typed. */
public record RequiredField(String name, String label, String typed) {

    public static Optional<RequiredField> firstEmpty(RequiredField... fields) {
        return Stream.of(fields).filter(field -> Text.isEmpty(field.typed())).findFirst();
    }

    public String message() {
        return label + " can NOT be empty...";
    }
}
