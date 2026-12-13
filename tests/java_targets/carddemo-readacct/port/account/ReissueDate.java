package com.gitgalaxy.modernized.account;

/**
 * The reissue date as the snapshot extract carries it: CardDemo's date routine COBDATFT (app/asm/COBDATFT.asm)
 * turning `YYYY-MM-DD` into `YYYYMMDD`. The routine writes those eight characters only; the column is ten wide, and
 * its last two stay blank.
 */
public final class ReissueDate {

    private ReissueDate() {
    }

    /** `2025-05-20` -> `20250520  `: the year, month and day characters wherever they are, no checking (as COBDATFT). */
    public static String compact(String isoDate) {
        return isoDate.substring(0, 4) + isoDate.substring(5, 7) + isoDate.substring(8, 10) + "  ";
    }
}
