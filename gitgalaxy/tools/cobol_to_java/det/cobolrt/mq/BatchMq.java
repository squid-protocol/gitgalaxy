package __PACKAGE__.cobolrt.mq;

import __PACKAGE__.cobolrt.Field;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;

/** #4892 / #5259 (register W11): the MQI calls a deterministic batch port makes (`CALL 'MQCONN' / 'MQOPEN' / ... USING`,
 *  every item BY REFERENCE: det/mq.py), routed to the step's {@link QueueManager} without any CICS dependency. A batch
 *  step with no queue manager attached refuses the call by name, as DetMq and ggmq.c do. */
public final class BatchMq {
    private static final QueueManager.Sink NOOP_SINK = (kind, kv) -> {
    };
    private static QueueManager active;

    private BatchMq() {
    }

    /** Attach the batch step's queue manager from `cfg` (mq.cfg, typically with `MODE BATCH`), using `sink` for events. */
    // [rule RT-MQ-QUEUE-MANAGER]
    public static void attach(Path cfg, QueueManager.Sink sink, String putDate, String putTime) throws IOException {
        active = new QueueManager(cfg, sink == null ? NOOP_SINK : sink, putDate, putTime);
    }

    /** Attach the batch step's queue manager from `cfg` with a no-op event sink. */
    public static void attach(Path cfg, String putDate, String putTime) throws IOException {
        attach(cfg, NOOP_SINK, putDate, putTime);
    }

    /** End the batch unit of work explicitly (rollback = true for abnormal step end, W11). */
    public static void uowEnd(boolean rollback) {
        if (active != null) {
            active.uowEnd(rollback);
        }
    }

    /** Normal step end: commits any open local unit of work, returns the queues left, and detaches the queue manager. */
    public static Map<String, List<String>> end() {
        QueueManager qm = active;
        active = null;
        return qm == null ? null : qm.end();
    }

    /** Detach without committing (for test cleanup). */
    public static void clear() {
        active = null;
    }

    /** The equivalence harness's queue dump (register W11): at the JVM's end, the step's unit of work is committed and the
     *  queues it leaves are written to `out` as the oracle's ggmq.c writes mq.out ("Q name", then "M md-hex data-hex"). */
    private static void dumpAtExit(String out) {
        if (out.isEmpty()) {
            return;
        }
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            Map<String, List<String>> left = end();
            if (left == null) {
                return;
            }
            StringBuilder text = new StringBuilder();
            left.forEach((queue, messages) -> {
                text.append("Q ").append(queue).append('\n');
                messages.forEach(m -> text.append("M ").append(m.toUpperCase()).append('\n'));
            });
            try {
                java.nio.file.Files.writeString(Path.of(out), text.toString());
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }));
    }

    private static QueueManager qm(String call) {
        if (active == null) {
            String cfg = System.getProperty("gitgalaxy.mq.cfg", "");
            if (!cfg.isEmpty()) {
                String date = System.getProperty("gitgalaxy.mq.date", "19700101");
                String time = System.getProperty("gitgalaxy.mq.time", "00000000");
                try {
                    attach(Path.of(cfg), NOOP_SINK, date, time);
                    dumpAtExit(System.getProperty("gitgalaxy.mq.out", ""));
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
            }
        }
        if (active == null) {
            throw new UnsupportedOperationException(call + ": a queue manager the case does not state (its \"mq\" "
                    + "section) is not modelled");
        }
        return active;
    }

    private static QueueManager.Ref r(Field f) {
        return new QueueManager.Ref(f.storage().bytes, f.offset());
    }

    public static void mqconn(Field qmgrName, Field hconn, Field cc, Field rc) {
        qm("MQCONN").mqconn(r(qmgrName), r(hconn), r(cc), r(rc));
    }

    public static void mqconnx(Field qmgrName, Field cno, Field hconn, Field cc, Field rc) {
        qm("MQCONNX").mqconnx(r(qmgrName), r(cno), r(hconn), r(cc), r(rc));
    }

    public static void mqdisc(Field hconn, Field cc, Field rc) {
        qm("MQDISC").mqdisc(r(hconn), r(cc), r(rc));
    }

    public static void mqopen(Field hconn, Field od, Field options, Field hobj, Field cc, Field rc) {
        qm("MQOPEN").mqopen(r(hconn), r(od), r(options), r(hobj), r(cc), r(rc));
    }

    public static void mqclose(Field hconn, Field hobj, Field options, Field cc, Field rc) {
        qm("MQCLOSE").mqclose(r(hconn), r(hobj), r(options), r(cc), r(rc));
    }

    public static void mqget(Field hconn, Field hobj, Field md, Field gmo, Field buflen, Field buffer, Field datalen,
            Field cc, Field rc) {
        qm("MQGET").mqget(r(hconn), r(hobj), r(md), r(gmo), r(buflen), r(buffer), r(datalen), r(cc), r(rc));
    }

    public static void mqput(Field hconn, Field hobj, Field md, Field pmo, Field buflen, Field buffer, Field cc,
            Field rc) {
        qm("MQPUT").mqput(r(hconn), r(hobj), r(md), r(pmo), r(buflen), r(buffer), r(cc), r(rc));
    }

    public static void mqput1(Field hconn, Field od, Field md, Field pmo, Field buflen, Field buffer, Field cc,
            Field rc) {
        qm("MQPUT1").mqput1(r(hconn), r(od), r(md), r(pmo), r(buflen), r(buffer), r(cc), r(rc));
    }

    public static void mqcmit(Field hconn, Field cc, Field rc) {
        qm("MQCMIT").mqcmit(r(hconn), r(cc), r(rc));
    }

    public static void mqback(Field hconn, Field cc, Field rc) {
        qm("MQBACK").mqback(r(hconn), r(cc), r(rc));
    }

    public static void srrcmit(Field returnCode) {
        qm("SRRCMIT").srrcmit(r(returnCode));
    }

    public static void srrback(Field returnCode) {
        qm("SRRBACK").srrback(r(returnCode));
    }

    public static void mqinq(Field hconn, Field hobj, Field selCount, Field selectors, Field intCount, Field intAttrs,
            Field charLen, Field charAttrs, Field cc, Field rc) {
        qm("MQINQ").mqinq(r(hconn), r(hobj), r(selCount), r(selectors), r(intCount), r(intAttrs), r(charLen),
                r(charAttrs), r(cc), r(rc));
    }

    public static void mqset(Field hconn, Field hobj, Field selCount, Field selectors, Field intCount, Field intAttrs,
            Field charLen, Field charAttrs, Field cc, Field rc) {
        qm("MQSET").mqset(r(hconn), r(hobj), r(selCount), r(selectors), r(intCount), r(intAttrs), r(charLen),
                r(charAttrs), r(cc), r(rc));
    }

    public static void mqcb(Field hconn, Field operation, Field callbackDesc, Field hobj, Field md, Field gmo,
            Field cc, Field rc) {
        qm("MQCB").mqcb(r(hconn), r(operation), r(callbackDesc), r(hobj), r(md), r(gmo), r(cc), r(rc));
    }

    public static void mqctl(Field hconn, Field operation, Field controlOpts, Field cc, Field rc) {
        qm("MQCTL").mqctl(r(hconn), r(operation), r(controlOpts), r(cc), r(rc));
    }

    public static void mqsub(Field hconn, Field subDesc, Field hobj, Field hsub, Field cc, Field rc) {
        qm("MQSUB").mqsub(r(hconn), r(subDesc), r(hobj), r(hsub), r(cc), r(rc));
    }

    public static void mqsubrq(Field hconn, Field hsub, Field action, Field subRqOpts, Field cc, Field rc) {
        qm("MQSUBRQ").mqsubrq(r(hconn), r(hsub), r(action), r(subRqOpts), r(cc), r(rc));
    }

    public static void mqstat(Field hconn, Field type, Field sts, Field cc, Field rc) {
        qm("MQSTAT").mqstat(r(hconn), r(type), r(sts), r(cc), r(rc));
    }

    public static void mqcrtmh(Field hconn, Field createOpts, Field hmsg, Field cc, Field rc) {
        qm("MQCRTMH").mqcrtmh(r(hconn), r(createOpts), r(hmsg), r(cc), r(rc));
    }

    public static void mqdltmh(Field... args) {
        qm("MQDLTMH").messageHandle("MQDLTMH");
    }

    public static void mqsetmp(Field... args) {
        qm("MQSETMP").messageHandle("MQSETMP");
    }

    public static void mqinqmp(Field... args) {
        qm("MQINQMP").messageHandle("MQINQMP");
    }

    public static void mqdltmp(Field... args) {
        qm("MQDLTMP").messageHandle("MQDLTMP");
    }

    public static void mqmhbuf(Field... args) {
        qm("MQMHBUF").messageHandle("MQMHBUF");
    }

    public static void mqbufmh(Field... args) {
        qm("MQBUFMH").messageHandle("MQBUFMH");
    }
}
