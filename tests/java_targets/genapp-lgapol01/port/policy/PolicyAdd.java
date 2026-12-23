package com.gitgalaxy.modernized.policy;

/** A new policy as the request COMMAREA carries it (LGCMAREA), and the answers the request can get. */
public final class PolicyAdd {

    private static final int HEADER_LENGTH = 28;

    private PolicyAdd() {
    }

    /** CA-RETURN-CODE. */
    public enum ReturnCode {
        OK("00"), UNKNOWN_CUSTOMER("70"), DATABASE_ERROR("90"), TOO_SHORT("98"), UNKNOWN_REQUEST("99");

        private final String code;

        ReturnCode(String code) {
            this.code = code;
        }

        public String code() {
            return code;
        }
    }

    /** CA-REQUEST-ID, with DB2-POLICYTYPE and the shortest COMMAREA LGAPDB01 takes for it. */
    public enum RequestType {
        ENDOWMENT("01AEND", "E", 124), HOUSE("01AHOU", "H", 130), MOTOR("01AMOT", "M", 137),
        COMMERCIAL("01ACOM", "C", 1174);

        private final String id;
        private final String policyType;
        private final int requiredLength;

        RequestType(String id, String policyType, int policyLength) {
            this.id = id;
            this.policyType = policyType;
            this.requiredLength = HEADER_LENGTH + policyLength;
        }

        public String policyType() {
            return policyType;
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

    /** The POLICY columns a request supplies. */
    public record Policy(String issueDate, String expiryDate, long brokerId, String brokersRef, long payment) {
    }

    /** {@code padding} is what the request carries past the endowment's own fields: null when it carries nothing. */
    public record Endowment(String withProfits, String equities, String managedFund, String fundName, long term,
            long sumAssured, String lifeAssured, String padding) {
    }

    public record House(String propertyType, long bedrooms, long value, String houseName, String houseNumber,
            String postcode) {
    }

    public record Motor(String make, String model, long value, String regNumber, String colour, long cc,
            String manufactured, long premium, long accidents) {
    }

    /** One insured risk of a commercial policy. */
    public record Cover(long peril, long premium) {
    }

    /** The commercial row also carries the new policy's stamp and the request's two dates. */
    public record Commercial(String requestDate, String startDate, String renewalDate, String address,
            String postcode, String latitude, String longitude, String customer, String propertyType, Cover fire,
            Cover crime, Cover flood, Cover weather, long status, String rejectionReason) {
    }
}
