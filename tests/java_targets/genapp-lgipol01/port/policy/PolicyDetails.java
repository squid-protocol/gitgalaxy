package com.gitgalaxy.modernized.policy;

/**
 * What an inquiry answers about a policy, as LGPOLICY lays it out. Each record's text() is its fixed-width place in
 * the COMMAREA: a text left-justified and space-filled, a number its low-order digits (unsigned, zero-filled).
 */
public final class PolicyDetails {

    private PolicyDetails() {
    }

    /** DB2-POLICY-COMMON, 72 characters: the columns of the POLICY table. */
    public record Common(String issueDate, String expiryDate, String lastChanged, long brokerId, String brokersRef,
            long payment) {
        public String text() {
            return fit(issueDate, 10) + fit(expiryDate, 10) + fit(lastChanged, 26) + digits(brokerId, 10)
                    + fit(brokersRef, 10) + digits(payment, 6);
        }
    }

    /** DB2-ENDOW-FIXED, 52 characters. */
    public record Endowment(String withProfits, String equities, String managedFund, String fundName, long term,
            long sumAssured, String lifeAssured) {
        public String text() {
            return fit(withProfits, 1) + fit(equities, 1) + fit(managedFund, 1) + fit(fundName, 10) + digits(term, 2)
                    + digits(sumAssured, 6) + fit(lifeAssured, 31);
        }
    }

    /** DB2-HOUSE, 58 characters. */
    public record House(String propertyType, long bedrooms, long value, String houseName, String houseNumber,
            String postcode) {
        public String text() {
            return fit(propertyType, 15) + digits(bedrooms, 3) + digits(value, 8) + fit(houseName, 20)
                    + fit(houseNumber, 4) + fit(postcode, 8);
        }
    }

    /** DB2-MOTOR, 77 characters. */
    public record Motor(String make, String model, long value, String regNumber, String colour, long cc,
            String manufactured, long premium, long accidents) {
        public String text() {
            return fit(make, 15) + fit(model, 15) + digits(value, 6) + fit(regNumber, 7) + fit(colour, 8)
                    + digits(cc, 4) + fit(manufactured, 10) + digits(premium, 6) + digits(accidents, 6);
        }
    }

    /** One of a commercial policy's four perils: how exposed, and what it costs. */
    public record Peril(long peril, long premium) {
        String text() {
            return digits(peril, 4) + digits(premium, 8);
        }
    }

    /** DB2-COMMERCIAL, 1102 characters. */
    public record Commercial(String address, String postcode, String latitude, String longitude, String customer,
            String propertyType, Peril fire, Peril crime, Peril flood, Peril weather, long status,
            String rejectReason) {
        public String text() {
            return fit(address, 255) + fit(postcode, 8) + fit(latitude, 11) + fit(longitude, 11) + fit(customer, 255)
                    + fit(propertyType, 255) + fire.text() + crime.text() + flood.text() + weather.text()
                    + digits(status, 4) + fit(rejectReason, 255);
        }
    }

    private static String fit(String text, int width) {
        return text.length() >= width ? text.substring(0, width) : text + " ".repeat(width - text.length());
    }

    private static String digits(long value, int width) {
        String all = "0".repeat(width) + Long.toString(Math.abs(value));
        return all.substring(all.length() - width);
    }
}
