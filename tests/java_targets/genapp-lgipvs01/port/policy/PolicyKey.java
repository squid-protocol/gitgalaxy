package com.gitgalaxy.modernized.policy;

import java.nio.charset.Charset;

/** WF-POLICY-KEY, the 21-byte key of the policy file: the policy's type, its customer and its number. */
public record PolicyKey(String requestId, String customerNum, String policyNum) {

    /** The key as CICS receives it in RIDFLD. */
    public byte[] toBytes(Charset cs) {
        return (fit(requestId, 1) + fit(customerNum, 10) + fit(policyNum, 10)).getBytes(cs);
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }
}
