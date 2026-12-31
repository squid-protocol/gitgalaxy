package com.gitgalaxy.modernized.online;

import com.gitgalaxy.modernized.cobolrt.Funcs;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Optional;

/** Numbers as a user may type them: with blanks around them, a sign and a decimal point. */
public final class EnteredNumber {

    private EnteredNumber() {
    }

    public static Optional<BigDecimal> parse(String typed) {
        return Funcs.testNumval(typed).signum() == 0 ? Optional.of(Funcs.numval(typed)) : Optional.empty();
    }

    /** An amount of money: commas and a currency sign are allowed too, and decimals after the second are dropped. */
    public static Optional<BigDecimal> parseAmount(String typed) {
        return Funcs.testNumvalC(typed).signum() != 0 ? Optional.empty()
                : Optional.of(Funcs.numvalC(typed).setScale(2, RoundingMode.DOWN));
    }
}
