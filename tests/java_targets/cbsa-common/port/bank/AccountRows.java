package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.dto.db2.AccountRow;

import java.math.BigDecimal;
import java.sql.Date;
import java.time.LocalDate;
import java.util.Map;

/** Rows of the ACCOUNT table. */
public final class AccountRows {

    private AccountRows() {
    }

    /** The key of an account of the branch: {@code number} is eight digits. */
    public static Map<String, Object> key(String number) {
        return Map.of("hvAccountAccNo", number, "hvAccountSortcode", Text.digits(BankTask.SORT_CODE, 6));
    }

    public static AccountRow row(Map<String, Object> columns) {
        AccountRow row = new AccountRow();
        row.setAccountEyecatcher((String) columns.get("ACCOUNT_EYECATCHER"));
        row.setAccountCustomerNumber((String) columns.get("ACCOUNT_CUSTOMER_NUMBER"));
        row.setAccountSortcode((String) columns.get("ACCOUNT_SORTCODE"));
        row.setAccountNumber((String) columns.get("ACCOUNT_NUMBER"));
        row.setAccountType((String) columns.get("ACCOUNT_TYPE"));
        row.setAccountInterestRate((BigDecimal) columns.get("ACCOUNT_INTEREST_RATE"));
        row.setAccountOpened(date(columns.get("ACCOUNT_OPENED")));
        row.setAccountOverdraftLimit(((Number) columns.get("ACCOUNT_OVERDRAFT_LIMIT")).intValue());
        row.setAccountLastStatement(date(columns.get("ACCOUNT_LAST_STATEMENT")));
        row.setAccountNextStatement(date(columns.get("ACCOUNT_NEXT_STATEMENT")));
        row.setAccountAvailableBalance((BigDecimal) columns.get("ACCOUNT_AVAILABLE_BALANCE"));
        row.setAccountActualBalance((BigDecimal) columns.get("ACCOUNT_ACTUAL_BALANCE"));
        return row;
    }

    private static LocalDate date(Object column) {
        return ((Date) column).toLocalDate();
    }
}
