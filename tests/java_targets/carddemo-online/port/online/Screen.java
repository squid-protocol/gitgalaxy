package com.gitgalaxy.modernized.online;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** The fields of one screen: their text, and the cursor and colours that go with them. Field names are the map's. */
public final class Screen {

    /** Colours: the bytes the terminal takes (DFHBMSCA). */
    public static final char RED = 0xF2;
    public static final char GREEN = 0xF4;
    public static final char NEUTRAL = 0xF7;
    public static final char DEFAULT_COLOUR = 0x00;

    /**
     * Attributes: the same. An editable field comes back even when the user leaves it alone, and so does a protected
     * one; a locked one does not.
     */
    public static final char EDITABLE = 0xC1;
    public static final char PROTECTED = 0x61;
    public static final char LOCKED = 0x60;
    public static final char BRIGHT = 0xC8;
    public static final char BRIGHT_LOCKED = 0xF8;
    public static final char DARK = 0x4C;

    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("MM/dd/yy", Locale.ROOT);
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("HH:mm:ss", Locale.ROOT);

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

    /** The two title lines every CardDemo screen starts with. */
    public void header(String transaction, String program, LocalDateTime now) {
        set("TITLE01", "      AWS Mainframe Modernization       ");
        set("TITLE02", "              CardDemo                  ");
        set("TRNNAME", transaction);
        set("PGMNAME", program);
        set("CURDATE", now.format(DATE));
        set("CURTIME", now.format(TIME));
    }
}
