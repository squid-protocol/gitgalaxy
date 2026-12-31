package com.gitgalaxy.modernized.statement;

/** The part of a text that comes before a delimiter. */
final class Excerpt {

    private Excerpt() {
    }

    /** All of {@code text} when the delimiter is not in it. */
    static String before(String delimiter, String text) {
        int end = text.indexOf(delimiter);
        return end < 0 ? text : text.substring(0, end);
    }
}
