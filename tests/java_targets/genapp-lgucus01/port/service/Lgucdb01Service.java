package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.cobolrt.sql.DetSql;
import com.gitgalaxy.modernized.customer.CustomerDetails;
import com.gitgalaxy.modernized.customer.CustomerUpdate;
import com.gitgalaxy.modernized.dto.contract.Lgucdb01Dfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.repository.db2.CustomerRepository;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.HashMap;
import java.util.Map;
import org.springframework.stereotype.Service;

/**
 * GenApp's update-customer service (CICS program LGUCDB01), LINKed with the LGCMAREA COMMAREA. The rules are
 * customer.CustomerUpdate's; this class is its CICS entry and its adapters: the Db2 CUSTOMER table, the LINK to the
 * file copy (LGUCVS01), and the incident report.
 */
@Service
public class Lgucdb01Service {

    static final String PROGRAM = "LGUCDB01";
    static final String FILE_COPY = "LGUCVS01";
    /** The UPDATE's place in the program (a planned SQL fault is planned there). */
    static final String UPDATE_STATEMENT = "LGUCDB01:155";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());

    private final CustomerRepository customers;
    private byte[] lastLinkBytes;

    public Lgucdb01Service(CustomerRepository customers) {
        this.customers = customers;
    }

    /** One task of the program: the update its COMMAREA asks for, answered in the COMMAREA. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            CustomerCommarea request = CustomerCommarea.bind(task, Lgucdb01Dfhcommarea.class, CS);
            GenappTask cics = new GenappTask(task, CS, PROGRAM, request.binding());
            try {
                request.binding().run(() -> {
                    if (request.binding().calen() == 0) {
                        // the message's SQLCODE= part is overwritten by the (still zero) SQLCODE
                        cics.reportIncident(GenappTask.fit(" NO COMMAREA RECEIVED", 41) + GenappTask.signed5(0));
                        throw cics.abend("LGCA");
                    }
                    String cnum = new String(request.numberBytes(), CS);
                    new CustomerUpdate(
                            this::updateRow,
                            r -> updateFileCopy(cics, request),
                            sqlcode -> cics.reportIncident(" CNUM=" + cnum + GenappTask.fit(" UPDATE CUST  ", 16)
                                    + " SQLCODE=" + GenappTask.signed5(sqlcode)))
                            .update(request);
                });
                cics.returnToCaller();
            } catch (TaskEnded e) {
                // the task ended
            }
        } finally {
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    /** UPDATE CUSTOMER SET ... WHERE CUSTOMERNUMBER = the number: its SQLCODE. */
    private int updateRow(long customerNumber, CustomerDetails d) {
        Storage sqlca = sqlca();
        Field key = Field.binary(new Storage(4), 0, 9, 0, true, false);  // S9(9) COMP: the number's last nine digits
        Cobol.move(BigDecimal.valueOf(customerNumber), key, CS);
        Map<String, Object> p = new HashMap<>();
        p.put("caFirstName", GenappTask.fit(d.firstName(), 10));
        p.put("caLastName", GenappTask.fit(d.lastName(), 20));
        p.put("caDob", GenappTask.fit(d.dateOfBirth(), 10));
        p.put("caHouseName", GenappTask.fit(d.houseName(), 20));
        p.put("caHouseNum", GenappTask.fit(d.houseNumber(), 4));
        p.put("caPostcode", GenappTask.fit(d.postcode(), 8));
        p.put("caPhoneMobile", GenappTask.fit(d.mobilePhone(), 20));
        p.put("caPhoneHome", GenappTask.fit(d.homePhone(), 20));
        p.put("caEmailAddress", GenappTask.fit(d.emailAddress(), 100));
        p.put("db2CustomernumInt", DetSql.numIn(key, CS));
        DetSql.update(Field.group(sqlca, 0, 136), UPDATE_STATEMENT, () -> customers.updateL155Lgucdb01(p), true, CS);
        return Cobol.num(Field.binary(sqlca, 12, 9, 0, true, true), CS).intValue();
    }

    /** A fresh SQLCA (as its INCLUDE leaves it). */
    private static Storage sqlca() {
        Storage s = new Storage(136);
        byte[] blank = " ".getBytes(CS);
        for (int[] run : new int[][] {{0, 8}, {18, 96}, {120, 136}}) {
            for (int i = run[0]; i < run[1]; i++) {
                s.bytes[i] = blank[0];
            }
        }
        return s;
    }

    /** LINK LGUCVS01 with the COMMAREA's first 225 bytes: it rewrites the CUSTOMER file's record. */
    private static void updateFileCopy(GenappTask cics, CustomerCommarea request) {
        Storage area = request.linkArea();
        Object dto = CustomerCommarea.toLgucvs01(area, CS);
        if (cics.link(FILE_COPY, dto, CustomerCommarea.FILE_RECORD, area, a -> CustomerCommarea.fromDto(dto, a, CS))) {
            request.linkedBack(area);
        }
    }

    public Lgucdb01Dfhcommarea handleLink(Lgucdb01Dfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public Lgucdb01Dfhcommarea handleLink(Lgucdb01Dfhcommarea request, byte[] area) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request, area);
        region.run(task, PROGRAM, this::runTask);
        byte[] left = task.linkAreaView();
        lastLinkBytes = task.linkAreaTaken() && left != null ? java.util.Arrays.copyOf(left, left.length) : null;
        return request;
    }

    /** The bytes the last byte-carrying handleLink left in the COMMAREA (null: it took none). */
    public byte[] lastLinkBytes() {
        return DetCics.copyBytes(lastLinkBytes);
    }
}
