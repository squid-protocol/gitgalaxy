package com.gitgalaxy.modernized.policy;

import java.nio.charset.Charset;

/**
 * WRITE-MSG's first 32 bytes, the inquiry's answer: whether a policy of the asked type was found, and its key. When
 * none was, the key shown is the program's placeholder: the type stays 'X' and both numbers are 13.
 */
public record PolicyInquiryAnswer(boolean found, PolicyKey policyKey) {

    private static final PolicyKey NO_POLICY = new PolicyKey("X", "0000000013", "0000000013");

    public static PolicyInquiryAnswer found(PolicyKey policyKey) {
        return new PolicyInquiryAnswer(true, policyKey);
    }

    public static PolicyInquiryAnswer notFound() {
        return new PolicyInquiryAnswer(false, NO_POLICY);
    }

    /** WRITE-MSG-TEXT. */
    public String label() {
        return found ? "Policy Key=" : "Policy Bad=";
    }

    /** The label and the 21-byte key. */
    public String text(Charset cs) {
        return label() + new String(policyKey.toBytes(cs), cs);
    }
}
