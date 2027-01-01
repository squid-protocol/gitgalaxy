package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.dto.contract.DelaccDfhcommarea;
import com.gitgalaxy.modernized.dto.contract.InqaccDfhcommarea;

/** The requests several programs share, byte for byte. */
public final class Commareas {

    /** Delete account (copybook DELACC; the screen that calls it names it PARMS-SUBPGM). */
    public static final AreaLayout<DelaccDfhcommarea> DELETE_ACCOUNT = AreaLayout.of(DelaccDfhcommarea.class,
            DelaccDfhcommarea::new, "parmsSubpgmEye:4", "parmsSubpgmCustno:10", "parmsSubpgmScode:6",
            "parmsSubpgmAccno:#8", "parmsSubpgmAccType:8", "parmsSubpgmIntRate:#6.2", "parmsSubpgmOpened:#8",
            "parmsSubpgmOverdraft:#8", "parmsSubpgmLastStmtDt:#8", "parmsSubpgmNextStmtDt:#8",
            "parmsSubpgmAvailBal:s12.2", "parmsSubpgmActualBal:s12.2", "parmsSubpgmSuccess:1", "parmsSubpgmFailCd:1",
            "parmsSubpgmDelSuccess:1", "parmsSubpgmDelFailCd:1", "parmsSubpgmDelApplid:8", "parmsSubpgmDelPcb1:@8",
            "parmsSubpgmDelPcb2:@8", "parmsSubpgmDelPcb3:@8");

    /** Inquire about an account (copybook INQACC). */
    public static final AreaLayout<InqaccDfhcommarea> INQUIRE_ACCOUNT = AreaLayout.of(InqaccDfhcommarea.class,
            InqaccDfhcommarea::new, "inqaccEye:4", "inqaccCustno:#10", "inqaccScode:#6", "inqaccAccno:#8",
            "inqaccAccType:8", "inqaccIntRate:#6.2", "inqaccOpened:#8", "inqaccOverdraft:#8", "inqaccLastStmtDt:#8",
            "inqaccNextStmtDt:#8", "inqaccAvailBal:s12.2", "inqaccActualBal:s12.2", "inqaccSuccess:1",
            "inqaccPcb1Pointer:@8");

    private Commareas() {
    }
}
