package com.gitgalaxy.modernized.reportrequest;

import com.gitgalaxy.modernized.online.Text;

/** A date as typed in its three fields. */
public record EnteredDate(String month, String day, String year) {

    /** The same date with every part as a number with leading zeros; what is not a number becomes zero. */
    EnteredDate normalized() {
        return new EnteredDate(number(month), number(day), number(year));
    }

    private static String number(String field) {
        String digits = field.replaceAll("[\\s$,+-]|CR|DB", "").replaceFirst("\\.[0-9]*$", "");
        return Text.digits(digits.matches("[0-9]+") ? Long.parseLong(digits) : 0, field.length());
    }

    /** The date as {@code YYYY-MM-DD}. */
    String iso() {
        return year + "-" + month + "-" + day;
    }
}
