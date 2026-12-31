package com.gitgalaxy.modernized.accountupdate;

/**
 * The fields of the account update screen, in the order the cursor looks for the first wrong one: their name on the
 * map, and their width.
 */
public enum FormField {

    ACCOUNT("ACCTSID", 11),
    ACTIVE_STATUS("ACSTTUS", 1),
    OPEN_YEAR("OPNYEAR", 4),
    OPEN_MONTH("OPNMON", 2),
    OPEN_DAY("OPNDAY", 2),
    CREDIT_LIMIT("ACRDLIM", 15),
    EXPIRY_YEAR("EXPYEAR", 4),
    EXPIRY_MONTH("EXPMON", 2),
    EXPIRY_DAY("EXPDAY", 2),
    CASH_CREDIT_LIMIT("ACSHLIM", 15),
    REISSUE_YEAR("RISYEAR", 4),
    REISSUE_MONTH("RISMON", 2),
    REISSUE_DAY("RISDAY", 2),
    BALANCE("ACURBAL", 15),
    CYCLE_CREDIT("ACRCYCR", 15),
    CYCLE_DEBIT("ACRCYDB", 15),
    GROUP("AADDGRP", 10),
    CUSTOMER_ID("ACSTNUM", 9),
    SSN_AREA("ACTSSN1", 3),
    SSN_GROUP("ACTSSN2", 2),
    SSN_SERIAL("ACTSSN3", 4),
    BIRTH_YEAR("DOBYEAR", 4),
    BIRTH_MONTH("DOBMON", 2),
    BIRTH_DAY("DOBDAY", 2),
    CREDIT_SCORE("ACSTFCO", 3),
    FIRST_NAME("ACSFNAM", 25),
    MIDDLE_NAME("ACSMNAM", 25),
    LAST_NAME("ACSLNAM", 25),
    ADDRESS_LINE_1("ACSADL1", 50),
    ADDRESS_LINE_2("ACSADL2", 50),
    STATE("ACSSTTE", 2),
    ZIP("ACSZIPC", 5),
    CITY("ACSCITY", 50),
    COUNTRY("ACSCTRY", 3),
    PHONE_1_AREA("ACSPH1A", 3),
    PHONE_1_PREFIX("ACSPH1B", 3),
    PHONE_1_LINE("ACSPH1C", 4),
    PHONE_2_AREA("ACSPH2A", 3),
    PHONE_2_PREFIX("ACSPH2B", 3),
    PHONE_2_LINE("ACSPH2C", 4),
    GOVERNMENT_ID("ACSGOVT", 20),
    TRANSFER_ACCOUNT("ACSEFTC", 10),
    PRIMARY_CARD_HOLDER("ACSPFLG", 1);

    private final String mapName;
    private final int width;

    FormField(String mapName, int width) {
        this.mapName = mapName;
        this.width = width;
    }

    public String mapName() {
        return mapName;
    }

    public int width() {
        return width;
    }
}
