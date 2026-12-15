package com.gitgalaxy.modernized.account;

import static com.gitgalaxy.modernized.account.AccountUpdate.absent;
import static com.gitgalaxy.modernized.account.AccountUpdate.pad;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** The account update map: values, attributes, colours and cursor. A field with no value is left low. */
public final class UpdateScreen {

    /** The edited fields, in the order they are coloured. */
    public enum Item {
        ACSTTUS, OPNYEAR, OPNMON, OPNDAY, ACRDLIM, EXPYEAR, EXPMON, EXPDAY, ACSHLIM, RISYEAR, RISMON, RISDAY,
        ACURBAL, ACRCYCR, ACRCYDB, ACTSSN1, ACTSSN2, ACTSSN3, DOBYEAR, DOBMON, DOBDAY, ACSTFCO, ACSFNAM,
        ACSMNAM, ACSLNAM, ACSADL1, ACSSTTE, ACSADL2, ACSZIPC, ACSCITY, ACSCTRY, ACSPH1A, ACSPH1B, ACSPH1C,
        ACSPH2A, ACSPH2B, ACSPH2C, ACSPFLG, ACSEFTC
    }

    // 3270 attribute and colour bytes (DFHBMSCA).
    private static final int UNPROTECTED_MODIFIED = 193;
    private static final int PROTECTED = 97;
    private static final int DARK = 76;
    private static final int BRIGHT_PROTECTED = 248;
    private static final int RED = 242;

    /** Where the cursor looks for the first bad field: the screen's reading order. */
    private static final Item[] CURSOR_ORDER = {
        Item.ACSTTUS, Item.OPNYEAR, Item.OPNMON, Item.OPNDAY, Item.ACRDLIM, Item.EXPYEAR, Item.EXPMON,
        Item.EXPDAY, Item.ACSHLIM, Item.RISYEAR, Item.RISMON, Item.RISDAY, Item.ACURBAL, Item.ACRCYCR,
        Item.ACRCYDB, Item.ACTSSN1, Item.ACTSSN2, Item.ACTSSN3, Item.DOBYEAR, Item.DOBMON, Item.DOBDAY,
        Item.ACSTFCO, Item.ACSFNAM, Item.ACSMNAM, Item.ACSLNAM, Item.ACSADL1, Item.ACSSTTE, Item.ACSZIPC,
        Item.ACSCITY, Item.ACSCTRY, Item.ACSPH1A, Item.ACSPH1B, Item.ACSPH1C, Item.ACSPH2A, Item.ACSPH2B,
        Item.ACSPH2C, Item.ACSEFTC, Item.ACSPFLG};

    public final Map<String, String> values = new HashMap<>();
    public final Map<String, Integer> attributes = new HashMap<>();
    public final Map<String, Integer> colours = new HashMap<>();
    public final Set<String> cursor = new HashSet<>();

    void fill(AccountUpdate update, AccountUpdate.Turn turn, boolean reentered, LocalDateTime now) {
        header(now);
        char action = update.action;
        boolean fetched = action != AccountUpdate.NOT_FETCHED && action != ' ';
        if (reentered) {
            boolean zero = turn.typedAccountId.equals("00000000000") && turn.accountKey == AccountUpdate.Flag.VALID;
            if (!zero) {
                values.put("ACCTSID", turn.typedAccountId);
            }
            // CC-ACCT-ID-N = 0 shows the empty screen: the typed number decides, not the session's.
            if (fetched && turn.typedAccountId.chars().anyMatch(c -> c >= '1' && c <= '9')) {
                if (AccountUpdate.changesMade(action)) {
                    changed(update.after, turn);
                } else {
                    original(update.before, turn);
                }
            }
        }
        String info = info(action, reentered);
        values.put("INFOMSG", pad(info, 45));
        values.put("ERRMSG", pad(turn.message, 78));
        attributes(action);
        cursor(turn);
        colour(turn, reentered, fetched);
        infoAttributes(action);
    }

    private void header(LocalDateTime now) {
        values.put("TRNNAME", "CAUP");
        values.put("TITLE01", "      AWS Mainframe Modernization       ");
        values.put("TITLE02", "              CardDemo                  ");
        values.put("PGMNAME", "COACTUPC");
        values.put("CURDATE", now.format(DateTimeFormatter.ofPattern("MM/dd/yy")));
        values.put("CURTIME", now.format(DateTimeFormatter.ofPattern("HH:mm:ss")));
    }

    private static String info(char action, boolean reentered) {
        if (!reentered) {
            return "Enter or update id of account to update";
        }
        return switch (action) {
            case AccountUpdate.SHOWING, AccountUpdate.REJECTED -> "Update account details presented above.";
            case AccountUpdate.AWAITING_CONFIRM -> "Changes validated.Press F5 to save";
            case AccountUpdate.SAVED -> "Changes committed to database";
            case AccountUpdate.LOCK_FAILED, AccountUpdate.SAVE_FAILED -> "Changes unsuccessful. Please try again";
            default -> "Enter or update id of account to update";
        };
    }

    private void original(AccountUpdate.Details d, AccountUpdate.Turn turn) {
        turn.flags.clear();
        if (!turn.accountFound && !turn.customerFound) {
            return;
        }
        put(Item.ACSTTUS, d.status);
        put(Item.ACURBAL, edited(FieldEdits.money(d.currBal)));
        put(Item.ACRDLIM, edited(FieldEdits.money(d.creditLimit)));
        put(Item.ACSHLIM, edited(FieldEdits.money(d.cashLimit)));
        put(Item.ACRCYCR, edited(FieldEdits.money(d.cycCredit)));
        put(Item.ACRCYDB, edited(FieldEdits.money(d.cycDebit)));
        common(d);
    }

    private void changed(AccountUpdate.Details d, AccountUpdate.Turn turn) {
        put(Item.ACSTTUS, d.status);
        amount(Item.ACRDLIM, d.creditLimit, turn);
        amount(Item.ACSHLIM, d.cashLimit, turn);
        amount(Item.ACURBAL, d.currBal, turn);
        amount(Item.ACRCYCR, d.cycCredit, turn);
        amount(Item.ACRCYDB, d.cycDebit, turn);
        common(d);
    }

    /** A valid amount is shown edited; a refused one as it was typed. */
    private void amount(Item item, String stored, AccountUpdate.Turn turn) {
        boolean valid = turn.flag(item) == AccountUpdate.Flag.VALID;
        put(item, valid ? edited(FieldEdits.money(stored)) : turn.amounts.get(item));
    }

    private void common(AccountUpdate.Details d) {
        date("OPN", d.openDate);
        date("EXP", d.expiryDate);
        date("RIS", d.reissueDate);
        date("DOB", d.dob);
        values.put("AADDGRP", d.groupId);
        values.put("ACSTNUM", d.custId);
        put(Item.ACTSSN1, d.ssn.substring(0, 3));
        put(Item.ACTSSN2, d.ssn.substring(3, 5));
        put(Item.ACTSSN3, d.ssn.substring(5, 9));
        put(Item.ACSTFCO, d.fico);
        put(Item.ACSFNAM, d.first);
        put(Item.ACSMNAM, d.middle);
        put(Item.ACSLNAM, d.last);
        put(Item.ACSADL1, d.address1);
        put(Item.ACSADL2, d.address2);
        values.put("ACSCITY", d.city);
        put(Item.ACSSTTE, d.state);
        put(Item.ACSZIPC, d.zip.substring(0, 5));
        put(Item.ACSCTRY, d.country);
        phone("ACSPH1", d.phone1);
        phone("ACSPH2", d.phone2);
        values.put("ACSGOVT", d.govtId);
        put(Item.ACSEFTC, d.eftId);
        put(Item.ACSPFLG, d.priHolder);
    }

    private void put(Item item, String value) {
        values.put(item.name(), value);
    }

    private void date(String stem, String ccyymmdd) {
        values.put(stem + "YEAR", ccyymmdd.substring(0, 4));
        values.put(stem + "MON", ccyymmdd.substring(4, 6));
        values.put(stem + "DAY", ccyymmdd.substring(6, 8));
    }

    private void phone(String stem, String phone) {
        values.put(stem + "A", phone.substring(1, 4));
        values.put(stem + "B", phone.substring(5, 8));
        values.put(stem + "C", phone.substring(9, 13));
    }

    /** PIC +ZZZ,ZZZ,ZZZ.99 */
    private static String edited(BigDecimal amount) {
        long cents = Math.abs(amount.movePointRight(2).longValue());
        long whole = cents / 100 % 1_000_000_000L;
        String grouped = whole == 0 ? "" : String.format(java.util.Locale.US, "%,d", whole);
        return (amount.signum() < 0 ? "-" : "+") + " ".repeat(11 - grouped.length()) + grouped
                + String.format(java.util.Locale.ROOT, ".%02d", cents % 100);
    }

    private void attributes(char action) {
        boolean editable = action == AccountUpdate.SHOWING || action == AccountUpdate.REJECTED;
        attributes.put("ACCTSID", PROTECTED);
        for (Item item : Item.values()) {
            attributes.put(item.name(), editable ? UNPROTECTED_MODIFIED : PROTECTED);
        }
        for (String name : new String[] {"AADDGRP", "ACSGOVT"}) {
            attributes.put(name, editable ? UNPROTECTED_MODIFIED : PROTECTED);
        }
        attributes.put("ACSTNUM", PROTECTED);
        attributes.put(Item.ACSCTRY.name(), PROTECTED);
        attributes.put("INFOMSG", PROTECTED);
        if (!editable && action != AccountUpdate.AWAITING_CONFIRM && action != AccountUpdate.SAVED) {
            attributes.put("ACCTSID", UNPROTECTED_MODIFIED);
        }
    }

    private void cursor(AccountUpdate.Turn turn) {
        if (AccountUpdate.noChange(turn)) {
            cursor.add(Item.ACSTTUS.name());
            return;
        }
        if (turn.accountKey == AccountUpdate.Flag.VALID) {
            for (Item item : CURSOR_ORDER) {
                AccountUpdate.Flag flag = turn.flag(item);
                // A middle name is optional: only a bad one takes the cursor.
                if (flag == AccountUpdate.Flag.NOT_OK
                        || flag == AccountUpdate.Flag.BLANK && item != Item.ACSMNAM) {
                    cursor.add(item.name());
                    return;
                }
            }
        }
        cursor.add("ACCTSID");
    }

    private void colour(AccountUpdate.Turn turn, boolean reentered, boolean fetched) {
        if (turn.accountKey == AccountUpdate.Flag.NOT_OK) {
            colours.put("ACCTSID", RED);
        }
        if (turn.accountKey == AccountUpdate.Flag.BLANK && reentered) {
            values.put("ACCTSID", "*");
            colours.put("ACCTSID", RED);
        }
        if (!fetched || turn.accountKey != AccountUpdate.Flag.VALID || !reentered) {
            return;
        }
        for (Item item : Item.values()) {
            AccountUpdate.Flag flag = turn.flag(item);
            if (flag != AccountUpdate.Flag.VALID) {
                colours.put(item.name(), RED);
                if (flag == AccountUpdate.Flag.BLANK) {
                    put(item, "*");
                }
            }
        }
    }

    private void infoAttributes(char action) {
        attributes.put("INFOMSG", absent(values.get("INFOMSG")) ? DARK : BRIGHT_PROTECTED);
        if (AccountUpdate.changesMade(action) && action != AccountUpdate.SAVED) {
            attributes.put("FKEY12", BRIGHT_PROTECTED);
        }
        if (action == AccountUpdate.AWAITING_CONFIRM) {
            attributes.put("FKEY05", BRIGHT_PROTECTED);
            attributes.put("FKEY12", BRIGHT_PROTECTED);
        }
    }
}
