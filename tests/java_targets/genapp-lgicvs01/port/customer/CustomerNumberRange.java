package com.gitgalaxy.modernized.customer;

import java.math.BigDecimal;

/** The lowest and highest customer number the control queue names. */
public record CustomerNumberRange(BigDecimal low, BigDecimal high) {

    /** LGICVS01 starts both ends at this number before it reads the queue. */
    public static final BigDecimal FIRST_NUMBER = BigDecimal.valueOf(1_000_001);
}
