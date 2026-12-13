package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.customer.CustomerDetails;
import com.gitgalaxy.modernized.customer.ReturnCode;
import com.gitgalaxy.modernized.customer.UpdateRequest;
import com.gitgalaxy.modernized.dto.contract.Lgucdb01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgucus01Dfhcommarea;
import com.gitgalaxy.modernized.dto.contract.Lgucvs01Dfhcommarea;
import java.math.BigDecimal;
import java.nio.charset.Charset;

/**
 * GenApp's request COMMAREA (copybook LGCMAREA, 32500 bytes) as an update-customer request: the header (request id,
 * return code, customer number) and the customer view of the request-specific part. Bytes at the boundary only.
 */
final class CustomerCommarea implements UpdateRequest {

    static final int LENGTH = 32500;
    /** The customer record the CUSTOMER file keeps: the COMMAREA from the customer number on. */
    static final int FILE_RECORD = 225;
    private static final int NUMBER = 8;

    /** The 32500 bytes as each program's WORKING-STORAGE VALUEs leave them. */
    static byte[] image(Charset cs) {
        return (" ".repeat(6) + "0".repeat(12) + " ".repeat(LENGTH - 18)).getBytes(cs);
    }

    private final CommareaBinding binding;
    private final Charset cs;

    private CustomerCommarea(CommareaBinding binding, Charset cs) {
        this.binding = binding;
        this.cs = cs;
    }

    static <T> CustomerCommarea bind(CicsTask task, Class<T> dto, Charset cs) {
        CommareaBinding.Dto<T> mapping = new CommareaBinding.Dto<>(dto, LENGTH,
                (d, s) -> fromDto(d, s, cs), (d, s) -> save(d, s, cs));
        return new CustomerCommarea(CommareaBinding.bind(task, image(cs), mapping, cs), cs);
    }

    CommareaBinding binding() {
        return binding;
    }

    // ---- the request ------------------------------------------------------------------------------------------

    @Override
    public String requestId() {
        return text(0, 6);
    }

    @Override
    public long customerNumber() {
        return number(NUMBER, 10).longValue();
    }

    @Override
    public CustomerDetails details() {
        return new CustomerDetails(trim(18, 10), trim(28, 20), trim(48, 10), trim(58, 20), trim(78, 4), trim(82, 8),
                trim(93, 20), trim(113, 20), trim(133, 100));
    }

    @Override
    public void setReturnCode(ReturnCode code) {
        Cobol.move(BigDecimal.valueOf(code.code), Field.zoned(binding.s, 6, 2, 0, false, false, false), cs);
    }

    @Override
    public void clearPolicyCount() {
        Cobol.move(BigDecimal.ZERO, Field.zoned(binding.s, 90, 3, 0, false, false, false), cs);
    }

    /** The customer number as the request carries it (the CUSTOMER file's key; the incident's CNUM). */
    byte[] numberBytes() {
        return DetCics.bytes(Field.alphanumeric(binding.s, NUMBER, 10, false));
    }

    /** The record the CUSTOMER file keeps for the customer: 225 bytes from the customer number on. */
    byte[] fileRecord() {
        return DetCics.bytes(Field.alphanumeric(binding.s, NUMBER, 10, false), FILE_RECORD);
    }

    // ---- passing it on (LINK) -----------------------------------------------------------------------------------

    /** The whole COMMAREA, for a LINK: a copy, and its caller's DTO. */
    Storage linkArea() {
        return Cobol.commarea(Field.group(binding.s, 0, LENGTH), LENGTH);
    }

    /** Back from a LINK: what the program LINKed to left in the area. */
    void linkedBack(Storage area) {
        Cobol.commareaBack(area, Field.group(binding.s, 0, LENGTH));
    }

    static Lgucdb01Dfhcommarea toLgucdb01(Storage area, Charset cs) {
        Lgucdb01Dfhcommarea d = new Lgucdb01Dfhcommarea();
        save(d, area, cs);
        return d;
    }

    static Lgucvs01Dfhcommarea toLgucvs01(Storage area, Charset cs) {
        Lgucvs01Dfhcommarea d = new Lgucvs01Dfhcommarea();
        save(d, area, cs);
        return d;
    }

    // ---- the three programs' DTOs (one layout) ---------------------------------------------------------------

    private record Header(String requestId, Integer returnCode, Long customerNumber, String requestSpecific) {
    }

    private static Header header(Object d) {
        if (d instanceof Lgucus01Dfhcommarea x) {
            return new Header(x.getCaRequestId(), x.getCaReturnCode(), x.getCaCustomerNum(), x.getCaRequestSpecific());
        }
        if (d instanceof Lgucdb01Dfhcommarea x) {
            return new Header(x.getCaRequestId(), x.getCaReturnCode(), x.getCaCustomerNum(), x.getCaRequestSpecific());
        }
        Lgucvs01Dfhcommarea x = (Lgucvs01Dfhcommarea) d;
        return new Header(x.getCaRequestId(), x.getCaReturnCode(), x.getCaCustomerNum(), x.getCaRequestSpecific());
    }

    /** A program's DTO into COMMAREA bytes (a LINK answered by DTO alone, too). */
    static void fromDto(Object d, Storage s, Charset cs) {
        if (d == null) {
            return;
        }
        Header h = header(d);
        Cobol.move(h.requestId() == null ? "" : h.requestId(), Field.alphanumeric(s, 0, 6, false), cs);
        Cobol.move(h.returnCode() == null ? BigDecimal.ZERO : BigDecimal.valueOf(h.returnCode()),
                Field.zoned(s, 6, 2, 0, false, false, false), cs);
        Cobol.move(h.customerNumber() == null ? BigDecimal.ZERO : BigDecimal.valueOf(h.customerNumber()),
                Field.zoned(s, 8, 10, 0, false, false, false), cs);
        Cobol.move(h.requestSpecific() == null ? "" : h.requestSpecific(), Field.alphanumeric(s, 18, LENGTH - 18, false), cs);
    }

    private static void save(Object d, Storage s, Charset cs) {
        String id = Cobol.text(Field.alphanumeric(s, 0, 6, false), cs);
        int rc = Cobol.num(Field.zoned(s, 6, 2, 0, false, false, false), cs).intValue();
        long number = Cobol.num(Field.zoned(s, 8, 10, 0, false, false, false), cs).longValue();
        String rest = Cobol.text(Field.alphanumeric(s, 18, LENGTH - 18, false), cs);
        if (d instanceof Lgucus01Dfhcommarea x) {
            x.setCaRequestId(id);
            x.setCaReturnCode(rc);
            x.setCaCustomerNum(number);
            x.setCaRequestSpecific(rest);
        } else if (d instanceof Lgucdb01Dfhcommarea x) {
            x.setCaRequestId(id);
            x.setCaReturnCode(rc);
            x.setCaCustomerNum(number);
            x.setCaRequestSpecific(rest);
        } else if (d instanceof Lgucvs01Dfhcommarea x) {
            x.setCaRequestId(id);
            x.setCaReturnCode(rc);
            x.setCaCustomerNum(number);
            x.setCaRequestSpecific(rest);
        }
    }

    private String text(int at, int length) {
        return Cobol.text(Field.alphanumeric(binding.s, at, length, false), cs);
    }

    private String trim(int at, int length) {
        String t = text(at, length);
        int end = t.length();
        while (end > 0 && t.charAt(end - 1) == ' ') {
            end--;
        }
        return t.substring(0, end);
    }

    private BigDecimal number(int at, int digits) {
        return Cobol.num(Field.zoned(binding.s, at, digits, 0, false, false, false), cs);
    }
}
