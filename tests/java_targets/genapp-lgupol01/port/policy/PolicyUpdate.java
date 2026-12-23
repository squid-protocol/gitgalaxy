package com.gitgalaxy.modernized.policy;

/** A policy update as the request COMMAREA carries it (LGCMAREA), and the answers it can get. */
public final class PolicyUpdate {

    private static final int HEADER_LENGTH = 28;

    private PolicyUpdate() {
    }

    /** CA-RETURN-CODE. */
    public enum ReturnCode {
        OK("00"), NOT_FOUND("01"), CHANGED_SINCE_READ("02"), DATABASE_ERROR("90"), TOO_SHORT("98"),
        UNKNOWN_REQUEST("99");

        private final String code;

        ReturnCode(String code) {
            this.code = code;
        }

        public String code() {
            return code;
        }
    }

    /** CA-REQUEST-ID, with the shortest COMMAREA LGUPOL01 takes for it. */
    public enum RequestType {
        ENDOWMENT("01UEND", 124), HOUSE("01UHOU", 130), MOTOR("01UMOT", 137);

        private final String id;
        private final int requiredLength;

        RequestType(String id, int policyLength) {
            this.id = id;
            this.requiredLength = HEADER_LENGTH + policyLength;
        }

        public int requiredLength() {
            return requiredLength;
        }

        /** Null: no type this service knows. */
        public static RequestType of(String id) {
            for (RequestType type : values()) {
                if (type.id.equals(id)) {
                    return type;
                }
            }
            return null;
        }
    }

    /** The POLICY columns an update rewrites. */
    public record Policy(String issueDate, String expiryDate, long brokerId, String brokersRef) {
    }

    public record Endowment(String withProfits, String equities, String managedFund, String fundName, long term,
            long sumAssured, String lifeAssured) {
    }

    public record House(String propertyType, long bedrooms, long value, String houseName, String houseNumber,
            String postcode) {
    }

    public record Motor(String make, String model, long value, String regNumber, String colour, long cc,
            String manufactured, long premium, long accidents) {
    }
}
