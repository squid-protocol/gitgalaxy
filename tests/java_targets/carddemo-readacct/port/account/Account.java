package com.gitgalaxy.modernized.account;

import java.math.BigDecimal;

/**
 * A CardDemo account as the account master holds it (copybook CVACT01Y). Amounts are exact decimals with two
 * places; dates are the master's `YYYY-MM-DD` text, kept as text because the job copies them byte for byte.
 */
public record Account(
        long id,
        String activeStatus,
        BigDecimal currentBalance,
        BigDecimal creditLimit,
        BigDecimal cashCreditLimit,
        String openDate,
        String expirationDate,
        String reissueDate,
        BigDecimal cycleCredit,
        BigDecimal cycleDebit,
        String addressZip,
        String groupId) {

    /** The reissue date's year: its first four characters. */
    public String reissueYear() {
        return reissueDate.substring(0, 4);
    }
}
