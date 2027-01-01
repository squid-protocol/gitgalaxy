package com.gitgalaxy.modernized.accountdisplay;

import com.gitgalaxy.modernized.bank.Decimal;
import com.gitgalaxy.modernized.bank.Screen;
import com.gitgalaxy.modernized.bank.Text;
import com.gitgalaxy.modernized.dto.contract.InqaccDfhcommarea;

import java.math.BigDecimal;

/** The display-account screen: one account number to type, and the account it belongs to. */
public final class AccountScreen {

    private static final String TYPED_NUMBER = "ACCNO";
    private static final String SHOWN_NUMBER = "ACCNO2";
    private static final String SORT_CODE = "SORTC";

    private final Screen fields;

    public AccountScreen(Screen fields) {
        this.fields = fields;
    }

    public static AccountScreen empty() {
        return new AccountScreen(new Screen().clear());
    }

    public Screen fields() {
        return fields;
    }

    /** The account number as typed: eight characters, all LOW-VALUES when the terminal sent none. */
    public String typedNumber() {
        return fields.get(TYPED_NUMBER, 8);
    }

    public void setTypedNumber(String number) {
        fields.set(TYPED_NUMBER, number);
    }

    public void askForNumber() {
        fields.cursorAt(TYPED_NUMBER);
    }

    /** The number of the account on display, 0 when there is none. */
    public int shownNumber() {
        return (int) (Text.enteredNumber(fields.get(SHOWN_NUMBER, 10)) % 100_000_000);
    }

    public void message(String text) {
        fields.set("MESSAGE", text);
    }

    public void showSortCode(String sortCode) {
        fields.set(SORT_CODE, sortCode);
    }

    public void show(InqaccDfhcommarea account) {
        fields.set(SORT_CODE, Text.digits(account.getInqaccScode(), 6));
        fields.set("CUSTNO", Text.digits(account.getInqaccCustno(), 10));
        fields.set(SHOWN_NUMBER, Text.digits(account.getInqaccAccno(), 8));
        fields.set("ACTYPE", account.getInqaccAccType());
        showRate(account.getInqaccIntRate());
        showDate("OPEN", Text.digits(account.getInqaccOpened(), 8));
        fields.set("OVERDR", Text.digits(account.getInqaccOverdraft(), 8));
        showDate("LSTMT", Text.digits(account.getInqaccLastStmtDt(), 8));
        showDate("NSTMT", Text.digits(account.getInqaccNextStmtDt(), 8));
        showBalances(account.getInqaccAvailBal(), account.getInqaccActualBal());
    }

    /** Takes the account off the screen; the rate and the balances show zero. */
    public void showNoAccount() {
        for (String field : new String[] {SORT_CODE, "CUSTNO", SHOWN_NUMBER, "ACTYPE", "OVERDR"}) {
            fields.set(field, "");
        }
        for (String date : new String[] {"OPEN", "LSTMT", "NSTMT"}) {
            showDate(date, " ".repeat(8));
        }
        showRate(BigDecimal.ZERO);
        showBalances(BigDecimal.ZERO, BigDecimal.ZERO);
    }

    private void showDate(String field, String ddmmyyyy) {
        fields.set(field + "DD", ddmmyyyy.substring(0, 2));
        fields.set(field + "MM", ddmmyyyy.substring(2, 4));
        fields.set(field + "YY", ddmmyyyy.substring(4));
    }

    private void showRate(BigDecimal rate) {
        fields.set("INTRT", Decimal.signed(rate, 4).substring(1));
    }

    private void showBalances(BigDecimal available, BigDecimal actual) {
        fields.set("AVBAL", Decimal.signed(available, 10));
        fields.set("ACTBAL", Decimal.signed(actual, 10));
    }
}
