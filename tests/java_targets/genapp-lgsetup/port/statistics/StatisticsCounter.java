package com.gitgalaxy.modernized.statistics;

import java.util.List;
import java.util.stream.Stream;

/**
 * One of GenApp's statistics counters in the pool GENA: how many times a request ended with a result. The counter's
 * name is "GENA", the six characters of the request and the two of the result. LGSETUP sets every one to zero and
 * LGASTAT1 counts into them.
 */
public record StatisticsCounter(String request, String result) {

    public static final String POOL = "GENA";
    public static final String SUCCEEDED = "00";
    public static final String FAILED = "99";

    /** The requests that have counters, in the order LGSETUP resets them. */
    private static final List<String> REQUESTS = List.of(
            "01ICUS", "01ACUS", "01IMOT", "01AMOT", "01DMOT", "01UMOT", "01IEND", "01AEND", "01DEND",
            "01UEND", "01IHOU", "01AHOU", "01DHOU", "01UHOU", "01ICOM", "01ACOM", "01DCOM", "01UCUS");

    /** The counter a finished request is counted in: some requests share one, and any result but 00 is a failure. */
    public static StatisticsCounter counting(String request, String result) {
        String counted = switch (request) {
            case "02ACUS" -> "01ACUS";
            case "02ICOM", "03ICOM", "05ICOM" -> "01ICOM";
            default -> request;
        };
        return new StatisticsCounter(counted, SUCCEEDED.equals(result) ? SUCCEEDED : FAILED);
    }

    /** Every counter: each request's successes, then its failures. */
    public static List<StatisticsCounter> all() {
        return REQUESTS.stream()
                .flatMap(r -> Stream.of(new StatisticsCounter(r, SUCCEEDED), new StatisticsCounter(r, FAILED)))
                .toList();
    }

    public String counterName() {
        return (POOL + request + result).strip();
    }
}
