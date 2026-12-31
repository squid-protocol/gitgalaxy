package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Customer;
import com.gitgalaxy.modernized.online.Text;

import java.util.Map;

/**
 * A customer as the update screen holds them, every field at its full width: the birth date is {@code YYYYMMDD}, a
 * phone number {@code (AAA)BBB-CCCC} and two spaces.
 */
record CustomerDetails(String id, String firstName, String middleName, String lastName, String addressLine1,
        String addressLine2, String city, String state, String country, String zip, String phone1, String phone2,
        String socialSecurityNumber, String governmentId, String birthDate, String transferAccountId,
        String primaryCardHolder, String creditScore) {

    static final int WIDTH = 330;

    static CustomerDetails of(Customer customer) {
        return new CustomerDetails(customer.id(), customer.firstName(), customer.middleName(), customer.lastName(),
                customer.addressLine1(), customer.addressLine2(), customer.city(), customer.state(),
                customer.country(), customer.zip(), customer.phone1(), customer.phone2(),
                customer.socialSecurityNumber(), customer.governmentId(),
                DateText.withoutDashes(customer.birthDate()), customer.transferAccountId(),
                customer.primaryCardHolder(), customer.creditScore());
    }

    static CustomerDetails parse(String text) {
        return new CustomerDetails(text.substring(0, 9), text.substring(9, 34), text.substring(34, 59),
                text.substring(59, 84), text.substring(84, 134), text.substring(134, 184), text.substring(184, 234),
                text.substring(234, 236), text.substring(236, 239), text.substring(239, 249),
                text.substring(249, 264), text.substring(264, 279), text.substring(279, 288),
                text.substring(288, 308), text.substring(308, 316), text.substring(316, 326),
                text.substring(326, 327), text.substring(327, 330));
    }

    String format() {
        return id + firstName + middleName + lastName + addressLine1 + addressLine2 + city + state + country + zip
                + phone1 + phone2 + socialSecurityNumber + governmentId + birthDate + transferAccountId
                + primaryCardHolder + creditScore;
    }

    Customer toRecord() {
        return new Customer(number(id), firstName, middleName, lastName, addressLine1, addressLine2, city, state,
                country, zip, punctuated(phone1), punctuated(phone2), number(socialSecurityNumber), governmentId,
                DateText.withDashes(birthDate), transferAccountId, primaryCardHolder, number(creditScore));
    }

    /** A place without a digit counts as zero. */
    private static String number(String digits) {
        return digits.replaceAll("[^0-9]", "0");
    }

    private static String punctuated(String phone) {
        return "(" + area(phone) + ")" + prefix(phone) + "-" + line(phone);
    }

    private static String area(String phone) {
        return phone.substring(1, 4);
    }

    private static String prefix(String phone) {
        return phone.substring(5, 8);
    }

    private static String line(String phone) {
        return phone.substring(9, 13);
    }

    /** Capitals and spaces around a text make no difference, nor does the punctuation of a phone number. */
    boolean saysTheSameAs(CustomerDetails other) {
        return sameWords(id, other.id) && sameWords(firstName, other.firstName)
                && sameWords(middleName, other.middleName) && sameWords(lastName, other.lastName)
                && sameWords(addressLine1, other.addressLine1) && sameWords(addressLine2, other.addressLine2)
                && sameWords(city, other.city) && sameWords(state, other.state) && sameWords(country, other.country)
                && sameWords(zip, other.zip) && punctuated(phone1).equals(punctuated(other.phone1))
                && punctuated(phone2).equals(punctuated(other.phone2))
                && socialSecurityNumber.equals(other.socialSecurityNumber)
                && sameWords(governmentId, other.governmentId) && birthDate.equals(other.birthDate)
                && transferAccountId.equals(other.transferAccountId)
                && sameWords(primaryCardHolder, other.primaryCardHolder) && creditScore.equals(other.creditScore);
    }

    static boolean sameWords(String one, String other) {
        return Text.upperCase(trimmed(one)).equals(Text.upperCase(trimmed(other)));
    }

    /** Without the spaces around it; what the terminal did not send is not a space. */
    private static String trimmed(String text) {
        return text.replaceAll("^ +| +$", "");
    }

    boolean isStillIn(Customer customer) {
        CustomerDetails current = of(customer);
        return sameLetters(firstName, current.firstName) && sameLetters(middleName, current.middleName)
                && sameLetters(lastName, current.lastName) && sameLetters(addressLine1, current.addressLine1)
                && sameLetters(addressLine2, current.addressLine2) && sameLetters(city, current.city)
                && sameLetters(state, current.state) && sameLetters(country, current.country)
                && zip.equals(current.zip) && phone1.equals(current.phone1) && phone2.equals(current.phone2)
                && socialSecurityNumber.equals(current.socialSecurityNumber)
                && sameLetters(governmentId, current.governmentId) && birthDate.equals(current.birthDate)
                && transferAccountId.equals(current.transferAccountId)
                && primaryCardHolder.equals(current.primaryCardHolder) && creditScore.equals(current.creditScore);
    }

    private static boolean sameLetters(String one, String other) {
        return Text.upperCase(one).equals(Text.upperCase(other));
    }

    void fillIn(Map<FormField, String> screen) {
        screen.put(FormField.CUSTOMER_ID, id);
        screen.put(FormField.SSN_AREA, socialSecurityNumber.substring(0, 3));
        screen.put(FormField.SSN_GROUP, socialSecurityNumber.substring(3, 5));
        screen.put(FormField.SSN_SERIAL, socialSecurityNumber.substring(5));
        DateText.fillIn(screen, FormField.BIRTH_YEAR, FormField.BIRTH_MONTH, FormField.BIRTH_DAY, birthDate);
        screen.put(FormField.CREDIT_SCORE, creditScore);
        screen.put(FormField.FIRST_NAME, firstName);
        screen.put(FormField.MIDDLE_NAME, middleName);
        screen.put(FormField.LAST_NAME, lastName);
        screen.put(FormField.ADDRESS_LINE_1, addressLine1);
        screen.put(FormField.ADDRESS_LINE_2, addressLine2);
        screen.put(FormField.CITY, city);
        screen.put(FormField.STATE, state);
        screen.put(FormField.ZIP, zip);
        screen.put(FormField.COUNTRY, country);
        screen.put(FormField.PHONE_1_AREA, area(phone1));
        screen.put(FormField.PHONE_1_PREFIX, prefix(phone1));
        screen.put(FormField.PHONE_1_LINE, line(phone1));
        screen.put(FormField.PHONE_2_AREA, area(phone2));
        screen.put(FormField.PHONE_2_PREFIX, prefix(phone2));
        screen.put(FormField.PHONE_2_LINE, line(phone2));
        screen.put(FormField.GOVERNMENT_ID, governmentId);
        screen.put(FormField.TRANSFER_ACCOUNT, transferAccountId);
        screen.put(FormField.PRIMARY_CARD_HOLDER, primaryCardHolder);
    }
}
