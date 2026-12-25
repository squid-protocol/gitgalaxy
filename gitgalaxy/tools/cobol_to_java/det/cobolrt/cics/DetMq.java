package __PACKAGE__.cobolrt.cics;

import __PACKAGE__.cics.CicsTask;
import __PACKAGE__.cobolrt.Field;
import __PACKAGE__.cobolrt.mq.QueueManager;
import java.io.IOException;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;

/** #4892: the MQI calls a deterministic port makes (`CALL 'MQGET' USING ...`, every item BY REFERENCE: det/mq.py), each
 *  on the queue manager of the CICS task (cobolrt.mq.QueueManager, the twin of tests/equivalence/mq/ggmq.c). The queue manager is
 *  the task's resource "mq", joined to its unit of work; a task with none refuses the call by name, as the stub does. */
public final class DetMq {
    private DetMq() {
    }

    /** The runner's: the task's queue manager, from the case's mq.cfg, committed and backed out with the task (W5). */
    // [rule RT-MQ-QUEUE-MANAGER]
    public static void attach(CicsTask task, Path cfg) throws IOException {
        LocalDateTime now = task.now();
        String date = String.format("%04d%02d%02d", now.getYear(), now.getMonthValue(), now.getDayOfMonth());
        String time = String.format("%02d%02d%02d%02d", now.getHour(), now.getMinute(), now.getSecond(),
                now.getNano() / 10_000_000);
        QueueManager qm = new QueueManager(cfg, task::resourceEvent, date, time);
        task.withResource("mq", qm, qm::uowEnd);
    }

    /** The runner's: the queues the task leaves (its normal end commits it), or null when the task had no queue manager. */
    public static Map<String, List<String>> end(CicsTask task) {
        Object qm = task.resource("mq");
        return qm == null ? null : ((QueueManager) qm).end();
    }

    private static QueueManager qm(CicsTask task, String call) {
        Object qm = task.resource("mq");
        if (qm == null) {
            throw new UnsupportedOperationException(call + ": a queue manager the case does not state (its \"mq\" "
                    + "section) is not modelled");
        }
        return (QueueManager) qm;
    }

    private static QueueManager.Ref r(Field f) {
        return new QueueManager.Ref(f.storage().bytes, f.offset());
    }

    public static void mqconn(CicsTask task, Field qmgrName, Field hconn, Field cc, Field rc) {
        qm(task, "MQCONN").mqconn(r(qmgrName), r(hconn), r(cc), r(rc));
    }

    public static void mqconnx(CicsTask task, Field qmgrName, Field cno, Field hconn, Field cc, Field rc) {
        qm(task, "MQCONNX").mqconnx(r(qmgrName), r(cno), r(hconn), r(cc), r(rc));
    }

    public static void mqdisc(CicsTask task, Field hconn, Field cc, Field rc) {
        qm(task, "MQDISC").mqdisc(r(hconn), r(cc), r(rc));
    }

    public static void mqopen(CicsTask task, Field hconn, Field od, Field options, Field hobj, Field cc, Field rc) {
        qm(task, "MQOPEN").mqopen(r(hconn), r(od), r(options), r(hobj), r(cc), r(rc));
    }

    public static void mqclose(CicsTask task, Field hconn, Field hobj, Field options, Field cc, Field rc) {
        qm(task, "MQCLOSE").mqclose(r(hconn), r(hobj), r(options), r(cc), r(rc));
    }

    public static void mqget(CicsTask task, Field hconn, Field hobj, Field md, Field gmo, Field buflen, Field buffer,
            Field datalen, Field cc, Field rc) {
        qm(task, "MQGET").mqget(r(hconn), r(hobj), r(md), r(gmo), r(buflen), r(buffer), r(datalen), r(cc), r(rc));
    }

    public static void mqput(CicsTask task, Field hconn, Field hobj, Field md, Field pmo, Field buflen, Field buffer,
            Field cc, Field rc) {
        qm(task, "MQPUT").mqput(r(hconn), r(hobj), r(md), r(pmo), r(buflen), r(buffer), r(cc), r(rc));
    }

    public static void mqput1(CicsTask task, Field hconn, Field od, Field md, Field pmo, Field buflen, Field buffer,
            Field cc, Field rc) {
        qm(task, "MQPUT1").mqput1(r(hconn), r(od), r(md), r(pmo), r(buflen), r(buffer), r(cc), r(rc));
    }

    public static void mqcmit(CicsTask task, Field hconn, Field cc, Field rc) {
        qm(task, "MQCMIT").mqcmit(r(hconn), r(cc), r(rc));
    }

    public static void mqback(CicsTask task, Field hconn, Field cc, Field rc) {
        qm(task, "MQBACK").mqback(r(hconn), r(cc), r(rc));
    }

    public static void mqinq(CicsTask task, Field hconn, Field hobj, Field selCount, Field selectors, Field intCount,
            Field intAttrs, Field charLen, Field charAttrs, Field cc, Field rc) {
        qm(task, "MQINQ").mqinq(r(hconn), r(hobj), r(selCount), r(selectors), r(intCount), r(intAttrs), r(charLen),
                r(charAttrs), r(cc), r(rc));
    }

    public static void mqset(CicsTask task, Field hconn, Field hobj, Field selCount, Field selectors, Field intCount,
            Field intAttrs, Field charLen, Field charAttrs, Field cc, Field rc) {
        qm(task, "MQSET").mqset(r(hconn), r(hobj), r(selCount), r(selectors), r(intCount), r(intAttrs), r(charLen),
                r(charAttrs), r(cc), r(rc));
    }

    public static void mqcb(CicsTask task, Field hconn, Field operation, Field callbackDesc, Field hobj, Field md, Field gmo,
            Field cc, Field rc) {
        qm(task, "MQCB").mqcb(r(hconn), r(operation), r(callbackDesc), r(hobj), r(md), r(gmo), r(cc), r(rc));
    }

    public static void mqctl(CicsTask task, Field hconn, Field operation, Field controlOpts, Field cc, Field rc) {
        qm(task, "MQCTL").mqctl(r(hconn), r(operation), r(controlOpts), r(cc), r(rc));
    }

    public static void mqstat(CicsTask task, Field hconn, Field type, Field sts, Field cc, Field rc) {
        qm(task, "MQSTAT").mqstat(r(hconn), r(type), r(sts), r(cc), r(rc));
    }
}
