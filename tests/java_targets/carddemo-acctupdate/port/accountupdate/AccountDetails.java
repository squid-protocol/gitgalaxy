package com.gitgalaxy.modernized.accountupdate;

import com.gitgalaxy.modernized.online.Account;
import com.gitgalaxy.modernized.online.Decimal;
import com.gitgalaxy.modernized.online.Text;

import java.math.BigDecimal;
import java.util.Map;

/**
 * An account as the update screen holds it, every field at its full width: amounts as the record has them (zoned, with
 * two decimals), dates as {@code YYYYMMDD}.
 */
record AccountDetails(String id, String activeStatus, String balance, String creditLimit, String cashCreditLimit,
        String openDate, String expiryDate, String reissueDate, String cycleCredit, String cycleDebit, String group) {

    static final int WIDTH = 106;

    /** An account that was not found and is not shown. Its zeros have no sign: only showing an amount gives it one. */
    static final AccountDetails UNREAD = parse("0".repeat(11) + " " + "0".repeat(36) + " ".repeat(24)
            + "0".repeat(24) + " ".repeat(10));

    /** What is remembered while no account has been found. */
    static final AccountDetails UNSENT = parse("\0".repeat(WIDTH));

    static AccountDetails of(Account account) {
        return new AccountDetails(account.id(), account.activeStatus(), zoned(account.balance()),
                zoned(account.creditLimit()), zoned(account.cashCreditLimit()),
                DateText.withoutDashes(account.openDate()), DateText.withoutDashes(account.expiryDate()),
                DateText.withoutDashes(account.reissueDate()), zoned(account.cycleCredit()),
                zoned(account.cycleDebit()), Text.fit(account.group(), 10));
    }

    static AccountDetails parse(String text) {
        return new AccountDetails(text.substring(0, 11), text.substring(11, 12), text.substring(12, 24),
                text.substring(24, 36), text.substring(36, 48), text.substring(48, 56), text.substring(56, 64),
                text.substring(64, 72), text.substring(72, 84), text.substring(84, 96), text.substring(96, 106));
    }

    String format() {
        return id + activeStatus + balance + creditLimit + cashCreditLimit + openDate + expiryDate + reissueDate
                + cycleCredit + cycleDebit + group;
    }

    /** Source defect, kept: the new record has no room for the zip code, and the group is written in its place. */
    Account toRecord() {
        return new Account(id, activeStatus, amount(balance), amount(creditLimit), amount(cashCreditLimit),
                DateText.withDashes(openDate), DateText.withDashes(expiryDate), DateText.withDashes(reissueDate),
                amount(cycleCredit), amount(cycleDebit), group, "");
    }

    static String zoned(BigDecimal amount) {
        return Decimal.format(amount, 12, 2);
    }

    private static BigDecimal amount(String zoned) {
        return Decimal.parse(zoned, 2);
    }

    boolean saysTheSameAs(AccountDetails other) {
        return id.equals(other.id) && Text.upperCase(activeStatus).equals(Text.upperCase(other.activeStatus))
                && balance.equals(other.balance) && creditLimit.equals(other.creditLimit)
                && cashCreditLimit.equals(other.cashCreditLimit) && openDate.equals(other.openDate)
                && expiryDate.equals(other.expiryDate) && reissueDate.equals(other.reissueDate)
                && cycleCredit.equals(other.cycleCredit) && cycleDebit.equals(other.cycleDebit)
                && CustomerDetails.sameWords(group, other.group);
    }

    boolean isStillIn(Account account) {
        AccountDetails current = of(account);
        return activeStatus.equals(current.activeStatus) && amount(balance).equals(account.balance())
                && amount(creditLimit).equals(account.creditLimit())
                && amount(cashCreditLimit).equals(account.cashCreditLimit())
                && amount(cycleCredit).equals(account.cycleCredit())
                && amount(cycleDebit).equals(account.cycleDebit())
                && openDate.equals(current.openDate) && expiryDate.equals(current.expiryDate)
                && reissueDate.equals(current.reissueDate)
                && Text.upperCase(group).equals(Text.upperCase(current.group));
    }

    void fillIn(Map<FormField, String> screen) {
        screen.put(FormField.ACTIVE_STATUS, activeStatus);
        screen.put(FormField.BALANCE, Decimal.grouped(amount(balance)));
        screen.put(FormField.CREDIT_LIMIT, Decimal.grouped(amount(creditLimit)));
        screen.put(FormField.CASH_CREDIT_LIMIT, Decimal.grouped(amount(cashCreditLimit)));
        screen.put(FormField.CYCLE_CREDIT, Decimal.grouped(amount(cycleCredit)));
        screen.put(FormField.CYCLE_DEBIT, Decimal.grouped(amount(cycleDebit)));
        DateText.fillIn(screen, FormField.OPEN_YEAR, FormField.OPEN_MONTH, FormField.OPEN_DAY, openDate);
        DateText.fillIn(screen, FormField.EXPIRY_YEAR, FormField.EXPIRY_MONTH, FormField.EXPIRY_DAY, expiryDate);
        DateText.fillIn(screen, FormField.REISSUE_YEAR, FormField.REISSUE_MONTH, FormField.REISSUE_DAY, reissueDate);
        screen.put(FormField.GROUP, group);
    }
}
