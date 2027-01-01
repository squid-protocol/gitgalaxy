package com.gitgalaxy.modernized.bank;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** The fields of one screen: their text, and the cursor and colours that go with them. Field names are the map's. */
public final class Screen {

    private final Map<String, String> text = new HashMap<>();
    private final Set<String> cursors = new HashSet<>();
    private final Map<String, Character> attributes = new HashMap<>();
    private final Map<String, Character> colours = new HashMap<>();
    private char unset = ' ';

    /** Forgets every field: one not set again is not sent, so the terminal shows the map's own text for it. */
    public Screen clear() {
        text.clear();
        cursors.clear();
        attributes.clear();
        colours.clear();
        unset = 0;
        return this;
    }

    public void set(String field, String value) {
        text.put(field, value);
    }

    /** The field's text at its width; a field nobody set holds spaces, or LOW-VALUES after {@link #clear}. */
    public String get(String field, int width) {
        String value = text.get(field);
        return value == null ? String.valueOf(unset).repeat(width) : Text.fit(value, width);
    }

    public void cursorAt(String field) {
        cursors.add(field);
    }

    public boolean hasCursor(String field) {
        return cursors.contains(field);
    }

    /** What a RECEIVE does to the cursor: the length field that asked for it now holds the length typed. */
    void typed(String field, String value) {
        text.put(field, value);
        cursors.remove(field);
    }

    public void attribute(String field, char attribute) {
        attributes.put(field, attribute);
    }

    public char attribute(String field) {
        return attributes.getOrDefault(field, unset);
    }

    public void colour(String field, char colour) {
        colours.put(field, colour);
    }

    public char colour(String field) {
        return colours.getOrDefault(field, unset);
    }

    char unset() {
        return unset;
    }
}
