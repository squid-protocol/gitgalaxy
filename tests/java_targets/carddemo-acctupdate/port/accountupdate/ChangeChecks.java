package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.FieldCheck;

import java.time.LocalDate;
import java.util.Optional;

/** The rules each field of a changed account has to pass, in the order they complain. */
final class ChangeChecks {

    private static final int NOT_ISSUED = 666;

    private final TypedScreen typed;
    private final Findings findings;
    private final FieldChecks fields;
    private final DateChecks dates;
    private final LocalDate today;

    ChangeChecks(TypedScreen typed, Findings findings, AccountUpdate.Terminal terminal) {
        this.typed = typed;
        this.findings = findings;
        this.fields = new FieldChecks(typed, findings);
        this.dates = new DateChecks(typed, findings, terminal);
        this.today = terminal.today();
    }

    void checkAll() {
        account();
        socialSecurityNumber();
        birthDate();
        creditScore();
        fields.letters(FormField.FIRST_NAME, "First Name");
        fields.optionalLetters(FormField.MIDDLE_NAME, "Middle Name");
        fields.letters(FormField.LAST_NAME, "Last Name");
        addressAndContacts();
    }

    private void account() {
        fields.yesOrNo(FormField.ACTIVE_STATUS, "Account Status");
        dates.date(FormField.OPEN_YEAR, FormField.OPEN_MONTH, FormField.OPEN_DAY, "Open Date");
        fields.amount(FormField.CREDIT_LIMIT, "Credit Limit");
        dates.date(FormField.EXPIRY_YEAR, FormField.EXPIRY_MONTH, FormField.EXPIRY_DAY, "Expiry Date");
        fields.amount(FormField.CASH_CREDIT_LIMIT, "Cash Credit Limit");
        dates.date(FormField.REISSUE_YEAR, FormField.REISSUE_MONTH, FormField.REISSUE_DAY, "Reissue Date");
        fields.amount(FormField.BALANCE, "Current Balance");
        // Source defect, kept: the label's field holds 25 characters, one too few
        fields.amount(FormField.CYCLE_CREDIT, "Current Cycle Credit Limi");
        fields.amount(FormField.CYCLE_DEBIT, "Current Cycle Debit Limit");
    }

    private void socialSecurityNumber() {
        if (fields.number(FormField.SSN_AREA, "SSN: First 3 chars")) {
            int area = Integer.parseInt(typed.get(FormField.SSN_AREA));
            if (area == NOT_ISSUED || area >= 900) {
                findings.refuse(FormField.SSN_AREA, FieldCheck.WRONG,
                        "SSN: First 3 chars: should not be 000, 666, or between 900 and 999");
            }
        }
        fields.number(FormField.SSN_GROUP, "SSN 4th & 5th chars");
        fields.number(FormField.SSN_SERIAL, "SSN Last 4 chars");
    }

    private void birthDate() {
        Optional<LocalDate> born = dates.date(FormField.BIRTH_YEAR, FormField.BIRTH_MONTH, FormField.BIRTH_DAY,
                "Date of Birth");
        if (born.isPresent() && !born.get().isBefore(today)) {
            findings.refuse(FormField.BIRTH_YEAR, FieldCheck.WRONG, "Date of Birth:cannot be in the future ");
            findings.mark(FormField.BIRTH_MONTH, FieldCheck.WRONG);
            findings.mark(FormField.BIRTH_DAY, FieldCheck.WRONG);
        }
    }

    private void creditScore() {
        if (fields.number(FormField.CREDIT_SCORE, "FICO Score")) {
            int score = Integer.parseInt(typed.get(FormField.CREDIT_SCORE));
            if (score < 300 || score > 850) {
                findings.refuse(FormField.CREDIT_SCORE, FieldCheck.WRONG, "FICO Score: should be between 300 and 850");
            }
        }
    }

    private void addressAndContacts() {
        fields.required(FormField.ADDRESS_LINE_1, "Address Line 1");
        boolean stateIsValid = state();
        boolean zipIsValid = fields.number(FormField.ZIP, "Zip");
        fields.letters(FormField.CITY, "City");
        fields.letters(FormField.COUNTRY, "Country");
        fields.phone(FormField.PHONE_1_AREA, FormField.PHONE_1_PREFIX, FormField.PHONE_1_LINE, "Phone Number 1");
        fields.phone(FormField.PHONE_2_AREA, FormField.PHONE_2_PREFIX, FormField.PHONE_2_LINE, "Phone Number 2");
        fields.number(FormField.TRANSFER_ACCOUNT, "EFT Account Id");
        fields.yesOrNo(FormField.PRIMARY_CARD_HOLDER, "Primary Card Holder");
        if (stateIsValid && zipIsValid && !UsCodes.isZipOf(typed.get(FormField.STATE), typed.get(FormField.ZIP))) {
            findings.refuse(FormField.STATE, FieldCheck.WRONG, "Invalid zip code for state");
            findings.mark(FormField.ZIP, FieldCheck.WRONG);
        }
    }

    private boolean state() {
        if (!fields.letters(FormField.STATE, "State")) {
            return false;
        }
        if (!UsCodes.isState(typed.get(FormField.STATE))) {
            findings.refuse(FormField.STATE, FieldCheck.WRONG, "State: is not a valid state code");
            return false;
        }
        return true;
    }
}
