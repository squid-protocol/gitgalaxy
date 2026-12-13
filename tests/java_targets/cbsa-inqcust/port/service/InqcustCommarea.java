package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Figurative;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.customer.Customer;
import com.gitgalaxy.modernized.customer.InquiryStatus;
import com.gitgalaxy.modernized.dto.contract.InqcustDfhcommarea;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.Arrays;

/**
 * The COMMAREA a caller LINKs INQCUST with (copybook INQCUST): the request's customer number in, the customer and the
 * outcome flags out. It is bytes at the boundary -- the caller's typed DTO, or its raw area -- read and written here
 * only; a caller sees the answer when the program returns (or abends, when it was LINKed).
 */
final class InqcustCommarea {

    static final int LENGTH = 269;
    /** The area the program addresses: the largest COMMAREA its region passes (bytes past INQCUST's own stay as passed). */
    private static final int AREA = 1985;

    private final Charset cs;
    private final Storage s = new Storage(AREA);
    private Runnable toCaller = () -> { };
    private byte[] whole;  // an exact COMMAREA shorter than the area: the full area, restored at the end
    private int calen;

    private InqcustCommarea(Charset cs) {
        this.cs = cs;
        byte[] init = (" ".repeat(10) + "0".repeat(10) + " ".repeat(220) + "0".repeat(19) + "  ").getBytes(cs);
        System.arraycopy(init, 0, s.bytes, 0, init.length);  // (the PCB pointer and past: binary zeros)
    }

    /** The task's COMMAREA: a typed DTO, raw bytes, or the bytes a LINK passed. */
    static InqcustCommarea bind(CicsTask task, Charset cs) {
        InqcustCommarea ca = new InqcustCommarea(cs);
        Object passed = task.hasCommarea() ? task.commarea(Object.class) : null;
        if (passed instanceof InqcustDfhcommarea dto) {
            ca.fromDto(dto);
            ca.toCaller = () -> ca.toDto(dto);
            ca.calen = DetCics.eibCalen(task, LENGTH);
        }
        ca.s.beyond = null;
        if (passed instanceof byte[] raw0) {
            byte[] raw = DetCics.commareaIn(raw0, cs);
            DetCics.loadCommarea(ca.s, raw);
            ca.calen = DetCics.eibCalen(task, raw.length);
        }
        byte[] raw = task.linkArea();
        if (raw != null) {
            DetCics.loadCommarea(ca.s, raw);
            int keep = ca.s.bytes.length;
            Runnable typed = ca.toCaller;
            ca.toCaller = () -> {
                System.arraycopy(ca.s.bytes, 0, raw, 0, Math.min(raw.length, keep));
                if (ca.s.beyond != null) {
                    System.arraycopy(ca.s.beyond, 0, raw, keep, raw.length - keep);
                }
                typed.run();
            };
        }
        if (task.exactCommarea() && ca.calen < ca.s.bytes.length) {
            ca.whole = ca.s.bytes;
            ca.s.bytes = Arrays.copyOf(ca.whole, ca.calen);
            Runnable typed = ca.toCaller;
            byte[] full = ca.whole;
            ca.toCaller = () -> {
                DetCics.restoreCommarea(ca.s, full);
                typed.run();
            };
            if (ca.calen < 261) {  // the program sets its outcome flags first: past a shorter COMMAREA
                ca.close();
                throw new DetCics.PastFrom("COMMAREA past EIBCALEN (" + ca.calen + " bytes): not modelled");
            }
        }
        return ca;
    }

    /** The customer number asked for. */
    long requestedNumber() {
        return Cobol.cmpNum(Field.zoned(s, 10, 10, 0, false, false, false), cs).longValue();
    }

    /** The outcome flags, and the customer when one was found (or blank name and address for a number not on file). */
    void answer(InquiryStatus status, Customer found, boolean clearNameAndAddress) {
        flags(status);
        if (found != null) {
            text(0, 4, found.eyecatcher());
            text(4, 6, String.format("%06d", found.key().sortCode()));
            Cobol.store(Field.zoned(s, 10, 10, 0, false, false, false), BigDecimal.valueOf(found.key().number()), false, cs);
            text(20, 60, found.name());
            text(80, 160, found.address());
            text(240, 8, found.dateOfBirth().digits());
            Cobol.store(Field.zoned(s, 248, 3, 0, false, false, false), BigDecimal.valueOf(found.creditScore()), false, cs);
            text(251, 8, found.creditScoreReviewDate().digits());
        }
        if (clearNameAndAddress) {
            Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, 80, 160, false), cs);
            Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(s, 20, 60, false), cs);
        }
    }

    void flags(InquiryStatus status) {
        text(259, 1, status.success() ? "Y" : "N");
        text(260, 1, String.valueOf(status.failure().code));
    }

    /** Hands the COMMAREA back to the caller. */
    void toCaller() {
        toCaller.run();
    }

    /** The area as it was, past an exact COMMAREA's length. */
    void close() {
        if (whole != null) {
            DetCics.restoreCommarea(s, whole);
            whole = null;
        }
    }

    private void text(int at, int length, String value) {
        Cobol.move(value, Field.alphanumeric(s, at, length, false), cs);
    }

    private void fromDto(InqcustDfhcommarea d) {
        text(0, 4, orEmpty(d.getInqcustEye()));
        text(4, 6, orEmpty(d.getInqcustScode()));
        zoned(10, 10, d.getInqcustCustno());
        text(20, 60, orEmpty(d.getInqcustName()));
        text(80, 160, orEmpty(d.getInqcustAddr()));
        zoned(240, 2, d.getInqcustDobDd());
        zoned(242, 2, d.getInqcustDobMm());
        zoned(244, 4, d.getInqcustDobYyyy());
        zoned(248, 3, d.getInqcustCreditScore());
        zoned(251, 2, d.getInqcustCsReviewDd());
        zoned(253, 2, d.getInqcustCsReviewMm());
        zoned(255, 4, d.getInqcustCsReviewYyyy());
        text(259, 1, orEmpty(d.getInqcustInqSuccess()));
        text(260, 1, orEmpty(d.getInqcustInqFailCd()));
        DetCics.pointerIn(d.getInqcustPcbPointer(), s, 261, 8);
    }

    private void toDto(InqcustDfhcommarea d) {
        d.setInqcustEye(textAt(0, 4));
        d.setInqcustScode(textAt(4, 6));
        d.setInqcustCustno(numAt(10, 10).longValue());
        d.setInqcustName(textAt(20, 60));
        d.setInqcustAddr(textAt(80, 160));
        d.setInqcustDobDd(numAt(240, 2).intValue());
        d.setInqcustDobMm(numAt(242, 2).intValue());
        d.setInqcustDobYyyy(numAt(244, 4).intValue());
        d.setInqcustCreditScore(numAt(248, 3).intValue());
        d.setInqcustCsReviewDd(numAt(251, 2).intValue());
        d.setInqcustCsReviewMm(numAt(253, 2).intValue());
        d.setInqcustCsReviewYyyy(numAt(255, 4).intValue());
        d.setInqcustInqSuccess(textAt(259, 1));
        d.setInqcustInqFailCd(textAt(260, 1));
        d.setInqcustPcbPointer(DetCics.pointerOut(s, 261, 8));
    }

    private void zoned(int at, int digits, Number value) {
        BigDecimal v = value == null ? BigDecimal.ZERO : new BigDecimal(value.toString());
        Cobol.move(v, Field.zoned(s, at, digits, 0, false, false, false), cs);
    }

    private String textAt(int at, int length) {
        return Cobol.text(Field.alphanumeric(s, at, length, false), cs);
    }

    private BigDecimal numAt(int at, int digits) {
        return Cobol.num(Field.zoned(s, at, digits, 0, false, false, false), cs);
    }

    private static String orEmpty(String v) {
        return v == null ? "" : v;
    }
}
