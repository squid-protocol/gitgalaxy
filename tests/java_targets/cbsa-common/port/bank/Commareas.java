package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.dto.contract.DelaccDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.InqaccDfhcommarea;

/** The requests several programs share, byte for byte. */
public final class Commareas {

    /** Delete account (copybook DELACC; the screen that calls it names it PARMS-SUBPGM). */
    public static final AreaLayout<DelaccDfhcommarea> DELETE_ACCOUNT = AreaLayout.of(DelaccDfhcommarea.class,
            DelaccDfhcommarea::new, (bytes, text) -> DelaccDfhcommarea.fromRecord(bytes, text, AreaLayout.POINTER_BYTES),
            (area, text) -> area.toRecord(text, AreaLayout.POINTER_BYTES));

    /** Inquire about an account (copybook INQACC). */
    public static final AreaLayout<InqaccDfhcommarea> INQUIRE_ACCOUNT = AreaLayout.of(InqaccDfhcommarea.class,
            InqaccDfhcommarea::new, (bytes, text) -> InqaccDfhcommarea.fromRecord(bytes, text, AreaLayout.POINTER_BYTES),
            (area, text) -> area.toRecord(text, AreaLayout.POINTER_BYTES));

    private Commareas() {
    }
}
