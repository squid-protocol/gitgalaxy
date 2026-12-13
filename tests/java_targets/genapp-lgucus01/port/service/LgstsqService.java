package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import com.gitgalaxy.modernized.dto.contract.LgstsqDfhcommarea;
import com.gitgalaxy.modernized.entity.vsam.CobolRecords;
import com.gitgalaxy.modernized.errorlog.ErrorQueueEntry;
import java.nio.charset.Charset;
import org.springframework.stereotype.Service;

/**
 * GenApp's error log (CICS program LGSTSQ): a message LINKed to it (or typed at a terminal) is written, behind the
 * region's SYSID, to the CSMT log and to a TS queue -- the entry's rules are errorlog.ErrorQueueEntry's.
 */
@Service
public class LgstsqService {

    static final String PROGRAM = "LGSTSQ";
    static final Charset CS = Cobol.recordCharset(CobolRecords.charset());
    private static final Charset REGION = DetCics.region("IBM037");
    private static final int AREA = 32500;
    private static final int MESSAGE = 90;
    /** RECEIVE INTO a 79-byte area: five of transaction id and blank, 74 of message. */
    private static final int RECEIVED = 79;
    private static final int RECEIVE_LENGTH = 80;

    private byte[] lastLinkBytes;

    /** One task of the program: one message logged. */
    public void runTask(CicsTask task) {
        boolean truncBinary = Cobol.swapTruncBinary(true);  // TRUNC(STD), NUMPROC(NOPFD)
        boolean numprocPfd = Cobol.swapNumprocPfd(false);
        try {
            CommareaBinding commarea = CommareaBinding.bind(task, image(), new CommareaBinding.Dto<>(
                    LgstsqDfhcommarea.class, MESSAGE,
                    (d, s) -> Cobol.move(d.getCommaData() == null ? "" : d.getCommaData(), Field.alphanumeric(s, 0, MESSAGE, false), CS),
                    (d, s) -> d.setCommaData(Cobol.text(Field.alphanumeric(s, 0, MESSAGE, false), CS))), CS);
            GenappTask cics = new GenappTask(task, CS, PROGRAM, commarea);
            try {
                commarea.run(() -> log(task, cics, commarea));
                cics.returnToCaller();
            } catch (TaskEnded e) {
                // the task ended
            }
        } finally {
            Cobol.swapTruncBinary(truncBinary);
            Cobol.swapNumprocPfd(numprocPfd);
        }
    }

    private static void log(CicsTask task, GenappTask cics, CommareaBinding commarea) {
        String sysid = orBlank(task.assignSysid());
        boolean linked = !GenappTask.fit(orBlank(task.invokingProgram()), 8).isBlank();
        String message;
        int length;
        if (linked) {
            message = Cobol.text(Field.alphanumeric(commarea.s, 0, MESSAGE, false), CS);
            length = commarea.calen();
        } else {
            CicsTask.Received in = task.receive(RECEIVE_LENGTH, false);
            Storage received = Storage.of(" ".repeat(RECEIVED).getBytes(CS));
            DetCics.received(Field.alphanumeric(received, 0, RECEIVED, false), in.data(), CS);
            message = Cobol.text(Field.alphanumeric(received, 5, RECEIVED - 5, false), CS);
            length = in.length() - 5;
        }
        ErrorQueueEntry entry = ErrorQueueEntry.of(sysid, message, length);
        byte[] record = entry.text().getBytes(CS);
        task.writeqTd(ErrorQueueEntry.LOG_QUEUE, entry.text());
        task.writeqTs(entry.queue(), DetCics.toRegion(record, CS, REGION));
        if (!linked) {  // a terminal user is answered with a cleared screen
            int[] planned = task.planned("SEND-TEXT", "-");
            if (planned[0] == 0) {
                task.sendText(" ", 1, "ERASE", "FREEKB", "WAIT");
            }
            cics.condition(planned[0]);
        }
    }

    /** The COMMAREA as LGSTSQ addresses it: its 90 bytes blank, then the caller's longer area. */
    private static byte[] image() {
        byte[] b = new byte[AREA];
        System.arraycopy(" ".repeat(MESSAGE).getBytes(CS), 0, b, 0, MESSAGE);
        return b;
    }

    private static String orBlank(String s) {
        return s == null ? "" : s;
    }

    public LgstsqDfhcommarea handleLink(LgstsqDfhcommarea request) {
        CicsTask.Region region = CicsTask.region();
        CicsTask task = region.linked(PROGRAM, request);
        region.run(task, PROGRAM, this::runTask);
        return request;
    }

    public LgstsqDfhcommarea handleLink(LgstsqDfhcommarea request, byte[] area) {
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
