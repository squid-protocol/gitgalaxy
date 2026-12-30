package __PACKAGE__.cobolrt.mq;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** #4892 (register W1-W8): the queue manager a CICS task's MQI calls reach -- MQOPEN, MQGET, MQPUT, MQPUT1, MQCLOSE --
 *  over the queues the case states (mq.cfg, tests/tools/equivalence_mq.py). The twin of tests/equivalence/mq/ggmq.c:
 *  the same rules, IBM's reason codes, and the same refusals (an UnsupportedOperationException "... is not modelled"
 *  where the stub exits 98). Every structure is read and written in the caller's bytes (an MQLONG big-endian, as z/OS
 *  and GnuCOBOL's BINARY hold it), so a port and the COBOL run see the same MQMD. */
public final class QueueManager {
    /** An argument: the caller's bytes from `at`. */
    public record Ref(byte[] b, int at) {
    }

    /** Where the calls are recorded: the task's event stream (CicsTask.resourceEvent). */
    public interface Sink {
        void event(String kind, Object... kv);
    }

    static final int MDLEN = 324;  // MQMD_LENGTH_1
    private static final int MQMF_SEGMENTATION_ALLOWED = 1;
    private static final int MQMF_SEGMENT = 2;
    private static final int MQMF_LAST_SEGMENT = 4;
    private static final int MQMF_MSG_IN_GROUP = 8;
    private static final int MQMF_LAST_MSG_IN_GROUP = 16;
    private static final int MQMF_GROUP_BITS = MQMF_MSG_IN_GROUP | MQMF_LAST_MSG_IN_GROUP;
    private static final int MQMF_SEGMENT_BITS = MQMF_SEGMENT | MQMF_LAST_SEGMENT;
    private static final int AVAIL = 0;
    private static final int PUT_PENDING = 1;
    private static final int GET_PENDING = 2;
    private static final int GONE = 3;
    private static final int OO_INPUT = 1 | 2 | 4;
    private static final int OO_BROWSE = 8;
    private static final int OO_OUTPUT = 16;
    private static final int OO_INQUIRE = 32;
    private static final int OO_SET = 64;
    private static final int OO_SAVE_ALL = 128;
    private static final int OO_PASS = 256 | 512;
    private static final int OO_CO_OP = 131072;
    private static final int OO_MODELLED = OO_INPUT | OO_BROWSE | OO_OUTPUT | OO_INQUIRE | OO_SET | OO_SAVE_ALL | OO_PASS
            | OO_CO_OP | 8192;
    private static final int GMO_WAIT = 1;
    private static final int GMO_SYNC = 2;
    private static final int GMO_NOSYNC = 4;
    private static final int GMO_BROWSE_FIRST = 16;
    private static final int GMO_BROWSE_NEXT = 32;
    private static final int GMO_TRUNC = 64;
    private static final int GMO_UNDER_CURSOR = 256;
    private static final int GMO_LOCK = 512;
    private static final int GMO_UNLOCK = 1024;
    private static final int GMO_BROWSE_CURSOR = 2048;
    private static final int GMO_CONVERT = 16384;
    private static final int GMO_LOGICAL_ORDER = 32768;
    private static final int GMO_COMPLETE_MSG = 65536;
    private static final int GMO_ALL_MSGS = 131072;
    private static final int GMO_ALL_SEGMENTS = 262144;
    private static final int GMO_MARK_HANDLE = 1048576;
    private static final int GMO_MARK_CO_OP = 2097152;
    private static final int GMO_UNMARK_CO_OP = 4194304;
    private static final int GMO_UNMARK_HANDLE = 8388608;
    private static final int GMO_UNMARKED = 16777216;
    private static final int GMO_MARKS = GMO_MARK_HANDLE | GMO_MARK_CO_OP | GMO_UNMARK_CO_OP | GMO_UNMARK_HANDLE
            | GMO_UNMARKED;
    private static final int GMO_MODELLED = GMO_MARKS | GMO_WAIT | GMO_SYNC | GMO_NOSYNC | GMO_BROWSE_FIRST | GMO_BROWSE_NEXT
            | GMO_TRUNC | GMO_UNDER_CURSOR | 8192 | GMO_CONVERT
            | GMO_LOCK | GMO_UNLOCK | GMO_BROWSE_CURSOR | GMO_LOGICAL_ORDER | GMO_COMPLETE_MSG
            | GMO_ALL_MSGS | GMO_ALL_SEGMENTS;
    private static final int PMO_SYNC = 2;
    private static final int PMO_NOSYNC = 4;
    private static final int PMO_DEFAULT = 32;
    private static final int PMO_NEW_MSG_ID = 64;
    private static final int PMO_NEW_CORREL_ID = 128;
    private static final int PMO_NOCONTEXT = 16384;
    private static final int PMO_LOGICAL_ORDER = 32768;
    private static final int MQRO_PASS_IDS = 128 | 64; // MQRO_PASS_MSG_ID | MQRO_PASS_CORREL_ID (W20)
    private static final int PMO_MODELLED = PMO_SYNC | PMO_NOSYNC | PMO_DEFAULT | PMO_NEW_MSG_ID | PMO_NEW_CORREL_ID
            | 8192 | PMO_NOCONTEXT | PMO_LOGICAL_ORDER;
    private static final HexFormat HEX = HexFormat.of().withUpperCase();

    private static final class Msg {
        int q;
        int state;
        long seq;
        byte[] md;
        byte[] data;
        byte[] ext;    // GroupId, MsgSeqNumber, Offset, MsgFlags, OriginalLength (W16)
        long marks;    // bit h: browse-marked for handle h (W15)
        boolean coop;  // browse-marked for the cooperating set (W15)
    }

    private static final byte[] NO_EXT = new byte[40];  // not grouped, not segmented

    static {
        NO_EXT[27] = 1;
        Arrays.fill(NO_EXT, 36, 40, (byte) 0xFF);
    }

    /** MQPMO_LOGICAL_ORDER (W16): what a handle's puts have left unterminated (open: 0 none, 1 a group, 2 a segmented
     *  logical message), and what the next member or segment continues from; `plain`: it put flags without the option. */
    private static final class Order {
        boolean used;
        boolean plain;
        boolean sync;
        int open;
        int seq;
        int off;
        int per;
        final byte[] gid = new byte[24];
    }

    /** MQGMO_LOGICAL_ORDER (W16): the group (open 1) or segmented message (open 2) a handle's gets are inside, the member
     *  or segment got last; `back`: the position before this unit of work moved it, `lost`: a backout restored it. */
    private static final class Position {
        int open;
        int seq;
        int off;
        boolean sync;
        boolean lo;  // the get that saved it asked for logical order
        byte[] gid = new byte[24];
        Position back;
        boolean lost;

        Position copy() {
            Position p = new Position();
            p.open = open;
            p.seq = seq;
            p.off = off;
            p.sync = sync;
            p.lo = lo;
            p.gid = gid.clone();
            return p;
        }
    }

    private record Handle(int q, int opts, boolean[] open, int[] browse, int[] lock, Order order, Position[] at) {
    }

    private final List<String> qnames = new ArrayList<>();
    private final List<int[]> qdefaults = new ArrayList<>();  // {priority, persistence, stated MAXDEPTH or -1}
    // a queue's kind: predefined (0), a model (MODEL mq.cfg line), a temporary dynamic queue MQOPEN made from one,
    // or that queue once deleted; qowner is the handle that made it
    private static final int Q_MODEL = 1;
    private static final int Q_TEMP = 2;
    private static final int Q_DELETED = 3;
    private static final int Q_MANAGED = 4;  // a subscription's managed queue (W18)
    private final Map<Integer, Integer> qkind = new HashMap<>();
    private final Map<Integer, Integer> qowner = new HashMap<>();
    private int dynamicQueues;
    private String qmgr = "";
    private int qmgrCcsid = 37;
    private final List<Msg> msgs = new ArrayList<>();
    private final List<Handle> handles = new ArrayList<>();
    private final java.util.TreeMap<Integer, Callback> callbacks = new java.util.TreeMap<>();  // MQCB (W17), by handle
    private final Map<String, MessageConsumer> routines = new HashMap<>();  // the host's consumer routines, by name
    private int started;           // MQCTL (W17): 0 stopped, 1 MQOP_START, 2 MQOP_START_WAIT
    private boolean held;          // the started connection is suspended
    private boolean inConsumer;    // a consumer routine is running
    private int ask;               // MQCTL from a consumer, taken on return: 0 none, 1 stop, 2 suspend
    private int lastServed = -1;   // the handle served last: consumers take turns (assumed)

    /** IBM's MQCB_FUNCTION: a message consumer. `buffer` is empty when no message is delivered. */
    public interface MessageConsumer {
        void deliver(Ref hconn, Ref md, Ref gmo, Ref buffer, Ref context);
    }

    /** One MQCB registration: the CallbackName, the MsgDesc and GetMsgOpts as given (null when neither an MQMD nor an
     *  MQGMO was given), MaxMsgLength and the CallbackArea. */
    private static final class Callback {
        private boolean suspended;
        private boolean told;  // a WaitInterval of 0 has reported this run of empty reads
        private String name = "";
        private byte[] md;
        private byte[] gmo;
        private int max = -1;
        private final byte[] area = new byte[4];
    }

    /** Make `fn` the consumer routine an MQCBD names with CallbackName `name`. */
    public void consumer(String name, MessageConsumer fn) {
        routines.put(name, fn);
    }
    private final List<String[]> faults = new ArrayList<>();  // {verb, nth, reason}: the calls the case plans to fail
    private final Map<String, Integer> calls = new HashMap<>();
    // publish/subscribe (W18): the case's retained publications, {MQMD, data} by topic string, and the subscriptions by
    // their Hsub's place in `handles` (that place stays closed, so every other call answers 2019 for it)
    private final Map<String, byte[][]> topics = new HashMap<>();
    private final Map<Integer, Subscription> subs = new HashMap<>();
    private int managedQueues;
    private long seqc;
    private long msgidc;
    private final Sink sink;
    private final String putDate;
    private final String putTime;

    /** The queue manager mq.cfg states; `putDate` / `putTime` the run's pinned clock (YYYYMMDD, HHMMSSTH, as GMT: W8). */
    public QueueManager(Path cfg, Sink sink, String putDate, String putTime) throws IOException {
        this.sink = sink;
        this.putDate = putDate;
        this.putTime = putTime;
        for (String line : Files.readAllLines(cfg, StandardCharsets.US_ASCII)) {
            String[] w = line.trim().split(" +");
            if (w[0].equals("QMGR") && w.length == 3) {
                qmgr = w[1];
                qmgrCcsid = Integer.parseInt(w[2]);
            } else if (w[0].equals("MODEL") && w.length == 2) {
                if (findQ(w[1]) < 0) {
                    throw refused("MQ", "a malformed mq.cfg MODEL line");
                }
                qkind.put(findQ(w[1]), Q_MODEL);
            } else if (w[0].equals("MODE") && w.length == 2) {
                if (w[1].equals("BATCH")) {
                    batchMode = true;
                    activeHconn = -1;
                } else if (w[1].equals("CICS")) {
                    batchMode = false;
                    activeHconn = 0;
                } else {
                    throw refused("MQ", "a malformed mq.cfg MODE line");
                }
            } else if (w[0].equals("CONNECTED") && w.length == 1) {
                if (!batchMode) {
                    throw refused("MQ", "a CONNECTED mq.cfg line outside MODE BATCH");
                }
                connected = true;
                activeHconn = 1;
                hconnSeq = 1;
            } else if (w[0].equals("Q") && (w.length == 4 || w.length == 5)) {
                qnames.add(w[1]);
                // [priority, persistence, stated MAXDEPTH or -1 when the case states none] (W13)
                qdefaults.add(new int[] {Integer.parseInt(w[2]), Integer.parseInt(w[3]),
                    w.length == 5 ? Integer.parseInt(w[4]) : -1});
            } else if (w[0].equals("FAULT") && w.length == 4) {
                faults.add(new String[] {w[1], w[2], w[3]});
            } else if (w[0].equals("T") && w.length == 4) {
                byte[] md = HEX.parseHex(w[2]);
                if (md.length != MDLEN) {
                    throw refused("MQ", "a malformed mq.cfg topic line");
                }
                String topic = new String(HEX.parseHex(w[1]), java.nio.charset.StandardCharsets.US_ASCII);
                topics.put(topic, new byte[][] {md, w[3].equals("-") ? new byte[0] : HEX.parseHex(w[3])});
            } else if (w[0].equals("M") && (w.length == 4 || w.length == 5)) {
                int q = qnames.indexOf(w[1]);
                byte[] md = HEX.parseHex(w[2]);
                if (q < 0 || md.length != MDLEN) {
                    throw refused("MQ", "a malformed mq.cfg message line");
                }
                Msg m = add(q, md, w[3].equals("-") ? new byte[0] : HEX.parseHex(w[3]), AVAIL);
                if (w.length == 5) {  // a grouped or segmented message's version-2 fields (W16)
                    m.ext = HEX.parseHex(w[4]);
                    if (m.ext.length != NO_EXT.length) {
                        throw refused("MQ", "a malformed mq.cfg message line");
                    }
                }
            }
        }
    }

    /** The reason code the case plans for this call of `verb` (the nth, counting every call of that verb), or 0. The
     *  planned call is not performed: the caller answers the reason. The twin of ggmq.c's planned(). */
    private int planned(String verb) {
        int n = calls.merge(verb, 1, Integer::sum);
        if (started != 0 && !held && !inConsumer && !verb.equals("MQCTL")) {
            throw refused(verb, "a call from outside a consumer on a started connection (MQRC_HCONN_ASYNC_ACTIVE)");
        }
        for (String[] f : faults) {
            if (f[0].equals(verb) && Integer.parseInt(f[1]) == n) {
                return Integer.parseInt(f[2]);
            }
        }
        return 0;
    }

    private static UnsupportedOperationException refused(String call, String what) {
        return new UnsupportedOperationException(call + ": " + what + " is not modelled");
    }

    static int be32(Ref r, int off) {
        byte[] b = r.b();
        int p = r.at() + off;
        return (b[p] & 0xFF) << 24 | (b[p + 1] & 0xFF) << 16 | (b[p + 2] & 0xFF) << 8 | (b[p + 3] & 0xFF);
    }

    static void put32(Ref r, int off, int v) {
        byte[] b = r.b();
        int p = r.at() + off;
        b[p] = (byte) (v >>> 24);
        b[p + 1] = (byte) (v >>> 16);
        b[p + 2] = (byte) (v >>> 8);
        b[p + 3] = (byte) v;
    }

    private static boolean bytesAre(Ref r, int off, String ascii) {
        byte[] want = ascii.getBytes(StandardCharsets.US_ASCII);
        return Arrays.equals(r.b(), r.at() + off, r.at() + off + want.length, want, 0, want.length);
    }

    /** `len` bytes from the caller's bytes; a BufferLength past the end of the field reads zeros there (the Java
     *  runtime cannot see the storage that follows the field), the same bytes in the stored message and the event. */
    private static byte[] bytesAt(Ref r, int len) {
        byte[] out = new byte[len];
        System.arraycopy(r.b(), r.at(), out, 0, Math.max(0, Math.min(len, r.b().length - r.at())));
        return out;
    }

    private static boolean zero(Ref r, int off, int n) {
        for (int i = 0; i < n; i++) {
            if (r.b()[r.at() + off + i] != 0) {
                return false;
            }
        }
        return true;
    }

    private static void fill(Ref r, int off, int n, int v) {
        Arrays.fill(r.b(), r.at() + off, r.at() + off + n, (byte) v);
    }

    private static void pad(Ref r, int off, String s, int n) {
        fill(r, off, n, ' ');
        byte[] v = s.getBytes(StandardCharsets.ISO_8859_1);
        System.arraycopy(v, 0, r.b(), r.at() + off, Math.min(v.length, n));
    }

    /** an MQCHAR48 name: trailing blanks and nulls dropped */
    private static String name48(Ref r, int off) {
        int n = 48;
        while (n > 0 && (r.b()[r.at() + off + n - 1] == ' ' || r.b()[r.at() + off + n - 1] == 0)) {
            n--;
        }
        return new String(r.b(), r.at() + off, n, StandardCharsets.ISO_8859_1);
    }

    private Msg add(int q, byte[] md, byte[] data, int state) {
        Msg m = new Msg();
        m.q = q;
        m.state = state;
        m.seq = ++seqc;
        m.md = md;
        m.data = data;
        m.ext = NO_EXT.clone();
        msgs.add(m);
        return m;
    }

    private static int mdInt(byte[] md, int off) {
        return be32(new Ref(md, 0), off);
    }

    /** The unit of work ends (W5): SYNCPOINT (false); SYNCPOINT ROLLBACK, or the backout of an abend (true). */
    // [rule RT-MQ-UNIT-OF-WORK]
    public void uowEnd(boolean rollback) {
        for (Msg m : msgs) {
            if (m.state == PUT_PENDING) {
                m.state = rollback ? GONE : AVAIL;
            } else if (m.state == GET_PENDING) {
                if (rollback) {
                    m.state = AVAIL;  // IBM MQMD BackoutCount: returned under a unit of work, and backed out
                    put32(new Ref(m.md, 0), 96, mdInt(m.md, 96) + 1);
                } else {
                    m.state = GONE;
                }
            }
        }
        for (Handle x : handles) {
            Position p = x.at()[0];
            if (p.back != null) {
                if (rollback) {
                    x.at()[0] = p.back;
                    p.back.lost = true;
                }
                p.back = null;
            }
        }
    }

    /** delivery order: priority, then first in first out (MSGDLVSQ(PRIORITY), W3) */
    private static boolean before(Msg a, Msg b) {
        int pa = mdInt(a.md, 40);
        int pb = mdInt(b.md, 40);
        return pa != pb ? pa > pb : a.seq < b.seq;
    }

    /** The task ends normally: its unit of work is committed, and the queues it leaves -- each queue's messages in
     *  delivery order, "MQMD-hex data-hex" (data "-" when empty) -- as the stub's mq.out. */
    public Map<String, List<String>> end() {
        uowEnd(false);
        Map<String, List<String>> out = new LinkedHashMap<>();
        for (int q = 0; q < qnames.size(); q++) {
            if (kind(q) != 0) {
                continue;  // a model holds nothing; a temporary dynamic queue ends with the task
            }
            List<Msg> on = new ArrayList<>();
            for (Msg m : msgs) {
                if (m.q == q && m.state == AVAIL) {
                    on.add(m);
                }
            }
            on.sort((a, b) -> before(a, b) ? -1 : before(b, a) ? 1 : 0);
            List<String> lines = new ArrayList<>();
            for (Msg m : on) {
                String ext = Arrays.equals(m.ext, NO_EXT) ? "" : HEX.formatHex(m.ext);  // W16
                lines.add(HEX.formatHex(m.md) + ext + " " + (m.data.length == 0 ? "-" : HEX.formatHex(m.data)));
            }
            out.put(qnames.get(q), lines);
        }
        return out;
    }

    /** Hconn validity (W10 / W11): under CICS the only valid handle is MQHC_DEF_HCONN (0); under batch a live handle
     *  returned by MQCONN (1, 2, 3 ...) is required. Any other value is MQRC_HCONN_ERROR (2018, "Connection handle not
     *  valid", listed on every call). A call that answers 2018 still counts as a call of its verb (planned). */
    // [rule RT-MQ-CONNECTION]
    private int hconnReason(Ref hconn, int plannedReason) {
        if (!batchMode) {
            return be32(hconn, 0) != 0 ? 2018 : plannedReason;
        }
        return (!connected || be32(hconn, 0) != activeHconn) ? 2018 : plannedReason;
    }

    private boolean batchMode;  // false = CICS (W10), true = z/OS batch (W11)
    private boolean connected;  // CICS: an MQCONN was issued (W10); batch: currently connected (W11)
    private int activeHconn;    // CICS: 0 (MQHC_DEF_HCONN); batch: 1, 2, 3 ... while connected, -1 otherwise
    private int hconnSeq;       // batch: next deterministic Hconn (extends W4)

    private void connectQmgr(String verb, Ref qmgrName, Ref hconn, Ref cc, Ref rc) {
        int r = 0;
        if (!batchMode) {
            r = connected ? 2002 : 0;  // MQRC_ALREADY_CONNECTED
            connected = true;
            put32(hconn, 0, 0);
        } else {
            String qm = name48(qmgrName, 0);
            if (!qm.isEmpty() && !qm.equals(qmgr)) {
                r = 2058;  // MQRC_Q_MGR_NAME_ERROR
                put32(hconn, 0, -1);  // MQHC_UNUSABLE_HCONN
            } else if (connected) {
                r = 2002;  // MQRC_ALREADY_CONNECTED
                put32(hconn, 0, activeHconn);
            } else {
                connected = true;
                activeHconn = ++hconnSeq;
                put32(hconn, 0, activeHconn);
            }
        }
        done(cc, rc, r);
        sink.event(verb, "queue", "", "cc", comp(r), "rc", r, "hconn", be32(hconn, 0));
    }

    /** MQCONN (QMgrName, Hconn, CompCode, Reason) -- W10 (CICS) / W11 (batch). */
    // [rule RT-MQ-CONNECTION]
    public void mqconn(Ref qmgrName, Ref hconn, Ref cc, Ref rc) {
        connectQmgr("MQCONN", qmgrName, hconn, cc, rc);
    }

    /** MQCONNX (QMgrName, ConnectOpts, Hconn, CompCode, Reason) -- W12. Modelled: MQCNO version 1 with MQCNO_NONE (0) /
     *  MQCNO_STANDARD_BINDING (0); and a failing call, a connection-tag option (2, 4, 8, 16) in a version 1 or 2 MQCNO,
     *  which IBM says is not valid below version 3: 2046 (the code is inferred), Hconn unchanged (assumed), no
     *  connection. Any other version, StrucId or option bit is refused by name. */
    // [rule RT-MQ-CONNECTION]
    public void mqconnx(Ref qmgrName, Ref cno, Ref hconn, Ref cc, Ref rc) {
        if (!bytesAre(cno, 0, "CNO ")) {
            throw refused("MQCONNX", "an MQCNO whose StrucId is not 'CNO ' (MQRC_CNO_ERROR)");
        }
        int v = be32(cno, 4);
        int o = be32(cno, 8);
        if ((v == 1 || v == 2) && o != 0 && (o & ~30) == 0) {
            String qm = name48(qmgrName, 0);
            if (batchMode && !qm.isEmpty() && !qm.equals(qmgr)) {
                throw refused("MQCONNX", "a connection-tag option below MQCNO version 3 with another queue manager's name");
            }
            done(cc, rc, 2046);  // MQRC_OPTIONS_ERROR
            sink.event("MQCONNX", "queue", "", "cc", 2, "rc", 2046, "hconn", be32(hconn, 0));
            return;
        }
        if (v != 1) {
            throw refused("MQCONNX", "an MQCNO version other than 1");
        }
        if (o != 0) {
            throw refused("MQCONNX", "an MQCNO option other than MQCNO_NONE / MQCNO_STANDARD_BINDING");
        }
        connectQmgr("MQCONNX", qmgrName, hconn, cc, rc);
    }

    /** MQDISC (Hconn, CompCode, Reason) -- W10 (CICS) / W11 (batch).
     *  CICS: no effect; handles, connection and unit of work stay, Hconn left as it was.
     *  Batch: closes all open object handles (MQCO_NONE, usage 1), commits any open local unit of work (usage 2a),
     *  invalidates the connection and sets Hconn to MQHC_UNUSABLE_HCONN (-1; assumed, IBM: undefined on z/OS). */
    // [rule RT-MQ-CONNECTION]
    public void mqdisc(Ref hconn, Ref cc, Ref rc) {
        if (inConsumer) {
            throw refused("MQDISC", "a disconnect from inside a consumer");
        }
        int r = hconnReason(hconn, 0);
        if (batchMode && r == 0) {
            for (Handle h : handles) {
                h.open()[0] = false;
            }
            callbacks.clear();
            started = 0;
            held = false;
            subs.clear();  // a non-durable subscription ends with its connection
            for (Msg x : msgs) {
                x.marks = 0;  // IBM MQGMO marks (W15): all end with the connection
                x.coop = false;
            }
            uowEnd(false);
            for (int q = 0; q < qnames.size(); q++) {
                if (kind(q) == Q_TEMP) {
                    deleteDynamic(q);
                }
            }
            connected = false;
            activeHconn = -1;
            put32(hconn, 0, -1);  // MQHC_UNUSABLE_HCONN
        }
        done(cc, rc, r);
        sink.event("MQDISC", "queue", "", "cc", comp(r), "rc", r);
    }

    /** MQCMIT (Hconn, CompCode, Reason) -- W11. IBM: z/OS batch commits the local unit of work (no-op 0/0 if none is
     *  open); under CICS, returns MQCC_FAILED / MQRC_ENVIRONMENT_ERROR (2012). */
    // [rule RT-MQ-UNIT-OF-WORK]
    public void mqcmit(Ref hconn, Ref cc, Ref rc) {
        int r = batchMode ? hconnReason(hconn, planned("MQCMIT")) : 2012;
        if (r == 0) {
            uowEnd(false);
        }
        done(cc, rc, r);
        sink.event("MQCMIT", "queue", "", "cc", comp(r), "rc", r);
    }

    /** MQBACK (Hconn, CompCode, Reason) -- W11. IBM: z/OS batch backs out the local unit of work (deletes PUT_PENDING,
     *  reinstates GET_PENDING with BackoutCount + 1; no-op 0/0 if none is open); under CICS, MQRC_ENVIRONMENT_ERROR (2012). */
    // [rule RT-MQ-UNIT-OF-WORK]
    public void mqback(Ref hconn, Ref cc, Ref rc) {
        int r = batchMode ? hconnReason(hconn, planned("MQBACK")) : 2012;
        if (r == 0) {
            uowEnd(true);
        }
        done(cc, rc, r);
        sink.event("MQBACK", "queue", "", "cc", comp(r), "rc", r);
    }

    /** SRRCMIT (ReturnCode) -- W11 (#11508). RRS commits the unit of recovery, which MQ joins through CSQBRSTB: the
     *  local unit of work commits as MQCMIT's does. ASSUMED: return code 0 and no MQ event; with no unit of work open
     *  it is a no-op. */
    // [rule RT-MQ-UNIT-OF-WORK]
    public void srrcmit(Ref returnCode) {
        uowEnd(false);
        put32(returnCode, 0, 0);
    }

    /** SRRBACK (ReturnCode) -- W11 (#11508). RRS backs out the unit of recovery: the local unit of work backs out as
     *  MQBACK's does (puts dropped, gets reinstated with BackoutCount + 1). ASSUMED: return code 0. */
    // [rule RT-MQ-UNIT-OF-WORK]
    public void srrback(Ref returnCode) {
        uowEnd(true);
        put32(returnCode, 0, 0);
    }

    /** the MQPUT1 warnings a case plans: the message is put all the same (W16) */
    private static final List<Integer> PUT1_WARNINGS = List.of(2049, 2241, 2242);

    /** IBM: MQCC_WARNING for truncation, ALREADY_CONNECTED, and MQINQ short-buffer warnings; MQCC_FAILED otherwise */
    private static int comp(int r) {
        return r == 0 ? 0 : (r == 2079 || r == 2080 || r == 2002 || r == 2008 || r == 2022 || r == 2209 || PUT1_WARNINGS.contains(r)) ? 1 : 2;
    }

    private static void done(Ref cc, Ref rc, int r) {
        put32(cc, 0, comp(r));
        put32(rc, 0, r);
    }

    private String qname(int q) {
        return q >= 0 ? qnames.get(q) : "";
    }

    private int handle(Ref hobj) {
        int h = be32(hobj, 0);
        return h >= 1 && h <= handles.size() && handles.get(h - 1).open()[0] ? h - 1 : -1;
    }

    /** MQOD checks shared by MQOPEN and MQPUT1: version 1 or 2 (no distribution list), queue index or -1 (2085) */
    private int resolveOd(String call, Ref od, String[] name) {
        if (!bytesAre(od, 0, "OD  ")) {
            throw refused(call, "an MQOD whose StrucId is not 'OD  ' (MQRC_OD_ERROR)");
        }
        int v = be32(od, 4);
        if (v != 1 && v != 2) {
            throw refused(call, "an MQOD version other than 1 or 2");
        }
        if (v == 2 && be32(od, 168) != 0) {
            throw refused(call, "an MQOD version-2 distribution list (RecsPresent != 0)");
        }
        if (be32(od, 8) != 1) {
            throw refused(call, "an ObjectType other than MQOT_Q");
        }
        name[0] = name48(od, 12);
        String qm = name48(od, 60);
        if (!qm.isEmpty() && !qm.equals(qmgr)) {
            throw refused(call, "a queue on another queue manager (ObjectQMgrName)");
        }
        return findQ(name[0]);
    }

    // [rule RT-MQ-DYNAMIC-QUEUE]
    private int kind(int q) {
        return qkind.getOrDefault(q, 0);
    }

    private int findQ(String name) {
        for (int q = 0; q < qnames.size(); q++) {
            if (kind(q) != Q_DELETED && qnames.get(q).equals(name)) {
                return q;
            }
        }
        return -1;
    }

    /** A temporary dynamic queue and its messages, deleted (IBM MQCLOSE: its creator's close deletes it whatever
     *  MQCO_*). */
    private void deleteDynamic(int q) {
        qkind.put(q, Q_DELETED);
        for (Msg m : msgs) {
            if (m.q == q) {
                m.state = GONE;
            }
        }
    }

    /** IBM MQOPEN of a model queue: a dynamic queue is created with the model's attributes, DynamicQName's trailing '*'
     *  replaced to make its name unique (ASSUMED: 16 hex digits of a counter), and ObjectName and ObjectQMgrName are
     *  set to the new queue's; DynamicQName is left as it was. Only the 'prefix*' form is modelled, prefix 1-32. */
    private int createDynamic(int model, Ref od) {
        String dyn = name48(od, 108);
        int n = dyn.length();
        if (n < 2 || n > 33 || dyn.indexOf('*') != n - 1) {
            throw refused("MQOPEN", "a DynamicQName that is not a prefix of 1-32 characters and '*'");
        }
        String name = dyn.substring(0, n - 1) + String.format("%016X", ++dynamicQueues);
        if (findQ(name) >= 0) {
            throw refused("MQOPEN", "a dynamic queue whose name a stated queue already has");
        }
        int q = qnames.size();
        qnames.add(name);
        qdefaults.add(qdefaults.get(model).clone());
        qkind.put(q, Q_TEMP);
        qowner.put(q, handles.size());
        pad(od, 12, name, 48);
        pad(od, 60, qmgr, 48);
        return q;
    }

    /** MQOPEN (Hconn, ObjDesc, Options, Hobj, CompCode, Reason) */
    // [rule RT-MQ-OPEN]
    public void mqopen(Ref hconn, Ref od, Ref options, Ref hobj, Ref cc, Ref rc) {
        int o = be32(options, 0);
        int fr = hconnReason(hconn, planned("MQOPEN"));
        if (fr != 0) {
            done(cc, rc, fr);
            sink.event("MQOPEN", "queue", name48(od, 12), "cc", comp(fr), "rc", fr, "options", o, "hobj", 0);
            return;
        }
        if ((o & ~OO_MODELLED) != 0) {
            throw refused("MQOPEN", "an option other than INPUT-*, BROWSE, OUTPUT, INQUIRE, SET, SAVE-ALL-CONTEXT, "
                    + "PASS-*-CONTEXT, CO-OP, FAIL-IF-QUIESCING");
        }
        String[] name = new String[1];
        int q = resolveOd("MQOPEN", od, name);
        int inputs = ((o & 1) != 0 ? 1 : 0) + ((o & 2) != 0 ? 1 : 0) + ((o & 4) != 0 ? 1 : 0);
        int r = 0;
        // IBM MQOPEN Options: one MQOO_INPUT_* at most; an input, output, browse, inquire or set option;
        // SAVE_ALL_CONTEXT needs an input option, PASS_*_CONTEXT needs MQOO_OUTPUT, CO_OP needs MQOO_BROWSE
        // (MQRC_OPTIONS_ERROR 2046)
        if (inputs > 1 || (inputs == 0 && (o & (OO_OUTPUT | OO_BROWSE | OO_INQUIRE | OO_SET)) == 0)
                || ((o & OO_SAVE_ALL) != 0 && inputs == 0) || ((o & OO_PASS) != 0 && (o & OO_OUTPUT) == 0)
                || ((o & OO_CO_OP) != 0 && (o & OO_BROWSE) == 0)) {
            r = 2046;
        } else if (q < 0) {
            r = 2085;  // MQRC_UNKNOWN_OBJECT_NAME
        }
        if (r == 0 && inputs > 0) {
            for (Handle h : handles) {
                if (h.open()[0] && h.q() == q && ((h.opts() | o) & 4) != 0 && (h.opts() & OO_INPUT) != 0) {
                    throw refused("MQOPEN", "a queue opened for input twice with MQOO_INPUT_EXCLUSIVE "
                            + "(MQRC_OBJECT_IN_USE)");
                }
            }
        }
        if (r == 0) {
            if (handles.size() == 64) {
                throw refused("MQOPEN", "more than 64 object handles in a task");
            }
            if (kind(q) == Q_MODEL) {
                // the event names the model, as the program did; later calls name the new queue
                q = createDynamic(q, od);
            }
            handles.add(new Handle(q, o, new boolean[] {true}, new int[] {-1},
                    new int[] {-1}, new Order(), new Position[] {new Position()}));  // lock: the locked message or -1 (W14)
            put32(hobj, 0, handles.size());  // W4: handles are 1, 2, 3 ... in the order opened
        }
        done(cc, rc, r);
        sink.event("MQOPEN", "queue", name[0], "cc", comp(r), "rc", r, "options", o, "hobj", r != 0 ? 0 : handles.size());
    }

    // publish/subscribe (W18): z/OS batch, a non-durable subscription to a managed queue
    private static final int SO_CREATE = 2;
    private static final int SO_MANAGED = 32;
    private static final int SO_ON_REQUEST = 2048;
    private static final int SO_FAIL_IF_QUIESCING = 8192;
    private static final int TOPICLEN = 256;

    private record Subscription(String topic, boolean onRequest, int hobj) {
    }

    private static boolean noCharv(Ref r, int off) {
        return be32(r, off) == 0 && be32(r, off + 12) == 0;
    }

    /** MQSD ObjectString, by VSOffset from the start of the MQSD and VSLength (or -1, null terminated) */
    private static String topicString(Ref sd) {
        int off = be32(sd, 120);
        int len = be32(sd, 128);
        if (be32(sd, 116) != 0 || be32(sd, 132) != 0 || off <= 0 || off > 65536 || len == 0 || len < -1
                || len > TOPICLEN) {
            throw refused("MQSUB", "an ObjectString other than VSOffset and a VSLength of 1-256 in the default CCSID");
        }
        StringBuilder out = new StringBuilder();
        int from = sd.at() + off;
        for (int n = 0; len < 0 ? sd.b()[from + n] != 0 : n < len; n++) {
            int c = sd.b()[from + n] & 0xFF;
            if (n == TOPICLEN || c < 0x20 || c > 0x7E || "#+*?".indexOf(c) >= 0) {
                throw refused("MQSUB", "a topic string with a wildcard or a non-printable character, or over 256 long");
            }
            out.append((char) c);
        }
        if (out.toString().isBlank()) {
            throw refused("MQSUB", "an empty or all blank topic string");
        }
        return out.toString();  // trailing blanks are part of the topic (W18, assumed)
    }

    /** a topic as an event names it, for both models: trailing blanks dropped, any other blank shown as ~ */
    private static String topicLabel(String topic) {
        return topic.stripTrailing().replace(' ', '~');
    }

    /** the topic's retained publication, if the case states one, put on the subscription's managed queue */
    private boolean sendRetained(String topic, int q) {
        byte[][] m = topics.get(topic);
        if (m != null) {
            add(q, m[0].clone(), m[1].clone(), AVAIL);
        }
        return m != null;
    }

    /** MQSUB (Hconn, SubDesc, Hobj, Hsub, CompCode, Reason) */
    // [rule RT-MQ-SUBSCRIBE]
    public void mqsub(Ref hconn, Ref sd, Ref hobj, Ref hsub, Ref cc, Ref rc) {
        if (!batchMode) {
            throw refused("MQSUB", "a subscription under CICS");
        }
        int fr = hconnReason(hconn, planned("MQSUB"));
        int o = be32(sd, 8);
        if (fr != 0) {
            done(cc, rc, fr);
            sink.event("MQSUB", "queue", "", "cc", comp(fr), "rc", fr, "options", o, "hobj", 0);
            return;
        }
        if (!bytesAre(sd, 0, "SD  ") || be32(sd, 4) != 1) {
            throw refused("MQSUB", "an MQSD other than version 1");
        }
        if ((o & ~(SO_ON_REQUEST | SO_FAIL_IF_QUIESCING)) != (SO_CREATE | SO_MANAGED)) {
            throw refused("MQSUB", "options other than CREATE and MANAGED, with PUBLICATIONS-ON-REQUEST or "
                    + "FAIL-IF-QUIESCING");
        }
        byte name = sd.b()[sd.at() + 12];
        if ((name != ' ' && name != 0) || be32(sd, 112) != -1 || !noCharv(sd, 136) || !noCharv(sd, 156)
                || be32(sd, 200) != -3 || !noCharv(sd, 268) || be32(sd, 288) != 1 || !noCharv(sd, 292)
                || be32(sd, 300) != 0) {
            throw refused("MQSUB", "an ObjectName, SubName, SubUserData, SelectionString or ResObjectString, or a "
                    + "SubExpiry, PubPriority or SubLevel other than the default");
        }
        String topic = topicString(sd);
        if (handles.size() + 2 > 64) {
            throw refused("MQSUB", "a subscription beyond the model's tables");
        }
        int q = qnames.size();
        qnames.add("SYSTEM.MANAGED.NDURABLE." + String.format("%016X", ++managedQueues));
        qdefaults.add(new int[] {0, 0, -1});
        qkind.put(q, Q_MANAGED);
        int object = handles.size();
        for (int k = 0; k < 2; k++) {  // Hobj (MQOO_INPUT_SHARED and BROWSE), then Hsub (the numbering is assumed)
            handles.add(new Handle(q, k == 0 ? 2 | OO_BROWSE : 0, new boolean[] {k == 0}, new int[] {-1},
                    new int[] {-1}, new Order(), new Position[] {new Position()}));
        }
        boolean onRequest = (o & SO_ON_REQUEST) != 0;
        subs.put(object + 1, new Subscription(topic, onRequest, object));
        if (!onRequest) {
            sendRetained(topic, q);
        }
        put32(hobj, 0, object + 1);
        put32(hsub, 0, object + 2);
        done(cc, rc, 0);
        sink.event("MQSUB", "queue", topicLabel(topic), "cc", 0, "rc", 0, "options", o, "hobj", object + 1);
    }

    /** MQSUBRQ (Hconn, Hsub, Action, SubRqOpts, CompCode, Reason) */
    // [rule RT-MQ-SUBSCRIBE]
    public void mqsubrq(Ref hconn, Ref hsub, Ref action, Ref sro, Ref cc, Ref rc) {
        if (!batchMode) {
            throw refused("MQSUBRQ", "a subscription under CICS");
        }
        int fr = hconnReason(hconn, planned("MQSUBRQ"));
        if (fr != 0) {
            done(cc, rc, fr);
            sink.event("MQSUBRQ", "queue", "", "cc", comp(fr), "rc", fr);
            return;
        }
        Subscription s = subs.get(be32(hsub, 0) - 1);
        if (s == null) {
            throw refused("MQSUBRQ", "an Hsub that is not an open subscription");
        }
        if (!s.onRequest()) {
            throw refused("MQSUBRQ", "a subscription without MQSO_PUBLICATIONS_ON_REQUEST");
        }
        if (be32(action, 0) != 1) {
            throw refused("MQSUBRQ", "an Action other than MQSR_ACTION_PUBLICATION");
        }
        if (!bytesAre(sro, 0, "SRO ") || be32(sro, 4) != 1 || be32(sro, 8) != 0) {
            throw refused("MQSUBRQ", "an MQSRO other than version 1 with no options");
        }
        if (!handles.get(s.hobj()).open()[0]) {
            throw refused("MQSUBRQ", "a subscription whose managed queue handle was closed");
        }
        int r = sendRetained(s.topic(), handles.get(s.hobj()).q()) ? 0 : 2437;  // MQRC_NO_RETAINED_MSG
        if (r == 0) {
            put32(sro, 12, 1);  // NumPubs; left as it was when none is sent (assumed)
        }
        done(cc, rc, r);
        sink.event("MQSUBRQ", "queue", topicLabel(s.topic()), "cc", comp(r), "rc", r);
    }

    /** MQCLOSE (Hconn, Hobj, Options, CompCode, Reason) */
    // [rule RT-MQ-CLOSE]
    public void mqclose(Ref hconn, Ref hobj, Ref options, Ref cc, Ref rc) {
        int fr = hconnReason(hconn, planned("MQCLOSE"));
        if (fr != 0) {
            int fh = handle(hobj);
            done(cc, rc, fr);
            sink.event("MQCLOSE", "queue", qname(fh >= 0 ? handles.get(fh).q() : -1), "cc", comp(fr), "rc", fr,
                    "options", be32(options, 0));
            return;
        }
        if (subs.containsKey(be32(hobj, 0) - 1)) {  // a subscription handle: MQCO_NONE removes a non-durable one (W18)
            if (be32(options, 0) != 0) {
                throw refused("MQCLOSE", "an option other than MQCO_NONE on a subscription");
            }
            subs.remove(be32(hobj, 0) - 1);
            put32(hobj, 0, -1);
            done(cc, rc, 0);
            sink.event("MQCLOSE", "queue", "", "cc", 0, "rc", 0, "options", be32(options, 0));
            return;
        }
        int h = handle(hobj);
        int q = h >= 0 ? handles.get(h).q() : -1;
        int o = be32(options, 0);
        boolean creator = q >= 0 && kind(q) == Q_TEMP && qowner.get(q) == h;
        // MQCO_DELETE (1) and MQCO_DELETE_PURGE (2) only on the handle that made a temporary dynamic queue
        if (o < 0 || o > 2 || (o != 0 && h >= 0 && !creator)) {
            throw refused("MQCLOSE", "an option other than MQCO_NONE, or a delete option on a queue its handle "
                    + "did not create");
        }
        int r = h < 0 ? 2019 : 0;  // MQRC_HOBJ_ERROR
        if (h >= 0) {
            // IBM: MQCC_WARNING, the handle closes; an incomplete message is reported over an incomplete group (W16)
            int put = handles.get(h).order().open;
            Position saved = handles.get(h).at()[0];
            int got = saved.lo ? saved.open : 0;
            if (put == 2 || got == 2) {
                r = 2242;
            } else if (put != 0 || got != 0) {
                r = 2241;
            }
            handles.get(h).at()[0].back = null;
            handles.get(h).open()[0] = false;
            callbacks.remove(h);  // IBM MQCB: closing the handle deregisters
            // IBM MQGMO marks (W15): a handle's marks end when it is closed, the cooperating set's with its last handle
            boolean member = handles.stream().anyMatch(x -> x.open()[0] && x.q() == q && (x.opts() & OO_CO_OP) != 0);
            for (Msg x : msgs) {
                x.marks &= ~(1L << h);
                if (x.q == q && !member) {
                    x.coop = false;
                }
            }
            put32(hobj, 0, -1);  // MQHO_UNUSABLE_HOBJ
            if (creator) {
                int gone = q;
                if (handles.stream().anyMatch(x -> x.open()[0] && x.q() == gone)) {
                    throw refused("MQCLOSE", "a dynamic queue deleted while another handle holds it open");
                }
                deleteDynamic(q);
            }
        }
        done(cc, rc, r);
        sink.event("MQCLOSE", "queue", qname(q), "cc", comp(r), "rc", r, "options", o);
    }

    /** Check MQMD version 1 or 2 (W12): with no MsgFlags the version-2 fields are at their defaults; with flags (W16)
     *  only the MsgSeqNumber of a group member and the Offset of a segment are read. `managed` (MQPMO_LOGICAL_ORDER, or any
     *  MQGET): what the MQMD holds in GroupId, MsgSeqNumber and Offset is not checked here. */
    private static int checkMd(String call, Ref md, boolean managed) {
        if (!bytesAre(md, 0, "MD  ")) {
            throw refused(call, "an MQMD whose StrucId is not 'MD  ' (MQRC_MD_ERROR)");
        }
        int v = be32(md, 4);
        if (v != 1 && v != 2) {
            throw refused(call, "an MQMD other than version 1 or 2");
        }
        if (v == 2) {
            int flags = be32(md, 356);
            if ((flags & ~31) != 0) {
                throw refused(call, "an MQMD MsgFlags bit outside the segmentation and group flags");
            }
            if (managed) {
                return v;
            }
            if (flags == 0 && (!zero(md, 324, 24) || be32(md, 348) != 1 || be32(md, 352) != 0)) {
                throw refused(call, "MQMD version-2 grouping or segmentation with no MsgFlags");
            }
            if ((flags & (MQMF_MSG_IN_GROUP | MQMF_LAST_MSG_IN_GROUP)) != 0 && be32(md, 348) < 1) {
                throw refused(call, "a MsgSeqNumber below 1 (MQRC_MSG_SEQ_NUMBER_ERROR)");
            }
            if ((flags & (MQMF_SEGMENT | MQMF_LAST_SEGMENT)) != 0 && be32(md, 352) < 0) {
                throw refused(call, "a negative Offset (MQRC_OFFSET_ERROR)");
            }
        }
        return v;
    }

    /** A message's MsgFlags; a segment inside a group is not modelled where the grouping is read (W16). */
    // [rule RT-MQ-GET-LOGICAL-ORDER]
    private static int flagsOf(Msg m) {
        int f = mdInt(m.ext, 32);
        if ((f & MQMF_GROUP_BITS) != 0 && (f & MQMF_SEGMENT_BITS) != 0) {
            throw refused("MQGET", "a segmented message inside a group (W16)");
        }
        return f;
    }

    /** IBM MQGMO_LOGICAL_ORDER: with no current group or logical message only MsgSeqNumber 1 at Offset 0 is eligible, else
     *  only the next member or segment of the current one. */
    private static boolean nextInOrder(Msg m, Position g) {
        int f = flagsOf(m);
        if (g.open == 0) {
            return mdInt(m.ext, 24) == 1 && mdInt(m.ext, 28) == 0;
        }
        if (!Arrays.equals(m.ext, 0, 24, g.gid, 0, 24)) {
            return false;
        }
        if (g.open == 1) {
            return (f & MQMF_GROUP_BITS) != 0 && mdInt(m.ext, 24) == g.seq + 1;
        }
        return (f & MQMF_SEGMENT_BITS) != 0 && mdInt(m.ext, 28) == g.off;
    }

    /** The segments of the logical message segment `head` starts, in offset order; empty when one is not there to get. */
    // [rule RT-MQ-GET-COMPLETE-MSG]
    private List<Integer> segments(int head, java.util.BitSet elsewhere) {
        List<Integer> parts = new ArrayList<>();
        Msg first = msgs.get(head);
        int off = 0;
        for (int i = head; i >= 0;) {
            if (parts.size() == 256) {
                throw refused("MQGET", "a logical message of more than 256 segments");
            }
            parts.add(i);
            if ((flagsOf(msgs.get(i)) & MQMF_LAST_SEGMENT) != 0) {
                return parts;
            }
            if (msgs.get(i).data.length == 0) {
                break;
            }
            off += msgs.get(i).data.length;
            i = -1;
            for (int j = 0; j < msgs.size() && i < 0; j++) {
                Msg x = msgs.get(j);
                if (x.q == first.q && x.state == AVAIL && !elsewhere.get(j) && (flagsOf(x) & MQMF_SEGMENT_BITS) != 0
                        && Arrays.equals(x.ext, 0, 24, first.ext, 0, 24) && mdInt(x.ext, 28) == off) {
                    i = j;
                }
            }
        }
        return new ArrayList<>();
    }

    // [rule RT-MQ-GET-AVAILABILITY]
    /** IBM MQGMO_ALL_MSGS_AVAILABLE: the group's members, MsgSeqNumber 1 to the last, are all there to get. */
    private boolean groupComplete(int of, java.util.BitSet elsewhere) {
        Msg one = msgs.get(of);
        for (int want = 1;; want++) {
            Msg found = null;
            for (int j = 0; j < msgs.size() && found == null; j++) {
                Msg x = msgs.get(j);
                if (x.q == one.q && x.state == AVAIL && !elsewhere.get(j) && Arrays.equals(x.ext, 0, 24, one.ext, 0, 24)
                        && (flagsOf(x) & MQMF_GROUP_BITS) != 0 && mdInt(x.ext, 24) == want) {
                    found = x;
                }
            }
            if (found == null) {
                return false;
            }
            if ((flagsOf(found) & MQMF_LAST_MSG_IN_GROUP) != 0) {
                return true;
            }
        }
    }

    /** IBM MQGMO_ALL_SEGMENTS_AVAILABLE: segment `of` belongs to a logical message whose segments are all there to get. */
    private boolean messageComplete(int of, java.util.BitSet elsewhere) {
        Msg one = msgs.get(of);
        for (int j = 0; j < msgs.size(); j++) {
            Msg x = msgs.get(j);
            if (x.q == one.q && x.state == AVAIL && !elsewhere.get(j) && Arrays.equals(x.ext, 0, 24, one.ext, 0, 24)
                    && (flagsOf(x) & MQMF_SEGMENT_BITS) != 0 && mdInt(x.ext, 28) == 0
                    && segments(j, elsewhere).contains(of)) {
                return true;
            }
        }
        return false;
    }

    /** IBM MQMO_*: each match option selects by its MQMD field; MQMI_NONE, MQCI_NONE and MQGI_NONE match any. */
    private static boolean matches(Msg m, Ref md, int opts) {
        if ((opts & 1) != 0 && !zero(md, 48, 24) && !Arrays.equals(m.md, 48, 72, md.b(), md.at() + 48, md.at() + 72)) {
            return false;
        }
        if ((opts & 2) != 0 && !zero(md, 72, 24) && !Arrays.equals(m.md, 72, 96, md.b(), md.at() + 72, md.at() + 96)) {
            return false;
        }
        if ((opts & 4) != 0 && !zero(md, 324, 24) && !Arrays.equals(m.ext, 0, 24, md.b(), md.at() + 324, md.at() + 348)) {
            return false;
        }
        return (opts & 8) == 0 || mdInt(m.ext, 24) == be32(md, 348);
    }

    /** MQGET (Hconn, Hobj, MsgDesc, GetMsgOpts, BufferLength, Buffer, DataLength, CompCode, Reason) */
    // [rule RT-MQ-GET]
    public void mqget(Ref hconn, Ref hobj, Ref md, Ref gmo, Ref buflen, Ref buffer, Ref datalen, Ref cc, Ref rc) {
        int fr = hconnReason(hconn, planned("MQGET"));
        if (fr != 0) {
            int fh = handle(hobj);
            done(cc, rc, fr);
            getEvent("MQGET", gmo, "queue", qname(fh >= 0 ? handles.get(fh).q() : -1), "cc", comp(fr), "rc", fr, "len", -1,
                    "options", be32(gmo, 8), "data", "");
            return;
        }
        int h = handle(hobj);
        int[] got = take(h, md, gmo, be32(buflen, 0), buffer, datalen, false);
        int r = got[0];
        done(cc, rc, r);
        getEvent("MQGET", gmo, "queue", qname(h >= 0 ? handles.get(h).q() : -1), "cc", comp(r), "rc", r, "len", got[1],
                "options", be32(gmo, 8), "data", HEX.formatHex(buffer.b(), buffer.at(), buffer.at() + got[2]));
    }

    /** A get's event, with the WaitInterval IBM reads only under MQGMO_WAIT: it changes nothing here (W2), a real
     *  queue manager waits that long. */
    private void getEvent(String kind, Ref gmo, Object... kv) {
        if ((be32(gmo, 8) & GMO_WAIT) != 0) {
            kv = Arrays.copyOf(kv, kv.length + 2);
            kv[kv.length - 2] = "wait";
            kv[kv.length - 1] = be32(gmo, 12);
        }
        sink.event(kind, kv);
    }

    /** What an MQGET on handle `h` does, also the get behind a delivery: {reason, the message length or -1, the bytes
     *  copied}. */
    private int[] take(int h, Ref md, Ref gmo, int bl, Ref buffer, Ref datalen, boolean delivery) {
        // IBM MQGMO_UNLOCK: MsgDesc, BufferLength, Buffer and DataLength are not checked or altered (W14)
        boolean unlock = bytesAre(gmo, 0, "GMO ") && (be32(gmo, 8) & GMO_UNLOCK) != 0;
        int mdv = unlock ? 0 : checkMd("MQGET", md, true);  // IBM: MQGET reads them only as match options say
        if (!bytesAre(gmo, 0, "GMO ")) {
            throw refused("MQGET", "an MQGMO whose StrucId is not 'GMO ' (MQRC_GMO_ERROR)");
        }
        int gmov = be32(gmo, 4);
        if (gmov != 1 && gmov != 2) {
            throw refused("MQGET", "an MQGMO other than version 1 or 2");
        }
        int matchOpts = gmov == 2 ? be32(gmo, 72) : 3;
        if ((matchOpts & ~15) != 0) {
            throw refused("MQGET", "an MQGMO MatchOptions other than NONE, MATCH-MSG-ID, MATCH-CORREL-ID, MATCH-GROUP-ID, "
                    + "MATCH-MSG-SEQ-NUMBER");
        }
        if (!unlock && (matchOpts & 12) != 0 && mdv != 2) {
            throw refused("MQGET", "MQMO_MATCH_GROUP_ID or MATCH-MSG-SEQ-NUMBER with a version-1 MQMD");
        }
        int o = be32(gmo, 8);
        int q = h >= 0 ? handles.get(h).q() : -1;
        int r = 0;
        if ((o & ~GMO_MODELLED) != 0) {
            throw refused("MQGET", "an option other than WAIT, SYNCPOINT, NO-SYNCPOINT, BROWSE-FIRST, BROWSE-NEXT, "
                    + "ACCEPT-TRUNCATED-MSG, MSG-UNDER-CURSOR, LOCK, UNLOCK, BROWSE-MSG-UNDER-CURSOR, FAIL-IF-QUIESCING, "
                    + "CONVERT, MARK-BROWSE-HANDLE, MARK-BROWSE-CO-OP, UNMARK-BROWSE-CO-OP, UNMARK-BROWSE-HANDLE, "
                    + "UNMARKED-BROWSE-MSG, LOGICAL-ORDER, COMPLETE-MSG, ALL-MSGS-AVAILABLE, ALL-SEGMENTS-AVAILABLE");
        }
        boolean isBrowse = (o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT | GMO_BROWSE_CURSOR)) != 0;
        int browseBits = ((o & GMO_BROWSE_FIRST) != 0 ? 1 : 0) + ((o & GMO_BROWSE_NEXT) != 0 ? 1 : 0)
                + ((o & GMO_UNDER_CURSOR) != 0 ? 1 : 0) + ((o & GMO_BROWSE_CURSOR) != 0 ? 1 : 0);
        Msg m = null;
        int mIdx = -1;
        boolean logical = (o & GMO_LOGICAL_ORDER) != 0;
        boolean complete = (o & GMO_COMPLETE_MSG) != 0;
        boolean sync = (o & GMO_NOSYNC) == 0;
        boolean allMsgs = (o & GMO_ALL_MSGS) != 0;
        boolean allSegs = allMsgs || (o & GMO_ALL_SEGMENTS) != 0;  // IBM: implied
        Position at = h >= 0 ? handles.get(h).at()[0] : null;
        // IBM MQGMO_LOCK: a locked message is invisible to any other handle open for the queue (W14)
        java.util.BitSet elsewhere = new java.util.BitSet();
        for (int j = 0; j < handles.size(); j++) {
            if (j != h && handles.get(j).open()[0] && handles.get(j).lock()[0] >= 0) {
                elsewhere.set(handles.get(j).lock()[0]);
            }
        }
        if (h < 0) {
            r = 2019;  // MQRC_HOBJ_ERROR
        } else if (unlock) {
            if ((o & ~(GMO_UNLOCK | GMO_NOSYNC | 8192)) != 0) {
                r = 2046;  // NO_WAIT, NO_SYNCPOINT only
            } else if (handles.get(h).lock()[0] < 0) {
                r = 2209;  // MQRC_NO_MSG_LOCKED, a warning
            } else {
                handles.get(h).lock()[0] = -1;
            }
        } else if (isBrowse && (handles.get(h).opts() & OO_BROWSE) == 0) {
            r = 2036;  // MQRC_NOT_OPEN_FOR_BROWSE
        } else if (!isBrowse && (handles.get(h).opts() & OO_INPUT) == 0) {
            r = 2037;  // MQRC_NOT_OPEN_FOR_INPUT
        } else if (((o & GMO_SYNC) != 0 && (o & GMO_NOSYNC) != 0) || browseBits > 1
                || ((o & GMO_SYNC) != 0 && isBrowse) || ((o & GMO_LOCK) != 0 && !isBrowse)
                // IBM MQGMO mark options: browse only, never with LOCK, and the listed mark/unmark pairs
                || ((o & (GMO_MARKS & ~GMO_UNMARKED)) != 0 && !isBrowse) || ((o & GMO_MARKS) != 0 && (o & GMO_LOCK) != 0)
                || ((o & GMO_UNMARK_CO_OP) != 0 && (o & (GMO_MARK_CO_OP | GMO_UNMARKED | GMO_UNMARK_HANDLE)) != 0)
                || ((o & GMO_UNMARK_HANDLE) != 0 && (o & (GMO_MARK_CO_OP | GMO_UNMARKED)) != 0)) {
            r = 2046;  // MQRC_OPTIONS_ERROR
        } else if ((o & (GMO_MARK_CO_OP | GMO_UNMARK_CO_OP)) != 0 && (handles.get(h).opts() & OO_CO_OP) == 0) {
            throw refused("MQGET", "a cooperating-set mark on a handle not opened with MQOO_CO_OP");
        } else if ((o & GMO_UNMARKED) != 0 && (o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT)) == 0) {
            throw refused("MQGET", "MQGMO_UNMARKED_BROWSE_MSG without BROWSE-FIRST or BROWSE-NEXT");
        } else if ((o & GMO_MARK_HANDLE) != 0 && (o & GMO_UNMARK_HANDLE) != 0) {
            throw refused("MQGET", "MQGMO_MARK_BROWSE_HANDLE with UNMARK-BROWSE-HANDLE");
        } else if (bl < 0) {
            r = 2005;  // MQRC_BUFFER_LENGTH_ERROR
        } else if ((logical || complete || allSegs) && (isBrowse || (o & GMO_UNDER_CURSOR) != 0)) {
            throw refused("MQGET",
                    "MQGMO_LOGICAL_ORDER, COMPLETE-MSG or an ALL-AVAILABLE option with a browse option or the browse cursor");
        } else if (logical && complete) {
            throw refused("MQGET", "MQGMO_LOGICAL_ORDER with MQGMO_COMPLETE_MSG");
        } else if ((logical || (!isBrowse && at.open != 0)) && at.lost) {
            throw refused("MQGET", "MQGMO_LOGICAL_ORDER after a backout moved the handle's group or message position");
        } else if (!isBrowse && at.open != 0 && (logical || at.lo) && sync != at.sync) {
            throw refused("MQGET", "a change of syncpoint option inside a group or segmented message");
        } else if ((o & (GMO_UNDER_CURSOR | GMO_BROWSE_CURSOR)) != 0) {
            int bi = handles.get(h).browse()[0];
            if (bi < 0 || bi >= msgs.size() || msgs.get(bi).q != q || msgs.get(bi).state != AVAIL
                    || elsewhere.get(bi)) {
                r = 2034;  // MQRC_NO_MSG_UNDER_CURSOR
            } else {
                m = msgs.get(bi);
                mIdx = bi;
            }
        } else {
            int afterIdx = (o & GMO_BROWSE_NEXT) != 0 ? handles.get(h).browse()[0] : -1;
            for (int i = 0; i < msgs.size(); i++) {
                Msg x = msgs.get(i);
                if (x.q != q || x.state != AVAIL || elsewhere.get(i)) {
                    continue;
                }
                if ((o & GMO_UNMARKED) != 0
                        && ((x.marks >> h & 1) != 0 || ((handles.get(h).opts() & OO_CO_OP) != 0 && x.coop))) {
                    continue;
                }
                // inside a group or logical message the next one is fixed: MatchOptions cannot change it (IBM)
                boolean fixed = logical && at.open != 0;
                if (!fixed && !matches(x, md, matchOpts)) {
                    continue;
                }
                if (logical && !nextInOrder(x, at)) {
                    continue;
                }
                if (complete && (flagsOf(x) & MQMF_SEGMENT_BITS) != 0  // only a whole logical message (IBM)
                        && (mdInt(x.ext, 28) != 0 || segments(i, elsewhere).isEmpty())) {
                    continue;
                }
                if (!fixed && allMsgs && (flagsOf(x) & MQMF_GROUP_BITS) != 0 && !groupComplete(i, elsewhere)) {
                    continue;
                }
                if (!fixed && allSegs && (flagsOf(x) & MQMF_SEGMENT_BITS) != 0 && !messageComplete(i, elsewhere)) {
                    continue;
                }
                if (afterIdx >= 0 && !before(msgs.get(afterIdx), x)) {
                    continue;
                }
                if (m == null || before(x, m)) {
                    m = x;
                    mIdx = i;
                }
            }
            if (m == null) {
                if ((o & GMO_WAIT) != 0 && be32(gmo, 12) == -1 && !delivery) {  // a consumer just is not called
                    throw refused("MQGET", "MQWI_UNLIMITED on a queue no producer fills (W2)");
                }
                if ((o & GMO_WAIT) != 0 && be32(gmo, 12) < -1) {
                    throw refused("MQGET", "a negative WaitInterval (MQRC_WAIT_INTERVAL_ERROR)");
                }
                r = 2033;  // MQRC_NO_MSG_AVAILABLE: no other producer during the task, so a wait ends empty (W2)
                if ((o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT)) != 0) {
                    handles.get(h).lock()[0] = -1;
                }
            } else if (logical && at.open != 0 && !matches(m, md, matchOpts)) {
                throw refused("MQGET",
                        "MatchOptions that the next message of the group or segmented message does not match");
            }
        }
        int copied = 0;
        int total = 0;
        if (m != null) {
            if ((o & GMO_CONVERT) != 0) {  // MQGMO_CONVERT: a no-op where the message already is as asked (W7)
                int want = be32(md, 28);
                if ((want != 0 ? want : qmgrCcsid) != mdInt(m.md, 28) || be32(md, 24) != mdInt(m.md, 24)) {
                    throw refused("MQGET", "MQGMO_CONVERT to another CCSID or encoding");
                }
            }
            int flags = mdInt(m.ext, 32);
            boolean whole = complete && (flags & MQMF_SEGMENT_BITS) != 0;
            List<Integer> parts = whole ? segments(mIdx, elsewhere) : List.of(mIdx);
            if (whole) {
                if (mdInt(m.md, 44) == 1 && !sync) {
                    throw refused("MQGET", "MQGMO_COMPLETE_MSG of a persistent segmented message outside a unit of work");
                }
                flags &= ~MQMF_SEGMENT_BITS;  // the logical message is not a segment (W16)
            }
            for (int i : parts) {
                total += msgs.get(i).data.length;
            }
            copied = Math.min(total, bl);
            System.arraycopy(m.md, 0, md.b(), md.at(), MDLEN);
            if (mdv == 2) {  // the version-2 fields the message was sent with
                put32(md, 4, 2);
                System.arraycopy(m.ext, 0, md.b(), md.at() + 324, 36);
                put32(md, 356, flags);
                put32(md, 360, whole ? -1 : mdInt(m.ext, 36));
            }
            int done = 0;
            for (int i : parts) {
                int n = Math.min(msgs.get(i).data.length, copied - done);
                System.arraycopy(msgs.get(i).data, 0, buffer.b(), buffer.at() + done, n);
                done += n;
            }
            put32(datalen, 0, total);
            pad(gmo, 24, qnames.get(q), 48);  // ResolvedQName
            if (gmov == 2) {  // GroupStatus, SegmentStatus, Segmentation (W16)
                gmo.b()[gmo.at() + 76] = (byte) ((flags & MQMF_LAST_MSG_IN_GROUP) != 0 ? 'L'
                        : (flags & MQMF_MSG_IN_GROUP) != 0 ? 'G' : ' ');
                gmo.b()[gmo.at() + 77] = (byte) ((flags & MQMF_LAST_SEGMENT) != 0 ? 'L'
                        : (flags & MQMF_SEGMENT) != 0 ? 'S' : ' ');
                gmo.b()[gmo.at() + 78] = (byte) ((flags & MQMF_SEGMENTATION_ALLOWED) != 0 ? 'A' : ' ');
            }
            if (total > bl && (o & GMO_TRUNC) == 0) {
                r = 2080;  // MQRC_TRUNCATED_MSG_FAILED: the message stays on the queue
            } else {
                r = total > bl ? 2079 : 0;  // MQRC_TRUNCATED_MSG_ACCEPTED
                // IBM: a get without the option that follows a logical-order get inside a group or segmented message
                // succeeds with a warning, an incomplete message reported over an incomplete group (W16)
                boolean mixed = !isBrowse && !logical && at.open != 0 && at.lo;
                if (mixed && r != 0) {
                    throw refused("MQGET", "a truncated message on a get that leaves logical order inside a group");
                }
                if (mixed) {
                    r = at.open == 2 ? 2242 : 2241;
                }
                if (isBrowse) {  // IBM: a truncation-failed browse moves no cursor and takes no lock
                    if ((o & GMO_MARK_CO_OP) != 0 && m.coop && (o & GMO_UNMARKED) == 0) {
                        throw refused("MQGET", "MQGMO_MARK_BROWSE_CO_OP of a message already marked "
                                + "(MQRC_MSG_MARKED_BROWSE_CO_OP)");
                    }
                    handles.get(h).browse()[0] = mIdx;
                    handles.get(h).lock()[0] = (o & GMO_LOCK) != 0 ? mIdx : -1;
                    if ((o & GMO_MARK_HANDLE) != 0) {
                        m.marks |= 1L << h;
                    }
                    if ((o & GMO_UNMARK_HANDLE) != 0) {
                        m.marks &= ~(1L << h);
                    }
                    if ((o & GMO_MARK_CO_OP) != 0) {
                        m.coop = true;
                    }
                    if ((o & GMO_UNMARK_CO_OP) != 0) {
                        m.coop = false;
                    }
                } else {
                    // on z/OS a get with neither SYNCPOINT option is in the unit of work (IBM MQGMO_SYNCPOINT)
                    for (int i : parts) {
                        Msg p = msgs.get(i);
                        p.state = sync ? GET_PENDING : GONE;
                        p.marks = 0;  // a non-browse get ends the marks, even if backed out (IBM)
                        p.coop = false;
                        if (handles.get(h).lock()[0] == i) {
                            handles.get(h).lock()[0] = -1;  // the cursor stays where it is (IBM)
                        }
                    }
                    // IBM: every successful removing get saves its message's group and segment position, in logical
                    // order or not, and a later MQGMO_LOGICAL_ORDER get continues from it
                    int open = (flags & MQMF_GROUP_BITS) != 0 ? ((flags & MQMF_LAST_MSG_IN_GROUP) != 0 ? 0 : 1)
                            : (flags & MQMF_SEGMENT_BITS) != 0 && (flags & MQMF_LAST_SEGMENT) == 0 ? 2 : 0;
                    if (sync && at.back == null && (logical || at.open != 0 || open != 0)) {
                        at.back = at.copy();
                    }
                    at.open = open;
                    at.lo = logical;
                    at.gid = Arrays.copyOf(m.ext, 24);
                    at.seq = mdInt(m.ext, 24);
                    at.off = mdInt(m.ext, 28) + m.data.length;
                    at.sync = sync;
                    if (!logical) {
                        at.lost = false;
                    }
                }
            }
        }
        return new int[] {r, m != null ? total : -1, copied};
    }

    /** the put both MQPUT and MQPUT1 make: the reason code, the message stored */
    /** MQPMO_LOGICAL_ORDER (W16): refuse what is not modelled; the reason an out-of-order put fails with, or 0.
     *  `ord` is the handle's, null for MQPUT1. The twin of ggmq.c's order_check(). */
    // [rule RT-MQ-LOGICAL-ORDER]
    private static int orderCheck(String call, Order ord, boolean managed, int mdv, int flags, int per, boolean sync) {
        if (!managed) {
            if (ord != null && ord.used && (flags != 0 || ord.open != 0)) {
                throw refused(call, "a grouped, segmented or interrupting put without MQPMO_LOGICAL_ORDER on a handle "
                        + "that used it");
            }
            return 0;
        }
        if (ord == null) {
            throw refused(call, "MQPMO_LOGICAL_ORDER, which is not valid on MQPUT1");
        }
        if (mdv != 2) {
            throw refused(call, "MQPMO_LOGICAL_ORDER with a version-1 MQMD (MQRC_WRONG_MD_VERSION)");
        }
        if (ord.plain) {
            throw refused(call, "MQPMO_LOGICAL_ORDER on a handle that put flagged messages without it");
        }
        if ((flags & MQMF_SEGMENTATION_ALLOWED) != 0) {
            throw refused(call, "MQMF_SEGMENTATION_ALLOWED under MQPMO_LOGICAL_ORDER");
        }
        if ((flags & MQMF_GROUP_BITS) != 0 && (flags & MQMF_SEGMENT_BITS) != 0) {
            throw refused(call, "a segmented message inside a group under MQPMO_LOGICAL_ORDER");
        }
        if (ord.open == 0) {
            return 0;
        }
        if (flags == 0) {
            return ord.open == 1 ? 2241 : 2242;  // MQRC_INCOMPLETE_GROUP, MQRC_INCOMPLETE_MSG
        }
        if (((flags & MQMF_GROUP_BITS) != 0 ? 1 : 2) != ord.open) {
            throw refused(call, "a change between group members and segments before the last one");
        }
        if (per != ord.per) {
            throw refused(call, "a change of Persistence inside a group or segmented message");
        }
        if (sync != ord.sync) {
            throw refused(call, "a change of syncpoint option inside a group or segmented message");
        }
        return 0;
    }

    private int put(String call, int q, Ref md, Ref pmo, Ref buflen, Ref buffer, Order ord) {
        boolean managed = bytesAre(pmo, 0, "PMO ") && (be32(pmo, 8) & PMO_LOGICAL_ORDER) != 0;
        int mdv = checkMd(call, md, managed);
        if (!bytesAre(pmo, 0, "PMO ")) {
            throw refused(call, "an MQPMO whose StrucId is not 'PMO ' (MQRC_PMO_ERROR)");
        }
        int pmov = be32(pmo, 4);
        if (pmov != 1 && pmov != 2) {
            throw refused(call, "an MQPMO other than version 1 or 2");
        }
        if (pmov == 2 && be32(pmo, 128) != 0) {
            throw refused(call, "an MQPMO version-2 distribution list (RecsPresent != 0)");
        }
        int o = be32(pmo, 8);
        int bl = be32(buflen, 0);
        if ((o & ~PMO_MODELLED) != 0) {
            throw refused(call, "an option other than SYNCPOINT, NO-SYNCPOINT, DEFAULT-CONTEXT, NEW-MSG-ID, "
                    + "NEW-CORREL-ID, NO-CONTEXT, FAIL-IF-QUIESCING, LOGICAL-ORDER");
        }
        if ((o & PMO_SYNC) != 0 && (o & PMO_NOSYNC) != 0) {
            return 2046;
        }
        if ((o & PMO_DEFAULT) != 0 && (o & PMO_NOCONTEXT) != 0) {
            return 2046;
        }
        if (bl < 0) {
            return 2005;
        }
        if ((be32(md, 8) & ~MQRO_PASS_IDS) != 0) {  // W20: MQRO_PASS_* act on a reply or report only
            throw refused(call, "Report options (MQRO_*)");
        }
        int pri = be32(md, 40);
        int per = be32(md, 44);
        if (pri < -1 || pri > 9) {
            throw refused(call, "a Priority outside -1..9 (MQRC_PRIORITY_ERROR)");
        }
        if (per < 0 || per > 2) {
            throw refused(call, "a Persistence other than 0, 1, 2 (MQRC_PERSISTENCE_ERROR)");
        }
        int flags = mdv == 2 ? be32(md, 356) : 0;  // a version-1 MQMD: the fields are ignored (IBM)
        int eff = per == 2 ? qdefaults.get(q)[1] : per;
        if (kind(q) == Q_TEMP && eff == 1) {
            throw refused(call, "a persistent message on a temporary dynamic queue");
        }
        boolean sync = (o & PMO_NOSYNC) == 0;
        int out = orderCheck(call, ord, managed, mdv, flags, eff, sync);
        if (out != 0) {
            return out;  // nothing put, the MQMD and the handle's group or message as they were (IBM)
        }
        if ((o & PMO_NEW_MSG_ID) != 0 || zero(md, 48, 24)) {  // MQMI_NONE / NEW_MSG_ID: unique MsgId (W4, W13)
            byte[] id = String.format("GGMQ%020d", ++msgidc).getBytes(StandardCharsets.US_ASCII);
            System.arraycopy(id, 0, md.b(), md.at() + 48, 24);
        }
        if ((o & PMO_NEW_CORREL_ID) != 0) {
            byte[] id = String.format("GGCI%020d", ++msgidc).getBytes(StandardCharsets.US_ASCII);
            System.arraycopy(id, 0, md.b(), md.at() + 72, 24);
        }
        if ((o & PMO_NOCONTEXT) != 0) {  // IBM MQPMO_NO_CONTEXT: both kinds of context are blank
            fill(md, 196, 12, ' ');
            fill(md, 208, 32, 0);
            fill(md, 240, 32, ' ');
            put32(md, 272, 0);  // MQAT_NO_CONTEXT
            fill(md, 276, 28 + 8 + 8 + 4, ' ');
        } else {  // MQPMO_DEFAULT_CONTEXT (also when no context option is given) -- returned in the MQMD (W8)
            fill(md, 196, 12, ' ');  // UserIdentifier: the placeholder, W8
            fill(md, 208, 32, 0);  // AccountingToken: the placeholder, W8
            fill(md, 240, 32, ' ');  // ApplIdentityData: blank
            put32(md, 272, batchMode ? 2 : 1);  // PutApplType MQAT_MVS (batch) or MQAT_CICS
            fill(md, 276, 28, ' ');  // PutApplName: the placeholder, W8
            pad(md, 304, putDate, 8);
            pad(md, 312, putTime, 8);
            fill(md, 320, 4, ' ');  // ApplOriginData: blank
        }
        if (bl == 0 && (flags & MQMF_SEGMENT) != 0 && (flags & MQMF_LAST_SEGMENT) == 0) {
            throw refused(call, "a zero-length segment that is not the last (MQRC_SEGMENT_LENGTH_ZERO)");
        }
        if (managed) {  // the queue manager's GroupId, MsgSeqNumber and Offset, returned in the MQMD (W16)
            if (ord.open != 0) {
                System.arraycopy(ord.gid, 0, md.b(), md.at() + 324, 24);
            } else {
                fill(md, 324, 24, 0);
            }
            put32(md, 348, ord.open == 1 ? ord.seq + 1 : 1);
            put32(md, 352, ord.open == 2 ? ord.off : 0);
        }
        if (flags != 0 && zero(md, 324, 24)) {  // MQGI_NONE: a new GroupId, returned to the program
            byte[] id = String.format("GGGR%020d", ++msgidc).getBytes(StandardCharsets.US_ASCII);
            System.arraycopy(id, 0, md.b(), md.at() + 324, 24);
        }
        byte[] stored = Arrays.copyOfRange(md.b(), md.at(), md.at() + MDLEN);
        Ref s = new Ref(stored, 0);
        put32(s, 4, 1);  // stored queue image stays MQMD v1 (324 bytes)
        if (pri == -1) {
            put32(s, 40, qdefaults.get(q)[0]);  // MQPRI_PRIORITY_AS_Q_DEF
        }
        if (per == 2) {
            put32(s, 44, qdefaults.get(q)[1]);  // MQPER_PERSISTENCE_AS_Q_DEF
        }
        if (be32(md, 28) == 0) {
            put32(s, 28, qmgrCcsid);  // MQCCSI_Q_MGR
        }
        put32(s, 96, 0);  // BackoutCount
        Msg m = add(q, stored, bytesAt(buffer, bl),
                (o & PMO_NOSYNC) != 0 ? AVAIL : PUT_PENDING);  // z/OS: in the unit of work by default
        if (flags != 0) {  // the copy sent with the message; the program's MQMD keeps its flags and numbers (IBM)
            Ref e = new Ref(m.ext, 0);
            System.arraycopy(md.b(), md.at() + 324, m.ext, 0, 24);
            if ((flags & (MQMF_MSG_IN_GROUP | MQMF_LAST_MSG_IN_GROUP)) != 0) {
                put32(e, 24, be32(md, 348));
            }
            if ((flags & (MQMF_SEGMENT | MQMF_LAST_SEGMENT)) != 0) {
                put32(e, 28, be32(md, 352));
            }
            if ((flags & MQMF_LAST_MSG_IN_GROUP) != 0) {
                flags |= MQMF_MSG_IN_GROUP;
            }
            if ((flags & MQMF_LAST_SEGMENT) != 0) {
                flags |= MQMF_SEGMENT;
            }
            put32(e, 32, flags);
        }
        if (managed) {
            ord.used = true;
            if ((flags & MQMF_GROUP_BITS) != 0) {
                ord.open = (flags & MQMF_LAST_MSG_IN_GROUP) != 0 ? 0 : 1;
            } else {
                ord.open = (flags & MQMF_SEGMENT_BITS) != 0 && (flags & MQMF_LAST_SEGMENT) == 0 ? 2 : 0;
            }
            System.arraycopy(md.b(), md.at() + 324, ord.gid, 0, 24);
            ord.seq = be32(md, 348);
            ord.off = be32(md, 352) + bl;
            ord.per = eff;
            ord.sync = sync;
        } else if (ord != null && flags != 0) {
            ord.plain = true;
        }
        pad(pmo, 32, qnames.get(q), 48);  // ResolvedQName, ResolvedQMgrName
        pad(pmo, 80, qmgr, 48);
        return 0;
    }

    private void putEvent(String call, String queue, int c, int r, Ref md, Ref pmo, Ref buffer, int bl) {
        sink.event(call, "queue", queue, "cc", c, "rc", r,
                "msgid", c == 2 ? "-" : HEX.formatHex(md.b(), md.at() + 48, md.at() + 72),
                "options", be32(pmo, 8),
                "data", c == 2 ? "" : HEX.formatHex(bytesAt(buffer, Math.max(bl, 0))));
    }

    /** MQPUT (Hconn, Hobj, MsgDesc, PutMsgOpts, BufferLength, Buffer, CompCode, Reason) */
    // [rule RT-MQ-PUT]
    public void mqput(Ref hconn, Ref hobj, Ref md, Ref pmo, Ref buflen, Ref buffer, Ref cc, Ref rc) {
        int fr = hconnReason(hconn, planned("MQPUT"));
        if (fr != 0) {
            int fh = handle(hobj);
            done(cc, rc, fr);
            putEvent("MQPUT", qname(fh >= 0 ? handles.get(fh).q() : -1), comp(fr), fr, md, pmo, buffer, be32(buflen, 0));
            return;
        }
        int h = handle(hobj);
        int q = h >= 0 ? handles.get(h).q() : -1;
        int r;
        if (h < 0) {
            r = 2019;  // MQRC_HOBJ_ERROR
        } else if ((handles.get(h).opts() & OO_OUTPUT) == 0) {
            r = 2039;  // MQRC_NOT_OPEN_FOR_OUTPUT
        } else {
            r = put("MQPUT", q, md, pmo, buflen, buffer, handles.get(h).order());
        }
        int c = r == 2241 || r == 2242 ? 2 : comp(r);  // out of logical order: the put failed (W16)
        put32(cc, 0, c);
        put32(rc, 0, r);
        putEvent("MQPUT", qname(q), c, r, md, pmo, buffer, be32(buflen, 0));
    }

    /** MQPUT1 (Hconn, ObjDesc, MsgDesc, PutMsgOpts, BufferLength, Buffer, CompCode, Reason): open, put, close */
    public void mqput1(Ref hconn, Ref od, Ref md, Ref pmo, Ref buflen, Ref buffer, Ref cc, Ref rc) {
        int fr = hconnReason(hconn, planned("MQPUT1"));
        if (fr != 0 && !PUT1_WARNINGS.contains(fr)) {
            done(cc, rc, fr);
            putEvent("MQPUT1", name48(od, 12), comp(fr), fr, md, pmo, buffer, be32(buflen, 0));
            return;
        }
        String[] name = new String[1];
        int q = resolveOd("MQPUT1", od, name);
        if (q >= 0 && kind(q) == Q_MODEL) {
            throw refused("MQPUT1", "a model queue (IBM: MQPUT1 cannot put to one)");
        }
        int r = q < 0 ? 2085 : put("MQPUT1", q, md, pmo, buflen, buffer, null);
        if (r == 0) {
            r = fr;  // a planned warning: the put was made
        }
        done(cc, rc, r);
        putEvent("MQPUT1", name[0], comp(r), r, md, pmo, buffer, be32(buflen, 0));
    }

    /** MQINQ (Hconn, Hobj, SelectorCount, Selectors, IntAttrCount, IntAttrs, CharAttrLength, CharAttrs, CompCode,
     *  Reason) -- W13. Inquires queue depth and modelled queue / queue-manager attributes. */
    // [rule RT-MQ-INQ]
    public void mqinq(Ref hconn, Ref hobj, Ref selCount, Ref selectors, Ref intCount, Ref intAttrs, Ref charLen,
            Ref charAttrs, Ref cc, Ref rc) {
        int fr = hconnReason(hconn, planned("MQINQ"));
        if (fr != 0) {
            int fh = handle(hobj);
            done(cc, rc, fr);
            sink.event("MQINQ", "queue", qname(fh >= 0 ? handles.get(fh).q() : -1), "cc", comp(fr), "rc", fr);
            return;
        }
        int h = handle(hobj);
        int q = h >= 0 ? handles.get(h).q() : -1;
        int sc = be32(selCount, 0);
        int ic = be32(intCount, 0);
        int cl = be32(charLen, 0);
        int r = 0;
        if (h >= 0 && kind(q) == Q_MANAGED) {
            throw refused("MQINQ", "inquiring on a subscription's managed queue");
        }
        if (h < 0) {
            r = 2019;  // MQRC_HOBJ_ERROR
        } else if ((handles.get(h).opts() & OO_INQUIRE) == 0) {
            r = 2038;  // MQRC_NOT_OPEN_FOR_INQUIRE
        } else if (sc < 0) {
            r = 2065;  // MQRC_SELECTOR_COUNT_ERROR
        } else if (ic < 0) {
            r = 2021;  // MQRC_INT_ATTR_COUNT_ERROR
        } else if (cl < 0) {
            r = 2006;  // MQRC_CHAR_ATTR_LENGTH_ERROR
        } else {
            int ii = 0;
            int ci = 0;
            for (int i = 0; i < sc; i++) {
                int sel = be32(selectors, 4 * i);
                if (sel == 2 || sel == 3 || sel == 5 || sel == 6 || sel == 15 || sel == 20) {
                    int val = 0;
                    if (sel == 15 && qdefaults.get(q)[2] < 0) {
                        throw refused("MQINQ", "MQIA_MAX_Q_DEPTH on a queue whose case states no max_depth "
                                + "(IBM gives no default for an installation's MAXDEPTH)");
                    }
                    if (sel == 2) {
                        val = qmgrCcsid;
                    } else if (sel == 3) {
                        for (Msg x : msgs) {
                            if (x.q == q && x.state == AVAIL) {
                                val++;
                            }
                        }
                    } else if (sel == 5) {
                        val = qdefaults.get(q)[1];
                    } else if (sel == 15) {
                        val = qdefaults.get(q)[2];
                        final int qq = q;
                        if (msgs.stream().filter(x -> x.q == qq && x.state == AVAIL).count() > val) {
                            throw refused("MQINQ", "MQIA_MAX_Q_DEPTH below the queue's current depth (MQPUT does not "
                                    + "enforce MAXDEPTH, MQRC_Q_FULL is not modelled)");
                        }
                    } else if (sel == 6) {
                        val = qdefaults.get(q)[0];
                    } else {
                        val = 1;  // MQQT_LOCAL
                    }
                    if (ii < ic) {
                        put32(intAttrs, 4 * ii, val);
                    } else if (r == 0) {
                        r = 2022;  // MQRC_INT_ATTR_COUNT_TOO_SMALL
                    }
                    ii++;
                } else if (sel == 2016 || sel == 2015) {
                    byte[] tmp = new byte[48];
                    pad(new Ref(tmp, 0), 0, sel == 2016 ? qnames.get(q) : qmgr, 48);
                    int avail = cl - ci;
                    int take = Math.max(0, Math.min(48, avail));
                    if (take > 0) {
                        System.arraycopy(tmp, 0, charAttrs.b(), charAttrs.at() + ci, take);
                    }
                    if (avail < 48 && r == 0) {
                        r = 2008;  // MQRC_CHAR_ATTRS_TOO_SHORT
                    }
                    ci += take;
                } else {
                    throw refused("MQINQ", "an MQINQ selector other than CURRENT_Q_DEPTH, MAX_Q_DEPTH, DEF_PRIORITY, "
                            + "DEF_PERSISTENCE, Q_TYPE, CODED_CHAR_SET_ID, Q_NAME, Q_MGR_NAME");
                }
            }
        }
        done(cc, rc, r);
        sink.event("MQINQ", "queue", qname(q), "cc", comp(r), "rc", r);
    }

    /** MQSET (Hconn, Hobj, SelectorCount, Selectors, IntAttrCount, IntAttrs, CharAttrLength, CharAttrs, CompCode,
     *  Reason) -- W6 (#11412). One shape: the single selector 6 (MQIA_DEF_PRIORITY), which IBM MQ 9.4 "MQSET" Table 1
     *  does not list, so the call fails and sets nothing. INFERRED (owner ruling 2026-12-21): the reason is 2067. */
    // [rule RT-MQ-SET]
    public void mqset(Ref hconn, Ref hobj, Ref selCount, Ref selectors, Ref intCount, Ref intAttrs, Ref charLen,
            Ref charAttrs, Ref cc, Ref rc) {
        int fr = hconnReason(hconn, planned("MQSET"));
        int h = handle(hobj);
        int q = h >= 0 ? handles.get(h).q() : -1;
        int r = fr;
        if (r == 0 && h < 0) {
            r = 2019;  // MQRC_HOBJ_ERROR
        } else if (r == 0 && (handles.get(h).opts() & OO_SET) == 0) {
            r = 2040;  // MQRC_NOT_OPEN_FOR_SET
        } else if (r == 0) {
            if (be32(selCount, 0) != 1 || be32(selectors, 0) != 6 || be32(intCount, 0) < 0 || be32(charLen, 0) < 0) {
                throw refused("MQSET", "an MQSET other than the one selector MQIA_DEF_PRIORITY");
            }
            r = 2067;  // MQRC_SELECTOR_ERROR
        }
        done(cc, rc, r);
        sink.event("MQSET", "queue", qname(q), "cc", comp(r), "rc", r);
    }

    /** MQCB (W17): a handle's callback is registered, suspended, resumed and deregistered; MQCTL delivers to it. */
    // [rule RT-MQ-CALLBACK]
    public void mqcb(Ref hconn, Ref operation, Ref callbackDesc, Ref hobj, Ref md, Ref gmo, Ref cc, Ref rc) {
        int r = hconnReason(hconn, planned("MQCB"));
        int h = handle(hobj);
        int q = h >= 0 ? handles.get(h).q() : -1;
        if (r == 0) {
            int op = be32(operation, 0);
            boolean register = op == 256 || op == (256 | 65536) || op == (256 | 131072);
            if (op == 0 || (op & ~(256 | 512 | 65536 | 131072)) != 0) {
                r = 2488;  // MQRC_OPERATION_ERROR
            } else if (!register && op != 512 && op != 65536 && op != 131072) {
                throw refused("MQCB", "this combination of Operation values");
            } else if (h < 0) {
                r = 2019;  // MQRC_HOBJ_ERROR
            } else if (register) {
                if ((handles.get(h).opts() & (OO_INPUT | OO_BROWSE)) == 0) {
                    r = 2037;  // MQRC_NOT_OPEN_FOR_INPUT
                } else if (!callbackNamedOnce(callbackDesc)) {
                    r = 2486;  // MQRC_CALLBACK_ROUTINE_ERROR
                    callbacks.remove(h);  // IBM: an error while replacing a callback deregisters it
                } else {
                    Callback c = registration(callbackDesc, md, gmo);
                    c.suspended = (op & 65536) != 0;
                    callbacks.put(h, c);
                }
            } else if (!callbacks.containsKey(h)) {
                r = 2448;  // MQRC_CALLBACK_NOT_REGISTERED
            } else if (op == 512) {
                callbacks.remove(h);
            } else {
                callbacks.get(h).suspended = op == 65536;
            }
        }
        done(cc, rc, r);
        sink.event("MQCB", "queue", qname(q), "cc", comp(r), "rc", r);
    }

    /** What a REGISTER keeps. MsgDesc, GetMsgOpts and CallbackArea are copied at the call (assumed). */
    private static Callback registration(Ref d, Ref md, Ref gmo) {
        Callback c = new Callback();
        c.max = be32(d, 152);
        if (c.max < -1) {
            throw refused("MQCB", "a MaxMsgLength below MQCBD_FULL_MSG_LENGTH (MQRC_MAX_MSG_LENGTH_ERROR)");
        }
        System.arraycopy(d.b(), d.at() + 16, c.area, 0, 4);
        if (zero(d, 20, 4)) {
            StringBuilder n = new StringBuilder();
            for (int i = 24; i < 152 && d.b()[d.at() + i] != 0; i++) {
                n.append((char) (d.b()[d.at() + i] & 0xFF));
            }
            c.name = n.toString().stripTrailing();
        }
        if (md.b().length - md.at() >= MDLEN && bytesAre(md, 0, "MD  ")
                && gmo.b().length - gmo.at() >= 72 && bytesAre(gmo, 0, "GMO ")) {
            int mdLen = be32(md, 4) == 2 ? 364 : MDLEN;
            int gmoLen = be32(gmo, 4) == 2 ? 80 : 72;
            c.md = Arrays.copyOfRange(md.b(), md.at(), md.at() + mdLen);
            c.gmo = Arrays.copyOfRange(gmo.b(), gmo.at(), gmo.at() + gmoLen);
        }
        return c;
    }

    /** IBM's MQCBD version 1 message consumer with no options; whether it names exactly one of the two routines. */
    private static boolean callbackNamedOnce(Ref d) {
        if (d.b().length - d.at() < 156 || !bytesAre(d, 0, "CBD ") || be32(d, 4) != 1 || be32(d, 8) != 1
                || be32(d, 12) != 0) {
            throw refused("MQCB", "a CallbackDesc other than a version 1 MQCBD of a message consumer with no options");
        }
        boolean function = !zero(d, 20, 4);
        boolean name = false;
        for (int i = 24; i < 152; i++) {
            byte b = d.b()[d.at() + i];
            name |= b != 0 && b != ' ';
        }
        return function != name;
    }

    /** MQCTL (W17): START and START_WAIT deliver on the caller; STOP, SUSPEND and RESUME. The twin of ggmq.c's. */
    public void mqctl(Ref hconn, Ref operation, Ref controlOpts, Ref cc, Ref rc) {
        int r = hconnReason(hconn, planned("MQCTL"));
        if (r == 0) {
            int op = be32(operation, 0);
            if (op == 1 || op == 2) {
                if (inConsumer) {
                    throw refused("MQCTL", "a start from inside a consumer (MQRC_ENVIRONMENT_ERROR)");
                }
                if (op == 1 && !batchMode) {
                    throw refused("MQCTL", "MQOP_START under CICS");
                }
                if (started != 0) {
                    throw refused("MQCTL", "a start of a connection that is already started");
                }
                if (!anyActive()) {
                    r = 2488;  // MQRC_OPERATION_ERROR: no registered, unsuspended consumer (W17)
                } else {
                    started = op;
                    deliver(hconn);
                }
            } else if (op == 4) {
                if (inConsumer) {
                    ask = 1;
                } else {
                    started = 0;
                    held = false;
                }
            } else if (op == 65536 || op == 131072) {
                r = callbacks.isEmpty() ? 2448 : 0;
                if (r == 0 && inConsumer) {
                    // a STOP already asked for outranks a suspension, and RESUME cancels only a suspension
                    ask = op == 65536 ? (ask == 1 ? 1 : 2) : (ask == 2 ? 0 : ask);
                } else if (r == 0 && started != 0) {
                    boolean resumed = op == 131072 && held;
                    held = op == 65536;
                    if (resumed) {
                        deliver(hconn);
                    }
                }
            } else {
                r = 2488;
            }
        }
        done(cc, rc, r);
        sink.event("MQCTL", "queue", "", "cc", comp(r), "rc", r);
    }

    private boolean anyActive() {
        return callbacks.values().stream().anyMatch(c -> !c.suspended);
    }

    /** Deliver on the caller, one message a turn, until a consumer stops or suspends the connection, no consumer is
     *  left active, or (MQOP_START) there is nothing to deliver. Nothing else fills a queue meanwhile (W2), so a
     *  MQOP_START_WAIT with nothing left to call stops the run by name. */
    // [rule RT-MQ-CALLBACK]
    private void deliver(Ref hconn) {
        int turns = 0;
        ask = 0;
        while (true) {
            if (!anyActive()) {
                if (started == 2) {
                    started = 0;  // IBM: an implicit MQOP_STOP
                }
                return;
            }
            List<Integer> turn = new ArrayList<>(callbacks.tailMap(lastServed, false).keySet());
            turn.addAll(callbacks.headMap(lastServed, true).keySet());
            int removed = -1;  // -1: no consumer was called
            for (int h : turn) {
                removed = serve(hconn, h);
                if (removed >= 0) {
                    lastServed = h;
                    break;
                }
            }
            if (removed < 0) {
                if (started == 2) {
                    throw refused("MQCTL", "a MQOP_START_WAIT nothing can end (no producer fills the queues, W2)");
                }
                return;
            }
            if (ask == 1) {
                started = 0;
                return;
            }
            if (ask == 2) {
                held = true;
                return;
            }
            if (++turns > 10000) {
                throw refused("MQCTL", "a delivery of more than 10000 turns that does not end");
            }
        }
    }

    /** One turn for handle `h`: -1 when its consumer is not called, 1 when it is given a message that left the queue,
     *  else 0. */
    private int serve(Ref hconn, int h) {
        Callback c = callbacks.get(h);
        if (c.suspended) {
            return -1;
        }
        MessageConsumer fn = routines.get(c.name);
        if (fn == null) {
            throw refused("MQCTL", "delivering messages to a callback named by pointer or by an unknown name");
        }
        if (c.md == null) {
            throw refused("MQCTL", "delivering to a callback registered without an MQMD and an MQGMO");
        }
        Ref md = new Ref(c.md.clone(), 0);
        Ref gmo = new Ref(c.gmo.clone(), 0);
        int o = be32(gmo, 8);
        int wait = (o & GMO_WAIT) != 0 ? be32(gmo, 12) : -1;  // NO_WAIT is never told of an empty queue, as unlimited
        if (started == 1 && wait > 0) {
            throw refused("MQCTL", "a finite WaitInterval under MQOP_START");
        }
        int size = c.max;
        if (size < 0) {
            size = 0;
            for (Msg x : msgs) {
                size += x.q == handles.get(h).q() ? x.data.length : 0;
            }
        }
        Ref buffer = new Ref(new byte[size], 0);
        int[] got = take(h, md, gmo, size, buffer, new Ref(new byte[4], 0), true);
        int r = got[0];
        int total = got[1];
        if (r == 2033) {
            if (wait < 0 || (wait == 0 && c.told)) {
                return -1;
            }
            c.told = true;
        } else if (total < 0 || (r != 0 && r != 2079 && r != 2080)) {
            throw refused("MQCTL", "a delivery whose get answers reason " + r);
        } else {
            c.told = false;
        }
        boolean gone = total >= 0 && r != 2080 && (o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT | GMO_BROWSE_CURSOR)) == 0;
        Ref context = new Ref(new byte[48], 0);  // MQCBC version 1
        System.arraycopy(new byte[] {'C', 'B', 'C', ' '}, 0, context.b(), 0, 4);
        put32(context, 4, 1);
        put32(context, 8, gone ? 6 : 7);  // MQCBCT_MSG_REMOVED, MQCBCT_MSG_NOT_REMOVED
        put32(context, 12, h + 1);
        System.arraycopy(c.area, 0, context.b(), 16, 4);
        put32(context, 24, comp(r));
        put32(context, 28, r);
        put32(context, 36, Math.max(total, 0));
        put32(context, 40, c.max < 0 ? got[2] : c.max);
        getEvent("MQDELIVER", gmo, "queue", qname(handles.get(h).q()), "cc", comp(r), "rc", r, "len", total,
                "options", be32(gmo, 8), "data", HEX.formatHex(buffer.b(), 0, got[2]));
        Ref conn = new Ref(Arrays.copyOfRange(hconn.b(), hconn.at(), hconn.at() + 4), 0);
        inConsumer = true;
        try {
            fn.deliver(conn, md, gmo, total < 0 ? new Ref(new byte[0], 0) : buffer, context);
        } finally {
            inConsumer = false;
        }
        System.arraycopy(context.b(), 16, c.area, 0, 4);
        return gone ? 1 : 0;
    }

    /** MQSTAT (W6): MQSTAT_TYPE_ASYNC_ERROR on a version 1 MQSTS. It reports asynchronous puts, which are refused
     *  (MQPMO_ASYNC_RESPONSE), so CompCode, Reason and the three counts are zero; the other fields are left alone
     *  (assumed). */
    // [rule RT-MQ-STAT]
    public void mqstat(Ref hconn, Ref type, Ref sts, Ref cc, Ref rc) {
        int r = hconnReason(hconn, planned("MQSTAT"));
        if (r == 0) {
            if (be32(type, 0) != 0) {
                throw refused("MQSTAT", "a Type other than MQSTAT_TYPE_ASYNC_ERROR");
            }
            if (!bytesAre(sts, 0, "STAT")) {
                throw refused("MQSTAT", "an MQSTS whose StrucId is not 'STAT'");
            }
            if (be32(sts, 4) != 1) {
                throw refused("MQSTAT", "an MQSTS version other than 1");
            }
            for (int off = 8; off <= 24; off += 4) {
                put32(sts, off, 0);
            }
        }
        done(cc, rc, r);
        sink.event("MQSTAT", "queue", "", "cc", comp(r), "rc", r);
    }

    /** MQCRTMH (Hconn, CrtMsgHOpts, Hmsg, CompCode, Reason) -- W6 (#11407). Only the call that must fail: an MQCMHO whose
     *  StrucId is not 'CMHO' is MQRC_CMHO_ERROR and Hmsg is left alone. A 'CMHO' structure stops the run by name: no
     *  message handle is created. */
    // [rule RT-MQ-HANDLE]
    public void mqcrtmh(Ref hconn, Ref createOpts, Ref hmsg, Ref cc, Ref rc) {
        int r = hconnReason(hconn, planned("MQCRTMH"));
        if (r == 0) {
            if (bytesAre(createOpts, 0, "CMHO")) {
                throw refused("MQCRTMH", "creating a message handle");
            }
            r = 2461;  // MQRC_CMHO_ERROR
        }
        done(cc, rc, r);
        sink.event("MQCRTMH", "queue", "", "cc", comp(r), "rc", r);
    }

    /** The other message-handle verbs -- W6 (#11407): no handle exists, so a run that reaches one stops by name. */
    // [rule RT-MQ-HANDLE]
    public void messageHandle(String verb) {
        throw refused(verb, "message handles and properties");
    }
}
