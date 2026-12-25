package com.gitgalaxy.modernized.customer;

import java.nio.charset.Charset;

/** The inquiry's answer, 24 bytes: the label and the ten digits of the customer number found. */
public record HighCustomerAnswer(String customerNumber) {

    public static final String LABEL = "HIGH CUSTOMER=";

    public String text() {
        return LABEL + customerNumber;
    }

    public byte[] toBytes(Charset charset) {
        return text().getBytes(charset);
    }
}
