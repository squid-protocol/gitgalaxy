package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Decimal;
import com.gitgalaxy.modernized.online.EnteredNumber;
import com.gitgalaxy.modernized.online.FieldCheck;
import com.gitgalaxy.modernized.online.Text;

import java.math.BigDecimal;
import java.util.EnumMap;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

/** What the user typed. A field left empty, or with the star that marks a missing one, holds LOW-VALUES. */
final class TypedScreen {

    private static final Set<FormField> AMOUNTS = Set.of(FormField.CREDIT_LIMIT,
            FormField.CASH_CREDIT_LIMIT, FormField.BALANCE, FormField.CYCLE_CREDIT, FormField.CYCLE_DEBIT);

    private final Map<FormField, String> values = new EnumMap<>(FormField.class);

    TypedScreen(Map<FormField, String> received) {
        received.forEach((field, value) -> values.put(field, Text.typedOrUnsent(value)));
    }

    String get(FormField field) {
        return values.get(field);
    }

    Optional<BigDecimal> amount(FormField field) {
        return EnteredNumber.parseAmount(get(field));
    }

    Details details() {
        return new Details(accountDetails(), customerDetails());
    }

    private AccountDetails accountDetails() {
        return new AccountDetails(get(FormField.ACCOUNT), get(FormField.ACTIVE_STATUS), stored(FormField.BALANCE),
                stored(FormField.CREDIT_LIMIT), stored(FormField.CASH_CREDIT_LIMIT),
                joined(FormField.OPEN_YEAR, FormField.OPEN_MONTH, FormField.OPEN_DAY),
                joined(FormField.EXPIRY_YEAR, FormField.EXPIRY_MONTH, FormField.EXPIRY_DAY),
                joined(FormField.REISSUE_YEAR, FormField.REISSUE_MONTH, FormField.REISSUE_DAY),
                stored(FormField.CYCLE_CREDIT), stored(FormField.CYCLE_DEBIT), get(FormField.GROUP));
    }

    private CustomerDetails customerDetails() {
        return new CustomerDetails(get(FormField.CUSTOMER_ID), get(FormField.FIRST_NAME), get(FormField.MIDDLE_NAME),
                get(FormField.LAST_NAME), get(FormField.ADDRESS_LINE_1), get(FormField.ADDRESS_LINE_2),
                get(FormField.CITY), get(FormField.STATE), get(FormField.COUNTRY), zip(),
                phone(FormField.PHONE_1_AREA, FormField.PHONE_1_PREFIX, FormField.PHONE_1_LINE),
                phone(FormField.PHONE_2_AREA, FormField.PHONE_2_PREFIX, FormField.PHONE_2_LINE),
                joined(FormField.SSN_AREA, FormField.SSN_GROUP, FormField.SSN_SERIAL), get(FormField.GOVERNMENT_ID),
                joined(FormField.BIRTH_YEAR, FormField.BIRTH_MONTH, FormField.BIRTH_DAY),
                get(FormField.TRANSFER_ACCOUNT), get(FormField.PRIMARY_CARD_HOLDER), get(FormField.CREDIT_SCORE));
    }

    /** The amount as the record holds it; nothing for text that is no amount. */
    private String stored(FormField field) {
        return amount(field).map(AccountDetails::zoned).orElse(" ".repeat(12));
    }

    private String joined(FormField first, FormField second, FormField third) {
        return get(first) + get(second) + get(third);
    }

    /** The screen has room for five of the ten characters. */
    private String zip() {
        String zip = get(FormField.ZIP);
        return Text.isUnsent(zip) ? "\0".repeat(10) : Text.fit(zip, 10);
    }

    private String phone(FormField area, FormField prefix, FormField line) {
        return " " + get(area) + " " + get(prefix) + " " + get(line) + "  ";
    }

    /** Shows everything as it was typed, but an amount that was not refused in its usual form. */
    void fillIn(Map<FormField, String> screen, Findings findings) {
        values.forEach((field, value) -> {
            if (AMOUNTS.contains(field) && findings.of(field) == FieldCheck.VALID) {
                screen.put(field, Decimal.grouped(amount(field).orElse(BigDecimal.ZERO)));
            } else if (field != FormField.ACCOUNT) {
                screen.put(field, value);
            }
        });
    }
}
