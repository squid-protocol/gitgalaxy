package com.gitgalaxy.modernized.interest;

import com.gitgalaxy.modernized.batchjob.Money;

import java.math.BigDecimal;

/** The yearly interest rate, in percent, of one group of accounts for one transaction type and category (CVTRA02Y). */
public record DisclosureGroup(BigDecimal yearlyRate) {

    /** The group whose rates apply when an account's own group has none. */
    public static final String DEFAULT = "DEFAULT   ";

    public static DisclosureGroup parse(String record) {
        return new DisclosureGroup(Money.parse(record.substring(16, 22)));
    }

    public static String key(String group, String type, String category) {
        return group + type + category;
    }
}
