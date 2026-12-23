package com.gitgalaxy.modernized.errorlog;

import java.nio.charset.Charset;
import java.util.Arrays;

/** CA-ERROR-MSG, the second line of a GenApp incident: "COMMAREA=" and the request's first 90 bytes. */
public record CaErrorMsg(byte[] caData) {

    private static final String LABEL = "COMMAREA=";
    private static final int DATA_LENGTH = 90;

    /** The record as the error log receives it: 99 bytes, the request space-padded on the right. */
    public byte[] toBytes(Charset cs) {
        byte[] bytes = (LABEL + " ".repeat(DATA_LENGTH)).getBytes(cs);
        System.arraycopy(caData, 0, bytes, LABEL.length(), Math.min(caData.length, DATA_LENGTH));
        return bytes;
    }

    /** Of a request's COMMAREA: its first 90 bytes, or all of a shorter one. */
    public static CaErrorMsg of(byte[] commarea, int length) {
        return new CaErrorMsg(Arrays.copyOf(commarea, Math.min(length, DATA_LENGTH)));
    }
}
