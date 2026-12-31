package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.EnteredNumber;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.Text;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.Optional;
import java.util.Set;

/** What a date may be: first its year, month and day, then the three together, then what the date service says. */
final class DateChecks {

    private static final Set<Integer> LONG_MONTHS = Set.of(1, 3, 5, 7, 8, 10, 12);
    private static final int FEBRUARY = 2;

    private final TypedScreen typed;
    private final Findings findings;
    private final AccountUpdate.Terminal terminal;

    DateChecks(TypedScreen typed, Findings findings, AccountUpdate.Terminal terminal) {
        this.typed = typed;
        this.findings = findings;
        this.terminal = terminal;
    }

    /** The date typed, unless one of its three fields is marked. */
    Optional<LocalDate> date(FormField yearField, FormField monthField, FormField dayField, String label) {
        boolean yearIsValid = year(yearField, label);
        boolean monthIsValid = month(monthField, label);
        int day = day(dayField, label);
        int year = digits(typed.get(yearField));
        int month = digits(typed.get(monthField));
        Optional<String> clash = clash(year, month, day);
        if (clash.isPresent()) {
            findings.refuse(dayField, FieldCheck.WRONG, label + clash.get());
            findings.mark(monthField, FieldCheck.WRONG);
            if (day == 29) {
                findings.mark(yearField, FieldCheck.WRONG);
            }
        }
        if (clash.isPresent() || !yearIsValid || !monthIsValid || day == 0) {
            return Optional.empty();
        }
        LocalDate date = LocalDate.of(year, month, day);
        askService(date, label);
        return Optional.of(date);
    }

    private boolean year(FormField field, String label) {
        String year = typed.get(field);
        if (Text.isEmpty(year)) {
            return refuse(field, FieldCheck.BLANK, label + " : Year must be supplied.");
        }
        if (!Text.isNumeric(year)) {
            return refuse(field, FieldCheck.WRONG, label + " must be 4 digit number.");
        }
        return year.startsWith("19") || year.startsWith("20")
                || refuse(field, FieldCheck.WRONG, label + " : Century is not valid.");
    }

    /** Source behaviour: a month needs both its digits, though a day does not. */
    private boolean month(FormField field, String label) {
        String month = typed.get(field);
        if (Text.isEmpty(month)) {
            return refuse(field, FieldCheck.BLANK, label + " : Month must be supplied.");
        }
        boolean valid = Text.isNumeric(month) && digits(month) >= 1 && digits(month) <= 12;
        return valid || refuse(field, FieldCheck.WRONG, label + ": Month must be a number between 1 and 12.");
    }

    /** The day typed, or 0 when it is refused. */
    private int day(FormField field, String label) {
        if (Text.isEmpty(typed.get(field))) {
            refuse(field, FieldCheck.BLANK, label + " : Day must be supplied.");
            return 0;
        }
        int day = EnteredNumber.parse(typed.get(field)).map(BigDecimal::intValue).map(Math::abs).orElse(0);
        if (day < 1 || day > 31) {
            refuse(field, FieldCheck.WRONG, label + ":day must be a number between 1 and 31.");
            return 0;
        }
        return day;
    }

    private static Optional<String> clash(int year, int month, int day) {
        if (day == 31 && !LONG_MONTHS.contains(month)) {
            return Optional.of(":Cannot have 31 days in this month.");
        }
        if (day == 30 && month == FEBRUARY) {
            return Optional.of(":Cannot have 30 days in this month.");
        }
        if (day == 29 && month == FEBRUARY && year % (year % 100 == 0 ? 400 : 4) != 0) {
            return Optional.of(":Not a leap year.Cannot have 29 days in this month.");
        }
        return Optional.empty();
    }

    /** What the reference side makes of a field that is read as a number whether or not all of it is digits. */
    private static int digits(String field) {
        return field.chars().reduce(0, (number, c) -> number * 10 + c - '0');
    }

    /** Source defect, kept: a date the service refuses is complained about, but its fields are not marked. */
    private void askService(LocalDate date, String label) {
        DateVerdict verdict = terminal.checkDate(
                Text.digits(date.getYear() * 10000L + date.getMonthValue() * 100L + date.getDayOfMonth(), 8));
        if (!verdict.isDate()) {
            findings.refuse(label + " validation error Sev code: " + verdict.severity() + " Message code: "
                    + verdict.message());
        }
    }

    private boolean refuse(FormField field, FieldCheck check, String complaint) {
        findings.refuse(field, check, complaint);
        return false;
    }
}
