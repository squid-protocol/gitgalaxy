package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Text;

import java.util.Map;

/** Dates as the update holds them, {@code YYYYMMDD}, and as the records do, {@code YYYY-MM-DD}. */
final class DateText {

    private DateText() {
    }

    static String withoutDashes(String date) {
        String text = Text.fit(date, 10);
        return text.substring(0, 4) + text.substring(5, 7) + text.substring(8, 10);
    }

    static String withDashes(String date) {
        return date.substring(0, 4) + "-" + date.substring(4, 6) + "-" + date.substring(6, 8);
    }

    static void fillIn(Map<FormField, String> screen, FormField year, FormField month, FormField day, String date) {
        screen.put(year, date.substring(0, 4));
        screen.put(month, date.substring(4, 6));
        screen.put(day, date.substring(6, 8));
    }
}
