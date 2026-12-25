package com.gitgalaxy.modernized.policy;

import java.nio.charset.Charset;
import java.util.Arrays;

/**
 * WF-POLICY-INFO, the 64-byte record of the policy file: its key, then 43 bytes whose layout follows the policy's
 * type (the copybook's REDEFINES). Numbers in those bytes are kept as the characters the record holds.
 */
public record PolicyInfo(PolicyKey policyKey, PolicyData policyData) {

    private static final int DATA_LENGTH = 43;

    /** WF-POLICY-DATA: one view per policy type. */
    public sealed interface PolicyData {
        String text();
    }

    /** WF-C-POLICY-DATA, a commercial policy. */
    public record CommercialData(String postcode, String status, String customer) implements PolicyData {
        @Override
        public String text() {
            return fit(postcode, 8) + fit(status, 4) + fit(customer, 31);
        }
    }

    /** WF-E-POLICY-DATA, an endowment policy. */
    public record EndowmentData(String withProfits, String equities, String managedFund, String fundName,
            String lifeAssured) implements PolicyData {
        @Override
        public String text() {
            return fit(withProfits, 1) + fit(equities, 1) + fit(managedFund, 1) + fit(fundName, 10)
                    + fit(lifeAssured, 30);
        }
    }

    /** WF-H-POLICY-DATA, a house policy. */
    public record HouseData(String propertyType, String bedrooms, String value, String postcode, String houseName)
            implements PolicyData {
        @Override
        public String text() {
            return fit(propertyType, 15) + fit(bedrooms, 3) + fit(value, 8) + fit(postcode, 8) + fit(houseName, 9);
        }
    }

    /** WF-M-POLICY-DATA, a motor policy. */
    public record MotorData(String make, String model, String value, String regnumber) implements PolicyData {
        @Override
        public String text() {
            return fit(make, 15) + fit(model, 15) + fit(value, 6) + fit(regnumber, 7);
        }
    }

    /** A type the program does not know: the data is blank. */
    public record NoData() implements PolicyData {
        @Override
        public String text() {
            return " ".repeat(DATA_LENGTH);
        }
    }

    /** The record as the file receives it. */
    public byte[] toBytes(Charset cs) {
        byte[] key = policyKey.toBytes(cs);
        byte[] data = policyData.text().getBytes(cs);
        byte[] record = Arrays.copyOf(key, key.length + DATA_LENGTH);
        System.arraycopy(data, 0, record, key.length, DATA_LENGTH);
        return record;
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }
}
