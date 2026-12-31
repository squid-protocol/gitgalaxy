package com.gitgalaxy.modernized.cardupdate;

import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.Text;

/** What a card's details may be. */
final class CardEdits {

    private CardEdits() {
    }

    static FieldCheck name(String name) {
        return check(name, name.matches("[A-Za-z ]*"));
    }

    static FieldCheck activeStatus(String status) {
        return check(status, status.equals("Y") || status.equals("N"));
    }

    static FieldCheck expiryMonth(String month) {
        return check(month, isBetween(month, 1, 12));
    }

    static FieldCheck expiryYear(String year) {
        return check(year, isBetween(year, 1950, 2099));
    }

    private static boolean isBetween(String number, int lowest, int highest) {
        return Text.isNumeric(number) && Integer.parseInt(number) >= lowest && Integer.parseInt(number) <= highest;
    }

    /** Zeros count as nothing typed, in the name too. */
    private static FieldCheck check(String typed, boolean valid) {
        if (Text.isEmpty(typed) || Text.isZeros(typed)) {
            return FieldCheck.BLANK;
        }
        return valid ? FieldCheck.VALID : FieldCheck.WRONG;
    }
}
