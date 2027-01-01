package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.dto.contract.AbndprocDfhcommarea;

/** What a program tells ABNDPROC about a failure, for the abend log (copybook ABNDINFO). */
public record Incident(String abendCode, int response, int reason, int sqlCode, String message) {

    static final AreaLayout<AbndprocDfhcommarea> LAYOUT = AreaLayout.of(AbndprocDfhcommarea.class,
            AbndprocDfhcommarea::new, AbndprocDfhcommarea::fromRecord, AbndprocDfhcommarea::toRecord);

    /** A failed CICS command: {@code what} went wrong, then its two response codes. */
    public static Incident ofCommand(String abendCode, int response, int reason, String what) {
        return new Incident(abendCode, response, reason, 0,
                what + "EIBRESP=" + code(response) + " RESP2=" + code(reason));
    }

    /** A code as the log shows it: a sign and eight digits. */
    public static String code(int code) {
        return (code < 0 ? "-" : "+") + Text.digits(code, 8);
    }
}
