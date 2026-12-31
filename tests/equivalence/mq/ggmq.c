/*
 * ggmq.c -- a model of the IBM MQ calls a COBOL program makes (MQI: MQOPEN, MQGET, MQPUT, MQPUT1, MQCLOSE, plus
 * MQCONN / MQDISC of W10 and batch MQCONN / MQDISC / MQCMIT / MQBACK of W11), for
 * the equivalence harness (#4892, register W1-W11). GnuCOBOL has no queue manager; a program that CALLs "MQGET" runs
 * against this instead, and a port is proven against what this returns. The twin of det/cobolrt/mq/QueueManager.java:
 * the two are kept to the same rules, and tests/cobol_mainframe/test_det_mq.py runs one table of calls through both.
 *
 * The queue manager's state is a stated fact of the case ($GGCICS_DIR/mq.cfg, written by tests/tools/equivalence_mq.py):
 *   QMGR <name> <ccsid>                      the queue manager the task is connected to (CICS: the region's)
 *   MODE BATCH | CICS                        optional; default CICS (W10), BATCH enables batch Hconn and UOW (W11)
 *   CONNECTED                                optional, after MODE BATCH: the task starts connected, Hconn 1 (a callback
 *                                            consumer is entered on the connection its registrar made; #11412, W9)
 *   Q <name> <defpriority> <defpersistence> [<maxdepth>]  each queue it holds (a local queue; any other name is unknown);
 *                                            maxdepth is the case's stated MQIA_MAX_Q_DEPTH (W13), absent when unstated
 *   M <name> <MQMD hex> <data hex | -> [<40-byte hex>]  each message on a queue at the task's start, in delivery order;
 *                                            a grouped or segmented one states its version-2 MQMD fields (W16)
 * IBM is the reference (IBM MQ documentation, "MQI calls" and the reason codes cited per check); what IBM leaves to the
 * installation or the moment is a register assumption, and every call, option or structure version not modelled stops
 * the run by name (exit 98, "... not modelled"), never guessed.
 *
 * The unit of work is the CICS task's (W5): a get or put under syncpoint is committed by SYNCPOINT and at the task's
 * normal end, and backed out by SYNCPOINT ROLLBACK or an abend that ends the task (ggcics.c's uow_end calls
 * ggmq_uow_end). Each call is an event in the task's stream (ggcics_event) and the queues the task leaves are
 * $GGCICS_OUT/mq.out.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void ggcics_event(const char *line, const char *data, int len); /* ggcics.c */

#define EXTLEN 40
#define MDLEN 324  /* MQMD_LENGTH_1 */
#define MAXQ 64
#define MAXH 64

enum { AVAIL, PUT_PENDING, GET_PENDING, GONE };

typedef struct {
    int q, state, len;
    long seq;
    unsigned char md[MDLEN];
    unsigned char *data;
    unsigned long long marks; /* bit h: browse-marked for handle h (W15) */
    int coop;                 /* browse-marked for the cooperating set (W15) */
    unsigned char ext[EXTLEN]; /* the version-2 MQMD fields: GroupId, MsgSeqNumber, Offset, MsgFlags, OriginalLength (W16) */
} msg_t;

static char qnames[MAXQ][49];
static int qprio[MAXQ], qpers[MAXQ], qmaxd[MAXQ], nq = 0; /* qmaxd: stated MAXDEPTH, -1 when the case states none (W13) */
/* a queue's kind: predefined, a model (MODEL mq.cfg line), a temporary dynamic queue MQOPEN made from one, or that
 * queue once deleted; qowner is the handle that made it */
enum { Q_LOCAL, Q_MODEL, Q_TEMP, Q_DELETED, Q_MANAGED };
static int qkind[MAXQ], qowner[MAXQ], ndynamic = 0;
static char qmgr[49] = "";
static int qmgr_ccsid = 37;
static msg_t *msgs = NULL;
static const unsigned char no_ext[EXTLEN] = {[27] = 1, [36] = 0xFF, 0xFF, 0xFF, 0xFF}; /* not grouped, not segmented */
static int nmsgs = 0, cap = 0;
static long seqc = 0, msgidc = 0;
static struct { int q, opts, open, browse, lock; } handles[MAXH]; /* lock: the locked message or -1 (W14) */
/* MQPMO_LOGICAL_ORDER (W16): what a handle's puts have left unterminated (open: 0 none, 1 a group, 2 a segmented
 * logical message), and what the next member or segment continues from; `plain`: it put flags without the option */
static struct { int used, plain, open, seq, off, per, sync; unsigned char gid[24]; } order[MAXH];
/* MQGMO_LOGICAL_ORDER (W16): the group (open 1) or segmented message (open 2) a handle's gets are inside, the member or
 * segment got last; `back` and `moved`: the position before this unit of work moved it, `lost`: a backout restored it */
typedef struct { int open, seq, off, sync, lo; unsigned char gid[24]; } gpos_t;
static gpos_t gpos[MAXH], back[MAXH];
static int moved[MAXH], lost[MAXH];
/* MQCB (W17): one registration per handle. state: 0 none, 1 registered, 2 registered and suspended */
static struct {
    int state, told, gen, has_desc, max;
    char name[129];
    unsigned char md[364], gmo[80], area[4];
} callbacks[MAXH];
/* IBM's MQCB_FUNCTION: a message consumer. buffer is NULL when no message is delivered. */
typedef void (*ggmq_consumer_fn)(unsigned char *hconn, unsigned char *md, unsigned char *gmo, unsigned char *buffer,
                                 unsigned char *context);
static struct { char name[129]; ggmq_consumer_fn fn; } routines[32]; /* the host's consumer routines, by name */
static int nroutines;
static int started;          /* MQCTL (W17): 0 stopped, 1 MQOP_START, 2 MQOP_START_WAIT */
static int held;             /* the started connection is suspended */
static int in_consumer;      /* a consumer routine is running */
static int ask;              /* MQCTL from a consumer, taken on return: 0 none, 1 stop, 2 suspend */
static int last_served = -1; /* the handle served last: consumers take turns (assumed) */
static int generation;

/* Make `fn` the consumer routine an MQCBD names with CallbackName `name`. */
void ggmq_consumer(const char *name, ggmq_consumer_fn fn) {
    snprintf(routines[nroutines].name, sizeof routines[0].name, "%s", name);
    routines[nroutines++].fn = fn;
}
static int nh = 0, loaded = 0;
/* publish/subscribe (W18): the case's retained publications (mq.cfg `T TOPIC MQMD DATA`), and the subscriptions,
 * indexed by their Hsub's place in handles[] (that place stays closed, so every other call answers 2019 for it) */
#define MAXT 16
#define TOPICLEN 256
static struct { char name[TOPICLEN + 1]; unsigned char md[MDLEN]; unsigned char *data; int len; } topics[MAXT];
static int ntopics = 0, nmanaged = 0;
static struct { int open, on_request, hobj; char topic[TOPICLEN + 1]; } subs[MAXH];
/* the calls the case plans to fail (mq.cfg `FAULT VERB NTH REASON`): the nth call of that verb answers the reason, unperformed */
#define MAXF 32
static struct { char verb[16]; int nth, reason; } faults[MAXF];
static int nfaults = 0;
static struct { char verb[16]; int n; } counts[16];
static int ncounts = 0;
static int batch_mode = 0; /* 0 = CICS (W10), 1 = z/OS batch (W11) */
static int connected = 0;  /* CICS: an MQCONN was issued (W10); batch: currently connected (W11) */
static int active_hconn = 0; /* CICS: 0 (MQHC_DEF_HCONN); batch: 1, 2, 3 ... while connected, -1 otherwise */
static int hconn_seq = 0;  /* batch: next deterministic Hconn (extends W4) */

static void refuse(const char *call, const char *what) {
    fprintf(stderr, "%s: %s is not modelled\n", call, what);
    exit(98);
}

static int be32(const unsigned char *p) {
    return (int)((unsigned)p[0] << 24 | (unsigned)p[1] << 16 | (unsigned)p[2] << 8 | (unsigned)p[3]);
}

static void put32(unsigned char *p, int v) {
    p[0] = (unsigned char)((unsigned)v >> 24);
    p[1] = (unsigned char)((unsigned)v >> 16);
    p[2] = (unsigned char)((unsigned)v >> 8);
    p[3] = (unsigned char)v;
}

static int unhex(const char *h, unsigned char *out, int max) {
    int n = 0;
    if (strcmp(h, "-") == 0) return 0;
    for (; h[0] && h[1] && n < max; h += 2) {
        unsigned v;
        if (sscanf(h, "%2x", &v) != 1) break;
        out[n++] = (unsigned char)v;
    }
    return n;
}

static void hex(const unsigned char *p, int n, char *out) {
    static const char d[] = "0123456789ABCDEF";
    for (int i = 0; i < n; i++) {
        out[2 * i] = d[p[i] >> 4];
        out[2 * i + 1] = d[p[i] & 15];
    }
    out[2 * n] = '\0';
}

/* an MQCHAR48 name: trailing blanks and nulls dropped */
static void name48(const unsigned char *p, char *out) {
    int n = 48;
    while (n > 0 && (p[n - 1] == ' ' || p[n - 1] == '\0')) n--;
    memcpy(out, p, (size_t)n);
    out[n] = '\0';
}

static void pad(unsigned char *p, const char *s, int n) {
    int k = (int)strlen(s);
    memset(p, ' ', (size_t)n);
    memcpy(p, s, (size_t)(k < n ? k : n));
}

static int find_q(const char *name) {
    for (int i = 0; i < nq; i++)
        if (qkind[i] != Q_DELETED && strcmp(qnames[i], name) == 0) return i;
    return -1;
}

static msg_t *add_msg(int q, const unsigned char *md, const unsigned char *data, int len, int state) {
    if (nmsgs == cap) {
        cap = cap ? cap * 2 : 16;
        msgs = realloc(msgs, (size_t)cap * sizeof *msgs);
        if (!msgs) refuse("MQ", "a queue manager out of memory");
    }
    msg_t *m = &msgs[nmsgs++];
    m->q = q;
    m->state = state;
    m->len = len;
    m->seq = ++seqc;
    m->marks = 0;
    m->coop = 0;
    memcpy(m->md, md, MDLEN);
    memcpy(m->ext, no_ext, EXTLEN);
    m->data = malloc(len > 0 ? (size_t)len : 1);
    if (len > 0) memcpy(m->data, data, (size_t)len);
    return m;
}

static void dump(void);

static void load(const char *call) {
    char path[4096], line[8192];
    if (loaded) return;
    const char *d = getenv("GGCICS_DIR");
    snprintf(path, sizeof path, "%s/mq.cfg", d ? d : ".");
    FILE *f = fopen(path, "r");
    if (!f) refuse(call, "a queue manager the case does not state (its \"mq\" section)");
    unsigned char md[MDLEN];
    static unsigned char data[65536];
    while (fgets(line, sizeof line, f)) {
        char a[64], b[64], c[1024], e[sizeof line], g[96], t[2 * TOPICLEN + 1];
        int x, y, z, nf;
        if (sscanf(line, "QMGR %48s %d", a, &x) == 2) {
            strcpy(qmgr, a);
            qmgr_ccsid = x;
        } else if (sscanf(line, "MODEL %48s", a) == 1) {
            if ((x = find_q(a)) < 0) refuse(call, "a malformed mq.cfg MODEL line");
            qkind[x] = Q_MODEL;
        } else if (sscanf(line, "MODE %15s", a) == 1) {
            if (strcmp(a, "BATCH") == 0) {
                batch_mode = 1;
                active_hconn = -1;
            } else if (strcmp(a, "CICS") == 0) {
                batch_mode = 0;
                active_hconn = 0;
            } else {
                refuse(call, "a malformed mq.cfg MODE line");
            }
        } else if (strncmp(line, "CONNECTED", 9) == 0) {
            if (!batch_mode) refuse(call, "a CONNECTED mq.cfg line outside MODE BATCH");
            connected = 1;
            active_hconn = hconn_seq = 1;
        } else if ((nf = sscanf(line, "Q %48s %d %d %d", a, &x, &y, &z)) >= 3 && nq < MAXQ) {
            strcpy(qnames[nq], a);
            qprio[nq] = x;
            qpers[nq] = y;
            qmaxd[nq++] = nf == 4 ? z : -1;
        } else if (sscanf(line, "FAULT %15s %d %d", a, &x, &y) == 3 && nfaults < MAXF) {
            strcpy(faults[nfaults].verb, a);
            faults[nfaults].nth = x;
            faults[nfaults++].reason = y;
        } else if (sscanf(line, "T %512s %1000s %8000s", t, c, e) == 3) {
            if (ntopics == MAXT || unhex(c, md, MDLEN) != MDLEN) refuse(call, "a malformed mq.cfg topic line");
            x = unhex(t, (unsigned char *)topics[ntopics].name, TOPICLEN);
            if (x <= 0) refuse(call, "a malformed mq.cfg topic line");
            topics[ntopics].name[x] = '\0';
            memcpy(topics[ntopics].md, md, MDLEN);
            topics[ntopics].len = unhex(e, data, (int)sizeof data);
            topics[ntopics].data = malloc((size_t)topics[ntopics].len + 1);
            memcpy(topics[ntopics].data, data, (size_t)topics[ntopics].len);
            ntopics++;
        } else if ((nf = sscanf(line, "M %48s %1000s %8000s %80s", b, c, e, g)) >= 3) {
            int q = find_q(b);
            if (q < 0 || unhex(c, md, MDLEN) != MDLEN) refuse(call, "a malformed mq.cfg message line");
            msg_t *m = add_msg(q, md, data, unhex(e, data, (int)sizeof data), AVAIL);
            if (nf == 4 && unhex(g, m->ext, EXTLEN) != EXTLEN) refuse(call, "a malformed mq.cfg message line");
        }
    }
    fclose(f);
    loaded = 1;
    atexit(dump);
}

/* the task's normal end commits its unit of work (W5); an abend that ended it was backed out already (uow_end(1)) */
void ggmq_uow_end(int rollback) {
    for (int i = 0; i < nmsgs; i++) {
        msg_t *m = &msgs[i];
        if (m->state == PUT_PENDING) m->state = rollback ? GONE : AVAIL;
        else if (m->state == GET_PENDING) {
            if (rollback) {
                m->state = AVAIL; /* IBM MQMD BackoutCount: "returned by MQGET as part of a unit of work, and backed out" */
                put32(m->md + 96, be32(m->md + 96) + 1);
            } else m->state = GONE;
        }
    }
    for (int h = 0; h < nh; h++) {
        if (rollback && moved[h]) {
            gpos[h] = back[h];
            lost[h] = 1;
        }
        moved[h] = 0;
    }
}

/* delivery order: priority, then first in first out (MSGDLVSQ(PRIORITY), W3) */
static int before(const msg_t *a, const msg_t *b) {
    int pa = be32(a->md + 40), pb = be32(b->md + 40);
    return pa != pb ? pa > pb : a->seq < b->seq;
}

static void dump(void) {
    char path[4096];
    static char hx[2 * 65536 + 1], mdh[2 * (MDLEN + EXTLEN) + 1];
    if (!loaded) return;
    ggmq_uow_end(0);
    const char *d = getenv("GGCICS_OUT");
    snprintf(path, sizeof path, "%s/mq.out", d ? d : ".");
    FILE *f = fopen(path, "w");
    if (!f) return;
    for (int q = 0; q < nq; q++) {
        if (qkind[q] != Q_LOCAL) continue; /* a model holds nothing; a temporary dynamic queue ends with the task */
        fprintf(f, "Q %s\n", qnames[q]);
        int done[4096] = {0};
        for (;;) {
            int best = -1;
            for (int i = 0; i < nmsgs && i < 4096; i++)
                if (!done[i] && msgs[i].q == q && msgs[i].state == AVAIL && (best < 0 || before(&msgs[i], &msgs[best])))
                    best = i;
            if (best < 0) break;
            done[best] = 1;
            hex(msgs[best].md, MDLEN, mdh);
            if (memcmp(msgs[best].ext, no_ext, EXTLEN) != 0) hex(msgs[best].ext, EXTLEN, mdh + 2 * MDLEN); /* W16 */
            hex(msgs[best].data, msgs[best].len, hx);
            fprintf(f, "M %s %s\n", mdh, msgs[best].len ? hx : "-");
        }
    }
    fclose(f);
}

/* Hconn validity (W10 / W11): under CICS the only valid handle is MQHC_DEF_HCONN (0); under batch a live handle
 * returned by MQCONN (1, 2, 3 ...) is required. Any other value is MQRC_HCONN_ERROR (2018, "Connection handle not
 * valid", listed on every call). The call that would answer 2018 still counts as a call of its verb (planned). */
static int hconn_reason(const unsigned char *hconn, int planned_reason) {
    if (!batch_mode) return be32(hconn) != 0 ? 2018 : planned_reason;
    return (!connected || be32(hconn) != active_hconn) ? 2018 : planned_reason;
}

/* one event: the call, the queue it names (as the program named it, or the handle's), CompCode and Reason */
static void ev(const char *verb, const char *queue, int cc, int rc, const char *extra, const unsigned char *data, int len) {
    char line[512];
    snprintf(line, sizeof line, "%s queue=%s cc=%d rc=%d%s", verb, queue, cc, rc, extra);
    ggcics_event(line, (const char *)data, len);
}

/* MQCLOSE's event: the MQCO options the program passed */
static void close_event(const char *queue, int cc, int rc, int options) {
    char extra[24];
    snprintf(extra, sizeof extra, " options=%d", options);
    ev("MQCLOSE", queue, cc, rc, extra, NULL, 0);
}

/* IBM: MQCC_WARNING for truncation, ALREADY_CONNECTED, and MQINQ short-buffer warnings; MQCC_FAILED for every other */
/* the MQPUT1 warnings a case plans: the message is put all the same (W16) */
static int put1_warning(int r) { return r == 2049 || r == 2241 || r == 2242; }

static int comp(int r) { return r == 0 ? 0 : (r == 2079 || r == 2080 || r == 2002 || r == 2008 || r == 2022 || r == 2209 || put1_warning(r)) ? 1 : 2; }

static void done(unsigned char *cc, unsigned char *rc, int r) {
    put32(cc, comp(r));
    put32(rc, r);
}

/* the reason the case plans for this call of `verb` (every call of it counts), or 0; the call is then not performed. The
 * twin of QueueManager.planned. */
static int planned(const char *verb) {
    int i, n = 0;
    for (i = 0; i < ncounts; i++)
        if (!strcmp(counts[i].verb, verb)) break;
    if (i == ncounts) {
        strcpy(counts[ncounts].verb, verb);
        counts[ncounts++].n = 0;
    }
    n = ++counts[i].n;
    if (started && !held && !in_consumer && strcmp(verb, "MQCTL"))
        refuse(verb, "a call from outside a consumer on a started connection (MQRC_HCONN_ASYNC_ACTIVE)");
    for (i = 0; i < nfaults; i++)
        if (!strcmp(faults[i].verb, verb) && faults[i].nth == n) return faults[i].reason;
    return 0;
}

static const char *qname(int q) { return q >= 0 ? qnames[q] : ""; }

static int handle(const unsigned char *hobj) {
    int h = be32(hobj);
    return h >= 1 && h <= nh && handles[h - 1].open ? h - 1 : -1;
}

/* MQOD checks shared by MQOPEN and MQPUT1: version 1 or 2 (no distribution list), queue index or -1 (2085) */
static int resolve_od(const char *call, const unsigned char *od, char *name) {
    char qm[49];
    if (memcmp(od, "OD  ", 4) != 0) refuse(call, "an MQOD whose StrucId is not 'OD  ' (MQRC_OD_ERROR)");
    int v = be32(od + 4);
    if (v != 1 && v != 2) refuse(call, "an MQOD version other than 1 or 2");
    if (v == 2 && be32(od + 168) != 0) refuse(call, "an MQOD version-2 distribution list (RecsPresent != 0)");
    if (be32(od + 8) != 1) refuse(call, "an ObjectType other than MQOT_Q");
    name48(od + 12, name);
    name48(od + 60, qm);
    if (qm[0] && strcmp(qm, qmgr) != 0) refuse(call, "a queue on another queue manager (ObjectQMgrName)");
    return find_q(name);
}

#define OO_INPUT (1 | 2 | 4)
#define OO_BROWSE 8
#define OO_OUTPUT 16
#define OO_INQUIRE 32
#define OO_SET 64
#define OO_SAVE_ALL 128
#define OO_PASS (256 | 512)
#define OO_CO_OP 131072
#define OO_MODELLED (OO_INPUT | OO_BROWSE | OO_OUTPUT | OO_INQUIRE | OO_SET | OO_SAVE_ALL | OO_PASS | OO_CO_OP | 8192)

/* A temporary dynamic queue and its messages, deleted (IBM MQCLOSE: its creator's close deletes it whatever MQCO_*) */
static void delete_dynamic(int q) {
    qkind[q] = Q_DELETED;
    for (int i = 0; i < nmsgs; i++)
        if (msgs[i].q == q) msgs[i].state = GONE;
}

/* IBM MQOPEN of a model queue: a dynamic queue is created with the model's attributes, DynamicQName's trailing '*'
 * replaced to make its name unique (ASSUMED: 16 hex digits of a counter), and ObjectName and ObjectQMgrName are set to
 * the new queue's; DynamicQName is left as it was. Only the 'prefix*' form is modelled, with a prefix of 1-32. */
static int create_dynamic(int model, unsigned char *od, char *name) {
    char dyn[49];
    name48(od + 108, dyn);
    size_t n = strlen(dyn);
    if (n < 2 || n > 33 || dyn[n - 1] != '*' || strchr(dyn, '*') != dyn + n - 1)
        refuse("MQOPEN", "a DynamicQName that is not a prefix of 1-32 characters and '*'");
    dyn[n - 1] = '\0';
    snprintf(name, 49, "%s%016X", dyn, ++ndynamic);
    if (nq == MAXQ || find_q(name) >= 0) refuse("MQOPEN", "a dynamic queue beyond the model's table of queues");
    strcpy(qnames[nq], name);
    qprio[nq] = qprio[model];
    qpers[nq] = qpers[model];
    qmaxd[nq] = qmaxd[model];
    qkind[nq] = Q_TEMP;
    qowner[nq] = nh;
    pad(od + 12, name, 48);
    pad(od + 60, qmgr, 48);
    return nq++;
}

/* MQOPEN (Hconn, ObjDesc, Options, Hobj, CompCode, Reason) */
int MQOPEN(unsigned char *hconn, unsigned char *od, unsigned char *options, unsigned char *hobj, unsigned char *cc,
           unsigned char *rc) {
    char name[49], extra[64];
    load("MQOPEN");
    int o = be32(options), fr = hconn_reason(hconn, planned("MQOPEN"));
    if (fr) {
        name48(od + 12, name);
        done(cc, rc, fr);
        snprintf(extra, sizeof extra, " options=%d hobj=0", o);
        ev("MQOPEN", name, comp(fr), fr, extra, NULL, 0);
        return 0;
    }
    if (o & ~OO_MODELLED) refuse("MQOPEN", "an option other than INPUT-*, BROWSE, OUTPUT, INQUIRE, SET, SAVE-ALL-CONTEXT, PASS-*-CONTEXT, CO-OP, FAIL-IF-QUIESCING");
    int q = resolve_od("MQOPEN", od, name);
    int inputs = !!(o & 1) + !!(o & 2) + !!(o & 4);
    int r = 0;
    /* IBM MQOPEN Options: one MQOO_INPUT_* at most; at least an input, output, browse, inquire or set option;
     * SAVE_ALL_CONTEXT needs an input option, PASS_*_CONTEXT needs MQOO_OUTPUT, CO_OP needs MQOO_BROWSE
     * (MQRC_OPTIONS_ERROR 2046) */
    if (inputs > 1 || (!inputs && !(o & (OO_OUTPUT | OO_BROWSE | OO_INQUIRE | OO_SET))) || ((o & OO_SAVE_ALL) && !inputs)
        || ((o & OO_PASS) && !(o & OO_OUTPUT)) || ((o & OO_CO_OP) && !(o & OO_BROWSE)))
        r = 2046;
    else if (q < 0)
        r = 2085; /* MQRC_UNKNOWN_OBJECT_NAME */
    if (!r && inputs)
        for (int i = 0; i < nh; i++)
            if (handles[i].open && handles[i].q == q && ((handles[i].opts | o) & 4) && (handles[i].opts & OO_INPUT))
                refuse("MQOPEN", "a queue opened for input twice with MQOO_INPUT_EXCLUSIVE (MQRC_OBJECT_IN_USE)");
    if (!r) {
        if (nh == MAXH) refuse("MQOPEN", "more than 64 object handles in a task");
        if (qkind[q] == Q_MODEL) {
            char made[49]; /* the event names the model, as the program did; later calls name the new queue */
            q = create_dynamic(q, od, made);
        }
        handles[nh].q = q;
        handles[nh].opts = o;
        handles[nh].open = 1;
        handles[nh].browse = -1;
        handles[nh].lock = -1;
        memset(&order[nh], 0, sizeof order[nh]);
        memset(&gpos[nh], 0, sizeof gpos[nh]);
        moved[nh] = lost[nh] = 0;
        put32(hobj, ++nh); /* W4: handles are 1, 2, 3 ... in the order opened */
    }
    done(cc, rc, r);
    snprintf(extra, sizeof extra, " options=%d hobj=%d", o, r ? 0 : nh);
    ev("MQOPEN", name, comp(r), r, extra, NULL, 0);
    return 0;
}

/* IBM MQGMO marks (W15): a handle's marks end when it is closed, the cooperating set's when its last handle is */
static void unmark_closed(int h) {
    int q = handles[h].q, members = 0;
    for (int j = 0; j < nh; j++)
        if (handles[j].open && handles[j].q == q && (handles[j].opts & OO_CO_OP)) members++;
    for (int i = 0; i < nmsgs; i++) {
        msgs[i].marks &= ~(1ULL << h);
        if (msgs[i].q == q && !members) msgs[i].coop = 0;
    }
}

/* MQCLOSE (Hconn, Hobj, Options, CompCode, Reason) */
int MQCLOSE(unsigned char *hconn, unsigned char *hobj, unsigned char *options, unsigned char *cc, unsigned char *rc) {
    load("MQCLOSE");
    int fr = hconn_reason(hconn, planned("MQCLOSE"));
    if (fr) {
        int fh = handle(hobj);
        done(cc, rc, fr);
        close_event(qname(fh >= 0 ? handles[fh].q : -1), comp(fr), fr, be32(options));
        return 0;
    }
    int s = be32(hobj);
    if (s >= 1 && s <= nh && subs[s - 1].open) { /* a subscription handle: MQCO_NONE removes a non-durable one (W18) */
        if (be32(options)) refuse("MQCLOSE", "an option other than MQCO_NONE on a subscription");
        subs[s - 1].open = 0;
        put32(hobj, -1);
        done(cc, rc, 0);
        close_event("", 0, 0, be32(options));
        return 0;
    }
    int h = handle(hobj), q = h >= 0 ? handles[h].q : -1, r = h < 0 ? 2019 : 0; /* MQRC_HOBJ_ERROR */
    int o = be32(options), creator = q >= 0 && qkind[q] == Q_TEMP && qowner[q] == h;
    /* MQCO_DELETE (1) and MQCO_DELETE_PURGE (2) only on the handle that made a temporary dynamic queue */
    if (o < 0 || o > 2 || (o && h >= 0 && !creator))
        refuse("MQCLOSE", "an option other than MQCO_NONE, or a delete option on a queue its handle did not create");
    if (h >= 0) {
        /* IBM: MQCC_WARNING, the handle closes; an incomplete message is reported over an incomplete group (W16) */
        if (order[h].open == 2 || (gpos[h].open == 2 && gpos[h].lo)) r = 2242;
        else if (order[h].open || (gpos[h].open && gpos[h].lo)) r = 2241;
        moved[h] = 0;
        handles[h].open = 0;
        callbacks[h].state = 0; /* IBM MQCB: closing the handle deregisters */
        unmark_closed(h);
        put32(hobj, -1); /* MQHO_UNUSABLE_HOBJ */
        if (creator) {
            for (int j = 0; j < nh; j++)
                if (handles[j].open && handles[j].q == q)
                    refuse("MQCLOSE", "a dynamic queue deleted while another handle holds it open");
            delete_dynamic(q);
        }
    }
    done(cc, rc, r);
    close_event(qname(q), comp(r), r, o);
    return 0;
}

/* Publish/subscribe (W18): z/OS batch, a non-durable subscription to a managed queue. */
#define SO_CREATE 2
#define SO_MANAGED 32
#define SO_ON_REQUEST 2048
#define SO_FAIL_IF_QUIESCING 8192
#define SDLEN 312 /* MQSD version 1 */

/* the MQCHARV at `p` holds no string */
static int no_charv(const unsigned char *p) { return !be32(p) && !be32(p + 12); }

/* MQSD ObjectString, by VSOffset from the start of the MQSD and VSLength (or -1, null terminated) */
static void topic_string(const unsigned char *sd, char *out) {
    int off = be32(sd + 120), len = be32(sd + 128), n = 0;
    if (be32(sd + 116) || be32(sd + 132) || off <= 0 || off > 65536 || len == 0 || len < -1 || len > TOPICLEN)
        refuse("MQSUB", "an ObjectString other than VSOffset and a VSLength of 1-256 in the default CCSID");
    const unsigned char *p = sd + off;
    for (; len < 0 ? p[n] != 0 : n < len; n++) {
        if (n == TOPICLEN || p[n] < 0x20 || p[n] > 0x7E || strchr("#+*?", p[n]))
            refuse("MQSUB", "a topic string with a wildcard or a non-printable character, or over 256 long");
        out[n] = (char)p[n];
    }
    out[n] = '\0';
    /* trailing blanks are part of the topic (W18, assumed) */
    if ((int)strspn(out, " ") == n) refuse("MQSUB", "an empty or all blank topic string");
}

/* a topic as an event names it, for both models: trailing blanks dropped, any other blank shown as ~ */
static const char *topic_label(const char *topic) {
    static char out[TOPICLEN + 1];
    size_t n = strlen(topic);
    while (n && topic[n - 1] == ' ') n--;
    for (size_t i = 0; i < n; i++) out[i] = topic[i] == ' ' ? '~' : topic[i];
    out[n] = '\0';
    return out;
}

/* the topic's retained publication, if the case states one, put on the subscription's managed queue */
static int send_retained(const char *topic, int q) {
    for (int i = 0; i < ntopics; i++)
        if (strcmp(topics[i].name, topic) == 0) {
            add_msg(q, topics[i].md, topics[i].data, topics[i].len, AVAIL);
            return 1;
        }
    return 0;
}

/* MQSUB (Hconn, SubDesc, Hobj, Hsub, CompCode, Reason) */
int MQSUB(unsigned char *hconn, unsigned char *sd, unsigned char *hobj, unsigned char *hsub, unsigned char *cc,
          unsigned char *rc) {
    char topic[TOPICLEN + 1], extra[64];
    load("MQSUB");
    if (!batch_mode) refuse("MQSUB", "a subscription under CICS");
    int fr = hconn_reason(hconn, planned("MQSUB"));
    int o = be32(sd + 8);
    if (fr) {
        done(cc, rc, fr);
        snprintf(extra, sizeof extra, " options=%d hobj=0", o);
        ev("MQSUB", "", comp(fr), fr, extra, NULL, 0);
        return 0;
    }
    if (memcmp(sd, "SD  ", 4) != 0 || be32(sd + 4) != 1) refuse("MQSUB", "an MQSD other than version 1");
    if ((o & ~(SO_ON_REQUEST | SO_FAIL_IF_QUIESCING)) != (SO_CREATE | SO_MANAGED))
        refuse("MQSUB", "options other than CREATE and MANAGED, with PUBLICATIONS-ON-REQUEST or FAIL-IF-QUIESCING");
    if ((sd[12] != ' ' && sd[12] != 0) || be32(sd + 112) != -1 || !no_charv(sd + 136) || !no_charv(sd + 156)
        || be32(sd + 200) != -3 || !no_charv(sd + 268) || be32(sd + 288) != 1 || !no_charv(sd + 292)
        || be32(sd + 300))
        refuse("MQSUB", "an ObjectName, SubName, SubUserData, SelectionString or ResObjectString, or a SubExpiry, "
                        "PubPriority or SubLevel other than the default");
    topic_string(sd, topic);
    if (nh + 2 > MAXH || nq == MAXQ) refuse("MQSUB", "a subscription beyond the model's tables");
    int q = nq++;
    snprintf(qnames[q], sizeof qnames[q], "SYSTEM.MANAGED.NDURABLE.%016X", ++nmanaged);
    qkind[q] = Q_MANAGED;
    for (int k = 0; k < 2; k++, nh++) { /* Hobj, then Hsub (the numbering is assumed) */
        handles[nh].q = q;
        handles[nh].opts = k ? 0 : 2 | OO_BROWSE; /* MQOO_INPUT_SHARED and BROWSE */
        handles[nh].open = !k;
        handles[nh].browse = handles[nh].lock = -1;
        memset(&order[nh], 0, sizeof order[nh]);
        memset(&gpos[nh], 0, sizeof gpos[nh]);
        moved[nh] = lost[nh] = 0;
    }
    subs[nh - 1].open = 1;
    subs[nh - 1].on_request = !!(o & SO_ON_REQUEST);
    subs[nh - 1].hobj = nh - 2;
    strcpy(subs[nh - 1].topic, topic);
    if (!(o & SO_ON_REQUEST)) send_retained(topic, q);
    put32(hobj, nh - 1);
    put32(hsub, nh);
    done(cc, rc, 0);
    snprintf(extra, sizeof extra, " options=%d hobj=%d", o, nh - 1);
    ev("MQSUB", topic_label(topic), 0, 0, extra, NULL, 0);
    return 0;
}

/* the open subscription `hsub` names, or -1 */
static int subscription(const unsigned char *hsub) {
    int h = be32(hsub);
    return h >= 1 && h <= nh && subs[h - 1].open ? h - 1 : -1;
}

/* MQSUBRQ (Hconn, Hsub, Action, SubRqOpts, CompCode, Reason) */
int MQSUBRQ(unsigned char *hconn, unsigned char *hsub, unsigned char *action, unsigned char *sro, unsigned char *cc,
            unsigned char *rc) {
    load("MQSUBRQ");
    if (!batch_mode) refuse("MQSUBRQ", "a subscription under CICS");
    int fr = hconn_reason(hconn, planned("MQSUBRQ"));
    if (fr) {
        done(cc, rc, fr);
        ev("MQSUBRQ", "", comp(fr), fr, "", NULL, 0);
        return 0;
    }
    int s = subscription(hsub);
    if (s < 0) refuse("MQSUBRQ", "an Hsub that is not an open subscription");
    if (!subs[s].on_request) refuse("MQSUBRQ", "a subscription without MQSO_PUBLICATIONS_ON_REQUEST");
    if (be32(action) != 1) refuse("MQSUBRQ", "an Action other than MQSR_ACTION_PUBLICATION");
    if (memcmp(sro, "SRO ", 4) != 0 || be32(sro + 4) != 1 || be32(sro + 8))
        refuse("MQSUBRQ", "an MQSRO other than version 1 with no options");
    if (!handles[subs[s].hobj].open) refuse("MQSUBRQ", "a subscription whose managed queue handle was closed");
    int r = send_retained(subs[s].topic, handles[subs[s].hobj].q) ? 0 : 2437; /* MQRC_NO_RETAINED_MSG */
    if (!r) put32(sro + 12, 1); /* NumPubs; left as it was when none is sent (assumed) */
    done(cc, rc, r);
    ev("MQSUBRQ", topic_label(subs[s].topic), comp(r), r, "", NULL, 0);
    return 0;
}

#define GMO_WAIT 1
#define GMO_SYNC 2
#define GMO_NOSYNC 4
#define GMO_BROWSE_FIRST 16
#define GMO_BROWSE_NEXT 32
#define GMO_TRUNC 64
#define GMO_UNDER_CURSOR 256
#define GMO_LOCK 512
#define GMO_UNLOCK 1024
#define GMO_BROWSE_CURSOR 2048
#define GMO_CONVERT 16384
#define GMO_LOGICAL_ORDER 32768
#define GMO_COMPLETE_MSG 65536
#define GMO_ALL_MSGS 131072
#define GMO_ALL_SEGMENTS 262144
#define GMO_MARK_HANDLE 1048576
#define GMO_MARK_CO_OP 2097152
#define GMO_UNMARK_CO_OP 4194304
#define GMO_UNMARK_HANDLE 8388608
#define GMO_UNMARKED 16777216
#define GMO_MARKS (GMO_MARK_HANDLE | GMO_MARK_CO_OP | GMO_UNMARK_CO_OP | GMO_UNMARK_HANDLE | GMO_UNMARKED)
#define GMO_MODELLED (GMO_MARKS | GMO_WAIT | GMO_SYNC | GMO_NOSYNC | GMO_BROWSE_FIRST | GMO_BROWSE_NEXT | GMO_TRUNC | GMO_UNDER_CURSOR | GMO_LOCK | GMO_UNLOCK | GMO_BROWSE_CURSOR | 8192 | GMO_CONVERT | GMO_LOGICAL_ORDER | GMO_COMPLETE_MSG | GMO_ALL_MSGS | GMO_ALL_SEGMENTS)

/* IBM MQGMO_LOCK: a locked message is invisible to any other handle open for the queue (W14) */
static int locked_elsewhere(int i, int h) {
    for (int j = 0; j < nh; j++)
        if (j != h && handles[j].open && handles[j].lock == i) return 1;
    return 0;
}

static const unsigned char zero24[24];

#define MQMF_SEGMENTATION_ALLOWED 1
#define MQMF_SEGMENT 2
#define MQMF_LAST_SEGMENT 4
#define MQMF_MSG_IN_GROUP 8
#define MQMF_LAST_MSG_IN_GROUP 16

/* check MQMD version 1 or 2 (W12): with no MsgFlags the version-2 fields are at their defaults; with flags (W16) only
 * the MsgSeqNumber of a group member and the Offset of a segment are read; `managed` (MQPMO_LOGICAL_ORDER, or any
 * MQGET): what the MQMD holds in GroupId, MsgSeqNumber and Offset is not checked here */
static int check_md(const char *call, const unsigned char *md, int managed) {
    if (memcmp(md, "MD  ", 4) != 0) refuse(call, "an MQMD whose StrucId is not 'MD  ' (MQRC_MD_ERROR)");
    int v = be32(md + 4);
    if (v != 1 && v != 2) refuse(call, "an MQMD other than version 1 or 2");
    if (v == 2) {
        int flags = be32(md + 356);
        if (flags & ~31) refuse(call, "an MQMD MsgFlags bit outside the segmentation and group flags");
        if (managed) return v;
        if (!flags && (memcmp(md + 324, zero24, 24) != 0 || be32(md + 348) != 1 || be32(md + 352) != 0))
            refuse(call, "MQMD version-2 grouping or segmentation with no MsgFlags");
        if ((flags & (MQMF_MSG_IN_GROUP | MQMF_LAST_MSG_IN_GROUP)) && be32(md + 348) < 1)
            refuse(call, "a MsgSeqNumber below 1 (MQRC_MSG_SEQ_NUMBER_ERROR)");
        if ((flags & (MQMF_SEGMENT | MQMF_LAST_SEGMENT)) && be32(md + 352) < 0)
            refuse(call, "a negative Offset (MQRC_OFFSET_ERROR)");
    }
    return v;
}

#define MQMF_GROUP_BITS (MQMF_MSG_IN_GROUP | MQMF_LAST_MSG_IN_GROUP)
#define MQMF_SEGMENT_BITS (MQMF_SEGMENT | MQMF_LAST_SEGMENT)

/* a message's MsgFlags; a segment inside a group is not modelled where the grouping is read (W16) */
static int flags_of(const msg_t *m) {
    int f = be32(m->ext + 32);
    if ((f & MQMF_GROUP_BITS) && (f & MQMF_SEGMENT_BITS)) refuse("MQGET", "a segmented message inside a group (W16)");
    return f;
}

/* IBM MQGMO_LOGICAL_ORDER: with no current group or logical message only MsgSeqNumber 1 at Offset 0 is eligible, else
 * only the next member or segment of the current one */
static int next_in_order(const msg_t *m, const gpos_t *g) {
    int f = flags_of(m);
    if (!g->open) return be32(m->ext + 24) == 1 && be32(m->ext + 28) == 0;
    if (memcmp(m->ext, g->gid, 24) != 0) return 0;
    if (g->open == 1) return (f & MQMF_GROUP_BITS) && be32(m->ext + 24) == g->seq + 1;
    return (f & MQMF_SEGMENT_BITS) && be32(m->ext + 28) == g->off;
}

/* the segments of the logical message segment `head` starts, in offset order; 0 when one is not there to get (W16) */
static int segments(int head, int h, int *parts, int max) {
    int n = 0, off = 0;
    for (int i = head; i >= 0;) {
        if (n == max) refuse("MQGET", "a logical message of more than 256 segments");
        parts[n++] = i;
        if (flags_of(&msgs[i]) & MQMF_LAST_SEGMENT) return n;
        if (msgs[i].len == 0) return 0;
        off += msgs[i].len;
        i = -1;
        for (int j = 0; j < nmsgs && i < 0; j++)
            if (msgs[j].q == msgs[head].q && msgs[j].state == AVAIL && !locked_elsewhere(j, h)
                && (flags_of(&msgs[j]) & MQMF_SEGMENT_BITS) && memcmp(msgs[j].ext, msgs[head].ext, 24) == 0
                && be32(msgs[j].ext + 28) == off)
                i = j;
    }
    return 0;
}

/* IBM MQGMO_ALL_MSGS_AVAILABLE: the group's members, MsgSeqNumber 1 to the last, are all there to get */
static int group_complete(int of, int h) {
    for (int want = 1;; want++) {
        int found = -1;
        for (int j = 0; j < nmsgs && found < 0; j++)
            if (msgs[j].q == msgs[of].q && msgs[j].state == AVAIL && !locked_elsewhere(j, h)
                && memcmp(msgs[j].ext, msgs[of].ext, 24) == 0 && (flags_of(&msgs[j]) & MQMF_GROUP_BITS)
                && be32(msgs[j].ext + 24) == want)
                found = j;
        if (found < 0) return 0;
        if (flags_of(&msgs[found]) & MQMF_LAST_MSG_IN_GROUP) return 1;
    }
}

/* IBM MQGMO_ALL_SEGMENTS_AVAILABLE: segment `of` belongs to a logical message whose segments are all there to get */
static int message_complete(int of, int h) {
    for (int j = 0; j < nmsgs; j++) {
        int ids[256], n;
        if (msgs[j].q != msgs[of].q || msgs[j].state != AVAIL || locked_elsewhere(j, h)
            || memcmp(msgs[j].ext, msgs[of].ext, 24) != 0 || !(flags_of(&msgs[j]) & MQMF_SEGMENT_BITS)
            || be32(msgs[j].ext + 28) != 0)
            continue;
        n = segments(j, h, ids, 256);
        for (int k = 0; k < n; k++)
            if (ids[k] == of) return 1;
    }
    return 0;
}

/* IBM MQMO_*: each match option selects by its MQMD field; MQMI_NONE, MQCI_NONE and MQGI_NONE match any */
static int matches(const msg_t *m, const unsigned char *md, int opts) {
    if ((opts & 1) && memcmp(md + 48, zero24, 24) != 0 && memcmp(m->md + 48, md + 48, 24) != 0) return 0;
    if ((opts & 2) && memcmp(md + 72, zero24, 24) != 0 && memcmp(m->md + 72, md + 72, 24) != 0) return 0;
    if ((opts & 4) && memcmp(md + 324, zero24, 24) != 0 && memcmp(m->ext, md + 324, 24) != 0) return 0;
    if ((opts & 8) && be32(m->ext + 24) != be32(md + 348)) return 0;
    return 1;
}

/* MQGET (Hconn, Hobj, MsgDesc, GetMsgOpts, BufferLength, Buffer, DataLength, CompCode, Reason) */
/* What an MQGET on handle `h` does, also the get behind a delivery: got = {reason, the message length or -1, the bytes
 * copied}. */
static void take(int h, unsigned char *md, unsigned char *gmo, int bl, unsigned char *buffer, unsigned char *datalen,
                 int delivery, int *got) {
    /* IBM MQGMO_UNLOCK: MsgDesc, BufferLength, Buffer and DataLength are not checked or altered (W14) */
    int unlock = memcmp(gmo, "GMO ", 4) == 0 && (be32(gmo + 8) & GMO_UNLOCK);
    int mdv = unlock ? 0 : check_md("MQGET", md, 1); /* IBM: MQGET reads them only as match options say */
    if (memcmp(gmo, "GMO ", 4) != 0) refuse("MQGET", "an MQGMO whose StrucId is not 'GMO ' (MQRC_GMO_ERROR)");
    int gmov = be32(gmo + 4);
    if (gmov != 1 && gmov != 2) refuse("MQGET", "an MQGMO other than version 1 or 2");
    int match_opts = gmov == 2 ? be32(gmo + 72) : 3;
    if (match_opts & ~15)
        refuse("MQGET", "an MQGMO MatchOptions other than NONE, MATCH-MSG-ID, MATCH-CORREL-ID, MATCH-GROUP-ID, "
                        "MATCH-MSG-SEQ-NUMBER");
    if (!unlock && (match_opts & 12) && mdv != 2)
        refuse("MQGET", "MQMO_MATCH_GROUP_ID or MATCH-MSG-SEQ-NUMBER with a version-1 MQMD");
    int o = be32(gmo + 8), q = h >= 0 ? handles[h].q : -1, r = 0;
    if (o & ~GMO_MODELLED) refuse("MQGET", "an option other than WAIT, SYNCPOINT, NO-SYNCPOINT, BROWSE-FIRST, BROWSE-NEXT, ACCEPT-TRUNCATED-MSG, MSG-UNDER-CURSOR, LOCK, UNLOCK, BROWSE-MSG-UNDER-CURSOR, FAIL-IF-QUIESCING, CONVERT, MARK-BROWSE-HANDLE, MARK-BROWSE-CO-OP, UNMARK-BROWSE-CO-OP, UNMARK-BROWSE-HANDLE, UNMARKED-BROWSE-MSG, LOGICAL-ORDER, COMPLETE-MSG, ALL-MSGS-AVAILABLE, ALL-SEGMENTS-AVAILABLE");
    int is_browse = !!(o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT | GMO_BROWSE_CURSOR));
    int browse_bits = !!(o & GMO_BROWSE_FIRST) + !!(o & GMO_BROWSE_NEXT) + !!(o & GMO_UNDER_CURSOR) + !!(o & GMO_BROWSE_CURSOR);
    msg_t *m = NULL;
    int m_idx = -1;
    int logical = !!(o & GMO_LOGICAL_ORDER), complete = !!(o & GMO_COMPLETE_MSG), sync = !(o & GMO_NOSYNC);
    int all_msgs = !!(o & GMO_ALL_MSGS), all_segs = all_msgs || (o & GMO_ALL_SEGMENTS); /* IBM: implied */
    int parts[256], nparts = 0;
    if (h < 0) r = 2019;                                                 /* MQRC_HOBJ_ERROR */
    else if (unlock) {
        if (o & ~(GMO_UNLOCK | GMO_NOSYNC | 8192)) r = 2046;            /* NO_WAIT, NO_SYNCPOINT only */
        else if (handles[h].lock < 0) r = 2209;                          /* MQRC_NO_MSG_LOCKED, a warning */
        else handles[h].lock = -1;
    }
    else if (is_browse && !(handles[h].opts & OO_BROWSE)) r = 2036;      /* MQRC_NOT_OPEN_FOR_BROWSE */
    else if (!is_browse && !(handles[h].opts & OO_INPUT)) r = 2037;      /* MQRC_NOT_OPEN_FOR_INPUT */
    else if (((o & GMO_SYNC) && (o & GMO_NOSYNC)) || browse_bits > 1 || ((o & GMO_SYNC) && is_browse)
             || ((o & GMO_LOCK) && !is_browse)
             /* IBM MQGMO mark options: browse only, never with LOCK, and the listed mark/unmark pairs */
             || ((o & (GMO_MARKS & ~GMO_UNMARKED)) && !is_browse) || ((o & GMO_MARKS) && (o & GMO_LOCK))
             || ((o & GMO_UNMARK_CO_OP) && (o & (GMO_MARK_CO_OP | GMO_UNMARKED | GMO_UNMARK_HANDLE)))
             || ((o & GMO_UNMARK_HANDLE) && (o & (GMO_MARK_CO_OP | GMO_UNMARKED))))
        r = 2046;                                                        /* MQRC_OPTIONS_ERROR */
    else if ((o & (GMO_MARK_CO_OP | GMO_UNMARK_CO_OP)) && !(handles[h].opts & OO_CO_OP))
        refuse("MQGET", "a cooperating-set mark on a handle not opened with MQOO_CO_OP");
    else if ((o & GMO_UNMARKED) && !(o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT)))
        refuse("MQGET", "MQGMO_UNMARKED_BROWSE_MSG without BROWSE-FIRST or BROWSE-NEXT");
    else if ((o & GMO_MARK_HANDLE) && (o & GMO_UNMARK_HANDLE))
        refuse("MQGET", "MQGMO_MARK_BROWSE_HANDLE with UNMARK-BROWSE-HANDLE");
    else if (bl < 0) r = 2005;                                           /* MQRC_BUFFER_LENGTH_ERROR */
    else if ((logical || complete || all_segs) && (is_browse || (o & GMO_UNDER_CURSOR)))
        refuse("MQGET", "MQGMO_LOGICAL_ORDER, COMPLETE-MSG or an ALL-AVAILABLE option with a browse option or the browse cursor");
    else if (logical && complete)
        refuse("MQGET", "MQGMO_LOGICAL_ORDER with MQGMO_COMPLETE_MSG");
    else if ((logical || (!is_browse && gpos[h].open)) && lost[h])
        refuse("MQGET", "MQGMO_LOGICAL_ORDER after a backout moved the handle's group or message position");
    else if (!is_browse && gpos[h].open && (logical || gpos[h].lo) && sync != gpos[h].sync)
        refuse("MQGET", "a change of syncpoint option inside a group or segmented message");
    else if (o & (GMO_UNDER_CURSOR | GMO_BROWSE_CURSOR)) {
        int bi = handles[h].browse;
        if (bi < 0 || bi >= nmsgs || msgs[bi].q != q || msgs[bi].state != AVAIL || locked_elsewhere(bi, h))
            r = 2034; /* MQRC_NO_MSG_UNDER_CURSOR */
        else { m = &msgs[bi]; m_idx = bi; }
    } else {
        int after_idx = (o & GMO_BROWSE_NEXT) ? handles[h].browse : -1;
        for (int i = 0; i < nmsgs; i++) {
            if (msgs[i].q != q || msgs[i].state != AVAIL || locked_elsewhere(i, h)) continue;
            if ((o & GMO_UNMARKED) && ((msgs[i].marks >> h & 1) || ((handles[h].opts & OO_CO_OP) && msgs[i].coop))) continue;
            /* inside a group or logical message the next one is fixed: MatchOptions cannot change it (IBM) */
            int fixed = logical && gpos[h].open;
            if (!fixed && !matches(&msgs[i], md, match_opts)) continue;
            if (logical && !next_in_order(&msgs[i], &gpos[h])) continue;
            if (complete && (flags_of(&msgs[i]) & MQMF_SEGMENT_BITS)) { /* only a whole logical message (IBM) */
                int ids[256];
                if (be32(msgs[i].ext + 28) != 0 || !segments(i, h, ids, 256)) continue;
            }
            if (!fixed && all_msgs && (flags_of(&msgs[i]) & MQMF_GROUP_BITS) && !group_complete(i, h)) continue;
            if (!fixed && all_segs && (flags_of(&msgs[i]) & MQMF_SEGMENT_BITS) && !message_complete(i, h)) continue;
            if (after_idx >= 0 && !before(&msgs[after_idx], &msgs[i])) continue;
            if (!m || before(&msgs[i], m)) { m = &msgs[i]; m_idx = i; }
        }
        if (!m) {
            if ((o & GMO_WAIT) && be32(gmo + 12) == -1 && !delivery) /* a consumer is just not called */
                refuse("MQGET", "MQWI_UNLIMITED on a queue no producer fills (W2)");
            if ((o & GMO_WAIT) && be32(gmo + 12) < -1) refuse("MQGET", "a negative WaitInterval (MQRC_WAIT_INTERVAL_ERROR)");
            r = 2033; /* MQRC_NO_MSG_AVAILABLE: no other producer during the task, so a wait ends empty (W2) */
            if (o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT)) handles[h].lock = -1;
        } else if (logical && gpos[h].open && !matches(m, md, match_opts)) {
            refuse("MQGET", "MatchOptions that the next message of the group or segmented message does not match");
        }
    }
    int copied = 0, total = 0;
    if (m) {
        if (o & GMO_CONVERT) { /* MQGMO_CONVERT: a no-op where the message already is as asked (W7) */
            int want = be32(md + 28);
            if ((want ? want : qmgr_ccsid) != be32(m->md + 28) || be32(md + 24) != be32(m->md + 24))
                refuse("MQGET", "MQGMO_CONVERT to another CCSID or encoding");
        }
        int flags = be32(m->ext + 32), whole = complete && (flags & MQMF_SEGMENT_BITS);
        if (whole) {
            nparts = segments(m_idx, h, parts, 256);
            if (be32(m->md + 44) == 1 && !sync)
                refuse("MQGET", "MQGMO_COMPLETE_MSG of a persistent segmented message outside a unit of work");
            flags &= ~MQMF_SEGMENT_BITS; /* the logical message is not a segment (W16) */
        } else {
            parts[nparts++] = m_idx;
        }
        total = 0;
        for (int i = 0; i < nparts; i++) total += msgs[parts[i]].len;
        copied = total < bl ? total : bl;
        memcpy(md, m->md, MDLEN);
        if (mdv == 2) { /* the version-2 fields the message was sent with */
            put32(md + 4, 2);
            memcpy(md + 324, m->ext, 36);
            put32(md + 356, flags);
            put32(md + 360, whole ? -1 : be32(m->ext + 36));
        }
        for (int i = 0, at = 0; i < nparts && at < copied; at += msgs[parts[i++]].len) {
            int n = msgs[parts[i]].len < copied - at ? msgs[parts[i]].len : copied - at;
            if (n) memcpy(buffer + at, msgs[parts[i]].data, (size_t)n);
        }
        put32(datalen, total);
        pad(gmo + 24, qnames[q], 48); /* ResolvedQName */
        if (gmov == 2) { /* GroupStatus, SegmentStatus, Segmentation (W16) */
            gmo[76] = flags & MQMF_LAST_MSG_IN_GROUP ? 'L' : flags & MQMF_MSG_IN_GROUP ? 'G' : ' ';
            gmo[77] = flags & MQMF_LAST_SEGMENT ? 'L' : flags & MQMF_SEGMENT ? 'S' : ' ';
            gmo[78] = flags & MQMF_SEGMENTATION_ALLOWED ? 'A' : ' ';
        }
        if (total > bl && !(o & GMO_TRUNC)) {
            r = 2080; /* MQRC_TRUNCATED_MSG_FAILED: the message stays on the queue */
        } else {
            r = total > bl ? 2079 : 0; /* MQRC_TRUNCATED_MSG_ACCEPTED */
            /* IBM: a get without the option that follows a logical-order get inside a group or segmented message
             * succeeds with a warning, an incomplete message reported over an incomplete group (W16) */
            int mixed = !is_browse && !logical && gpos[h].open && gpos[h].lo;
            if (mixed && r) refuse("MQGET", "a truncated message on a get that leaves logical order inside a group");
            if (mixed) r = gpos[h].open == 2 ? 2242 : 2241;
            if (is_browse) { /* IBM: a truncation-failed browse moves no cursor and takes no lock */
                if ((o & GMO_MARK_CO_OP) && m->coop && !(o & GMO_UNMARKED))
                    refuse("MQGET", "MQGMO_MARK_BROWSE_CO_OP of a message already marked (MQRC_MSG_MARKED_BROWSE_CO_OP)");
                handles[h].browse = m_idx;
                handles[h].lock = (o & GMO_LOCK) ? m_idx : -1;
                if (o & GMO_MARK_HANDLE) m->marks |= 1ULL << h;
                if (o & GMO_UNMARK_HANDLE) m->marks &= ~(1ULL << h);
                if (o & GMO_MARK_CO_OP) m->coop = 1;
                if (o & GMO_UNMARK_CO_OP) m->coop = 0;
            } else {
                /* on z/OS a get with neither SYNCPOINT option is in the unit of work (IBM MQGMO_SYNCPOINT) */
                for (int i = 0; i < nparts; i++) {
                    msg_t *p = &msgs[parts[i]];
                    p->state = sync ? GET_PENDING : GONE;
                    p->marks = 0; /* a non-browse get ends the marks, even if backed out (IBM) */
                    p->coop = 0;
                    if (handles[h].lock == parts[i]) handles[h].lock = -1; /* the cursor stays where it is (IBM) */
                }
                /* IBM: every successful removing get saves its message's group and segment position, in logical order
                 * or not, and a later MQGMO_LOGICAL_ORDER get continues from it */
                int open = (flags & MQMF_GROUP_BITS) ? !(flags & MQMF_LAST_MSG_IN_GROUP)
                           : (flags & MQMF_SEGMENT_BITS) && !(flags & MQMF_LAST_SEGMENT) ? 2 : 0;
                if (sync && !moved[h] && (logical || gpos[h].open || open)) {
                    back[h] = gpos[h];
                    moved[h] = 1;
                }
                gpos[h].open = open;
                gpos[h].lo = logical;
                memcpy(gpos[h].gid, m->ext, 24);
                gpos[h].seq = be32(m->ext + 24);
                gpos[h].off = be32(m->ext + 28) + m->len;
                gpos[h].sync = sync;
                if (!logical) lost[h] = 0;
            }
        }
    }
    got[0] = r;
    got[1] = m ? total : -1;
    got[2] = copied;
}

/* The WaitInterval a get asks for, which IBM reads only under MQGMO_WAIT: it changes nothing here (W2), a real queue
 * manager waits that long. */
static void add_wait(char *extra, size_t size, const unsigned char *gmo) {
    size_t at = strlen(extra);
    if (be32(gmo + 8) & GMO_WAIT) snprintf(extra + at, size - at, " wait=%d", be32(gmo + 12));
}

int MQGET(unsigned char *hconn, unsigned char *hobj, unsigned char *md, unsigned char *gmo, unsigned char *buflen,
          unsigned char *buffer, unsigned char *datalen, unsigned char *cc, unsigned char *rc) {
    char extra[96];
    load("MQGET");
    int fr = hconn_reason(hconn, planned("MQGET"));
    if (fr) {
        int fh = handle(hobj);
        done(cc, rc, fr);
        snprintf(extra, sizeof extra, " len=-1 options=%d", be32(gmo + 8));
        add_wait(extra, sizeof extra, gmo);
        ev("MQGET", qname(fh >= 0 ? handles[fh].q : -1), comp(fr), fr, extra, buffer, 0);
        return 0;
    }
    int h = handle(hobj), got[3];
    take(h, md, gmo, be32(buflen), buffer, datalen, 0, got);
    done(cc, rc, got[0]);
    snprintf(extra, sizeof extra, " len=%d options=%d", got[1], be32(gmo + 8));
    add_wait(extra, sizeof extra, gmo);
    ev("MQGET", qname(h >= 0 ? handles[h].q : -1), comp(got[0]), got[0], extra, buffer, got[2]);
    return 0;
}

#define PMO_SYNC 2
#define PMO_NOSYNC 4
#define PMO_DEFAULT 32
#define PMO_NEW_MSG_ID 64
#define PMO_NEW_CORREL_ID 128
#define PMO_NOCONTEXT 16384
#define PMO_LOGICAL_ORDER 32768
#define MQRO_PASS_IDS (128 | 64) /* MQRO_PASS_MSG_ID | MQRO_PASS_CORREL_ID (W20) */
#define PMO_MODELLED (PMO_SYNC | PMO_NOSYNC | PMO_DEFAULT | PMO_NEW_MSG_ID | PMO_NEW_CORREL_ID | 8192 | PMO_NOCONTEXT | PMO_LOGICAL_ORDER)

/* the clock's date and time (PutDate YYYYMMDD, PutTime HHMMSSTH): the run's pinned clock, taken as GMT (W8) */
static void put_clock(unsigned char *date, unsigned char *time) {
    const char *s = getenv("COB_CURRENT_DATE");
    int y, mo, d, hh, mi, ss, hs = 0;
    char b[24];
    if (!s || sscanf(s, "%d/%d/%d %d:%d:%d.%d", &y, &mo, &d, &hh, &mi, &ss, &hs) < 6)
        refuse("MQPUT", "a put with no pinned clock ($COB_CURRENT_DATE)");
    snprintf(b, sizeof b, "%04d%02d%02d", y, mo, d);
    memcpy(date, b, 8);
    snprintf(b, sizeof b, "%02d%02d%02d%02d", hh, mi, ss, hs);
    memcpy(time, b, 8);
}

/* MQPMO_LOGICAL_ORDER (W16): refuse what is not modelled; the reason an out-of-order put fails with, or 0.
 * `h` is the handle, -1 for MQPUT1 */
static int order_check(const char *call, int h, int managed, int mdv, int flags, int per, int sync) {
    if (!managed) {
        if (h >= 0 && order[h].used && (flags || order[h].open))
            refuse(call, "a grouped, segmented or interrupting put without MQPMO_LOGICAL_ORDER on a handle that used it");
        return 0;
    }
    if (h < 0) refuse(call, "MQPMO_LOGICAL_ORDER, which is not valid on MQPUT1");
    if (mdv != 2) refuse(call, "MQPMO_LOGICAL_ORDER with a version-1 MQMD (MQRC_WRONG_MD_VERSION)");
    if (order[h].plain) refuse(call, "MQPMO_LOGICAL_ORDER on a handle that put flagged messages without it");
    if (flags & MQMF_SEGMENTATION_ALLOWED) refuse(call, "MQMF_SEGMENTATION_ALLOWED under MQPMO_LOGICAL_ORDER");
    if ((flags & MQMF_GROUP_BITS) && (flags & MQMF_SEGMENT_BITS))
        refuse(call, "a segmented message inside a group under MQPMO_LOGICAL_ORDER");
    if (!order[h].open) return 0;
    if (!flags) return order[h].open == 1 ? 2241 : 2242; /* MQRC_INCOMPLETE_GROUP, MQRC_INCOMPLETE_MSG */
    if (((flags & MQMF_GROUP_BITS) ? 1 : 2) != order[h].open)
        refuse(call, "a change between group members and segments before the last one");
    if (per != order[h].per) refuse(call, "a change of Persistence inside a group or segmented message");
    if (sync != order[h].sync) refuse(call, "a change of syncpoint option inside a group or segmented message");
    return 0;
}

/* the put both MQPUT and MQPUT1 make: rc, the message stored */
static int put(const char *call, int q, unsigned char *md, unsigned char *pmo, unsigned char *buflen,
               unsigned char *buffer, int h) {
    char id[32];
    int managed = !memcmp(pmo, "PMO ", 4) && (be32(pmo + 8) & PMO_LOGICAL_ORDER);
    int mdv = check_md(call, md, managed);
    if (memcmp(pmo, "PMO ", 4) != 0) refuse(call, "an MQPMO whose StrucId is not 'PMO ' (MQRC_PMO_ERROR)");
    int pmov = be32(pmo + 4);
    if (pmov != 1 && pmov != 2) refuse(call, "an MQPMO other than version 1 or 2");
    if (pmov == 2 && be32(pmo + 128) != 0) refuse(call, "an MQPMO version-2 distribution list (RecsPresent != 0)");
    int o = be32(pmo + 8), bl = be32(buflen);
    if (o & ~PMO_MODELLED) refuse(call, "an option other than SYNCPOINT, NO-SYNCPOINT, DEFAULT-CONTEXT, NEW-MSG-ID, NEW-CORREL-ID, NO-CONTEXT, FAIL-IF-QUIESCING, LOGICAL-ORDER");
    if ((o & PMO_SYNC) && (o & PMO_NOSYNC)) return 2046;
    if ((o & PMO_DEFAULT) && (o & PMO_NOCONTEXT)) return 2046;
    if (bl < 0) return 2005;
    if (be32(md + 8) & ~MQRO_PASS_IDS) refuse(call, "Report options (MQRO_*)"); /* W20: they act on a reply only */
    int pri = be32(md + 40), per = be32(md + 44);
    if (pri < -1 || pri > 9) refuse(call, "a Priority outside -1..9 (MQRC_PRIORITY_ERROR)");
    if (per < 0 || per > 2) refuse(call, "a Persistence other than 0, 1, 2 (MQRC_PERSISTENCE_ERROR)");
    int flags = mdv == 2 ? be32(md + 356) : 0; /* a version-1 MQMD: the fields are ignored (IBM) */
    int eff = per == 2 ? qpers[q] : per, sync = !(o & PMO_NOSYNC);
    if (qkind[q] == Q_TEMP && eff == 1) refuse(call, "a persistent message on a temporary dynamic queue");
    int out = order_check(call, h, managed, mdv, flags, eff, sync);
    if (out) return out; /* nothing put, the MQMD and the handle's group or message as they were (IBM) */
    if ((o & PMO_NEW_MSG_ID) || memcmp(md + 48, zero24, 24) == 0) { /* MQMI_NONE / NEW_MSG_ID: unique MsgId (W4, W13) */
        snprintf(id, sizeof id, "GGMQ%020ld", ++msgidc);
        memcpy(md + 48, id, 24);
    }
    if (o & PMO_NEW_CORREL_ID) {
        snprintf(id, sizeof id, "GGCI%020ld", ++msgidc);
        memcpy(md + 72, id, 24);
    }
    if (o & PMO_NOCONTEXT) { /* IBM MQPMO_NO_CONTEXT: both kinds of context are blank */
        memset(md + 196, ' ', 12);
        memset(md + 208, 0, 32);
        memset(md + 240, ' ', 32);
        put32(md + 272, 0); /* MQAT_NO_CONTEXT */
        memset(md + 276, ' ', 28 + 8 + 8 + 4);
    } else { /* MQPMO_DEFAULT_CONTEXT (also when no context option is given) -- returned in the MQMD (W8) */
        memset(md + 196, ' ', 12);  /* UserIdentifier: the placeholder, W8 */
        memset(md + 208, 0, 32);    /* AccountingToken: the placeholder, W8 */
        memset(md + 240, ' ', 32);  /* ApplIdentityData: blank */
        put32(md + 272, batch_mode ? 2 : 1); /* PutApplType MQAT_MVS (batch) or MQAT_CICS */
        memset(md + 276, ' ', 28);  /* PutApplName: the placeholder, W8 */
        put_clock(md + 304, md + 312);
        memset(md + 320, ' ', 4);   /* ApplOriginData: blank */
    }
    if (bl == 0 && (flags & MQMF_SEGMENT) && !(flags & MQMF_LAST_SEGMENT))
        refuse(call, "a zero-length segment that is not the last (MQRC_SEGMENT_LENGTH_ZERO)");
    if (managed) { /* the queue manager's GroupId, MsgSeqNumber and Offset, returned in the MQMD (W16) */
        int in_group = order[h].open == 1, in_msg = order[h].open == 2;
        if (order[h].open) memcpy(md + 324, order[h].gid, 24);
        else memset(md + 324, 0, 24);
        put32(md + 348, in_group ? order[h].seq + 1 : 1);
        put32(md + 352, in_msg ? order[h].off : 0);
    }
    if (flags && memcmp(md + 324, zero24, 24) == 0) { /* MQGI_NONE: a new GroupId, returned to the program */
        snprintf(id, sizeof id, "GGGR%020ld", ++msgidc);
        memcpy(md + 324, id, 24);
    }
    unsigned char stored[MDLEN];
    memcpy(stored, md, MDLEN);
    put32(stored + 4, 1); /* stored queue image stays MQMD v1 (324 bytes) */
    if (pri == -1) put32(stored + 40, qprio[q]);      /* MQPRI_PRIORITY_AS_Q_DEF */
    if (per == 2) put32(stored + 44, qpers[q]);       /* MQPER_PERSISTENCE_AS_Q_DEF */
    if (be32(md + 28) == 0) put32(stored + 28, qmgr_ccsid); /* MQCCSI_Q_MGR */
    put32(stored + 96, 0);                            /* BackoutCount */
    msg_t *m = add_msg(q, stored, buffer, bl, (o & PMO_NOSYNC) ? AVAIL : PUT_PENDING); /* z/OS: in the unit of work by default */
    if (flags) { /* the copy sent with the message; the program's MQMD keeps its flags and numbers (IBM MsgFlags) */
        memcpy(m->ext, md + 324, 24);
        if (flags & (MQMF_MSG_IN_GROUP | MQMF_LAST_MSG_IN_GROUP)) memcpy(m->ext + 24, md + 348, 4);
        if (flags & (MQMF_SEGMENT | MQMF_LAST_SEGMENT)) memcpy(m->ext + 28, md + 352, 4);
        if (flags & MQMF_LAST_MSG_IN_GROUP) flags |= MQMF_MSG_IN_GROUP;
        if (flags & MQMF_LAST_SEGMENT) flags |= MQMF_SEGMENT;
        put32(m->ext + 32, flags);
    }
    if (managed) {
        order[h].used = 1;
        order[h].open = (flags & MQMF_GROUP_BITS) ? !(flags & MQMF_LAST_MSG_IN_GROUP)
                        : (flags & MQMF_SEGMENT_BITS) && !(flags & MQMF_LAST_SEGMENT) ? 2 : 0;
        memcpy(order[h].gid, md + 324, 24);
        order[h].seq = be32(md + 348);
        order[h].off = be32(md + 352) + bl;
        order[h].per = eff;
        order[h].sync = sync;
    } else if (h >= 0 && flags) {
        order[h].plain = 1;
    }
    pad(pmo + 32, qnames[q], 48); /* ResolvedQName, ResolvedQMgrName */
    pad(pmo + 80, qmgr, 48);
    return 0;
}

/* the MQPMO options are the caller's, whether or not the put was made */
static void put_event(const char *call, const char *queue, int c, int r, const unsigned char *md, const unsigned char *pmo,
                      const unsigned char *buffer, int bl) {
    char extra[96], id[49];
    hex(md + 48, 24, id);
    snprintf(extra, sizeof extra, " msgid=%s options=%d", c == 2 ? "-" : id, be32(pmo + 8));
    ev(call, queue, c, r, extra, buffer, c == 2 ? 0 : bl);
}

/* MQPUT (Hconn, Hobj, MsgDesc, PutMsgOpts, BufferLength, Buffer, CompCode, Reason) */
int MQPUT(unsigned char *hconn, unsigned char *hobj, unsigned char *md, unsigned char *pmo, unsigned char *buflen,
          unsigned char *buffer, unsigned char *cc, unsigned char *rc) {
    load("MQPUT");
    int fr = hconn_reason(hconn, planned("MQPUT"));
    if (fr) {
        int fh = handle(hobj);
        done(cc, rc, fr);
        put_event("MQPUT", qname(fh >= 0 ? handles[fh].q : -1), comp(fr), fr, md, pmo, buffer, be32(buflen));
        return 0;
    }
    int h = handle(hobj), q = h >= 0 ? handles[h].q : -1, r;
    if (h < 0) r = 2019;                                   /* MQRC_HOBJ_ERROR */
    else if (!(handles[h].opts & OO_OUTPUT)) r = 2039;     /* MQRC_NOT_OPEN_FOR_OUTPUT */
    else r = put("MQPUT", q, md, pmo, buflen, buffer, h);
    int c = r == 2241 || r == 2242 ? 2 : comp(r); /* out of logical order: the put failed (W16) */
    put32(cc, c);
    put32(rc, r);
    put_event("MQPUT", qname(q), c, r, md, pmo, buffer, be32(buflen));
    return 0;
}

/* MQPUT1 (Hconn, ObjDesc, MsgDesc, PutMsgOpts, BufferLength, Buffer, CompCode, Reason): open, put, close */
int MQPUT1(unsigned char *hconn, unsigned char *od, unsigned char *md, unsigned char *pmo, unsigned char *buflen,
           unsigned char *buffer, unsigned char *cc, unsigned char *rc) {
    char name[49];
    load("MQPUT1");
    int fr = hconn_reason(hconn, planned("MQPUT1"));
    if (fr && !put1_warning(fr)) {
        name48(od + 12, name);
        done(cc, rc, fr);
        put_event("MQPUT1", name, comp(fr), fr, md, pmo, buffer, be32(buflen));
        return 0;
    }
    int q = resolve_od("MQPUT1", od, name);
    if (q >= 0 && qkind[q] == Q_MODEL) refuse("MQPUT1", "a model queue (IBM: MQPUT1 cannot put to one)");
    int r = q < 0 ? 2085 : put("MQPUT1", q, md, pmo, buflen, buffer, -1);
    if (r == 0) r = fr; /* a planned warning: the put was made */
    done(cc, rc, r);
    put_event("MQPUT1", name, comp(r), r, md, pmo, buffer, be32(buflen));
    return 0;
}

static int connect_qmgr(const char *verb, unsigned char *qmgrname, unsigned char *hconn, unsigned char *cc,
                        unsigned char *rc) {
    char extra[32], qm[49];
    int r = 0;
    if (!batch_mode) {
        r = connected ? 2002 : 0; /* MQRC_ALREADY_CONNECTED */
        connected = 1;
        put32(hconn, 0);
    } else {
        name48(qmgrname, qm);
        if (qm[0] && strcmp(qm, qmgr) != 0) {
            r = 2058; /* MQRC_Q_MGR_NAME_ERROR */
            put32(hconn, -1); /* MQHC_UNUSABLE_HCONN */
        } else if (connected) {
            r = 2002; /* MQRC_ALREADY_CONNECTED */
            put32(hconn, active_hconn);
        } else {
            connected = 1;
            active_hconn = ++hconn_seq;
            put32(hconn, active_hconn);
        }
    }
    done(cc, rc, r);
    snprintf(extra, sizeof extra, " hconn=%d", be32(hconn));
    ev(verb, "", comp(r), r, extra, NULL, 0);
    return 0;
}

/* MQCONN (QMgrName, Hconn, CompCode, Reason) -- W10 (CICS) / W11 (batch). */
int MQCONN(unsigned char *qmgrname, unsigned char *hconn, unsigned char *cc, unsigned char *rc) {
    load("MQCONN");
    return connect_qmgr("MQCONN", qmgrname, hconn, cc, rc);
}

/* MQCONNX (QMgrName, ConnectOpts, Hconn, CompCode, Reason) -- W12. Modelled: MQCNO version 1 with MQCNO_NONE (0) /
 * MQCNO_STANDARD_BINDING (0); and a failing call, a connection-tag option (2, 4, 8, 16) in a version 1 or 2 MQCNO,
 * which IBM says is not valid below version 3: 2046 (the code is inferred), Hconn unchanged (assumed), no connection.
 * Any other version, StrucId or option bit is refused by name. */
int MQCONNX(unsigned char *qmgrname, unsigned char *cno, unsigned char *hconn, unsigned char *cc, unsigned char *rc) {
    load("MQCONNX");
    if (memcmp(cno, "CNO ", 4) != 0) refuse("MQCONNX", "an MQCNO whose StrucId is not 'CNO ' (MQRC_CNO_ERROR)");
    int v = be32(cno + 4), o = be32(cno + 8);
    if ((v == 1 || v == 2) && o != 0 && (o & ~30) == 0) {
        char qm[49], extra[32];
        name48(qmgrname, qm);
        if (batch_mode && qm[0] && strcmp(qm, qmgr) != 0)
            refuse("MQCONNX", "a connection-tag option below MQCNO version 3 with another queue manager's name");
        done(cc, rc, 2046); /* MQRC_OPTIONS_ERROR */
        snprintf(extra, sizeof extra, " hconn=%d", be32(hconn));
        ev("MQCONNX", "", 2, 2046, extra, NULL, 0);
        return 0;
    }
    if (v != 1) refuse("MQCONNX", "an MQCNO version other than 1");
    if (o != 0) refuse("MQCONNX", "an MQCNO option other than MQCNO_NONE / MQCNO_STANDARD_BINDING");
    return connect_qmgr("MQCONNX", qmgrname, hconn, cc, rc);
}

/* MQDISC (Hconn, CompCode, Reason) -- W10 (CICS) / W11 (batch).
 * CICS: no effect on handles, connection or UOW; Hconn left as it was.
 * Batch: closes all open object handles (MQCO_NONE, usage 1), commits any open local unit of work (usage 2a),
 * invalidates the connection and sets Hconn to MQHC_UNUSABLE_HCONN (-1; assumed, IBM: undefined on z/OS). */
int MQDISC(unsigned char *hconn, unsigned char *cc, unsigned char *rc) {
    load("MQDISC");
    if (in_consumer) refuse("MQDISC", "a disconnect from inside a consumer");
    int r = hconn_reason(hconn, 0);
    if (batch_mode && r == 0) {
        for (int i = 0; i < nh; i++) handles[i].open = 0;
        memset(callbacks, 0, sizeof callbacks); started = held = 0; memset(subs, 0, sizeof subs);
        for (int i = 0; i < nmsgs; i++) {
            msgs[i].marks = 0;
            msgs[i].coop = 0;
        }
        ggmq_uow_end(0);
        for (int q = 0; q < nq; q++)
            if (qkind[q] == Q_TEMP) delete_dynamic(q);
        connected = 0;
        active_hconn = -1;
        put32(hconn, -1); /* MQHC_UNUSABLE_HCONN */
    }
    done(cc, rc, r);
    ev("MQDISC", "", comp(r), r, "", NULL, 0);
    return 0;
}

/* MQCMIT (Hconn, CompCode, Reason) -- W11. IBM: z/OS batch commits the local unit of work (no-op 0/0 if none is
 * open); under CICS, returns MQCC_FAILED / MQRC_ENVIRONMENT_ERROR (2012). */
int MQCMIT(unsigned char *hconn, unsigned char *cc, unsigned char *rc) {
    load("MQCMIT");
    int r = batch_mode ? hconn_reason(hconn, planned("MQCMIT")) : 2012;
    if (r == 0) ggmq_uow_end(0);
    done(cc, rc, r);
    ev("MQCMIT", "", comp(r), r, "", NULL, 0);
    return 0;
}

/* MQBACK (Hconn, CompCode, Reason) -- W11. IBM: z/OS batch backs out the local unit of work (deletes PUT_PENDING,
 * reinstates GET_PENDING with BackoutCount + 1; no-op 0/0 if none is open); under CICS, MQRC_ENVIRONMENT_ERROR (2012). */
int MQBACK(unsigned char *hconn, unsigned char *cc, unsigned char *rc) {
    load("MQBACK");
    int r = batch_mode ? hconn_reason(hconn, planned("MQBACK")) : 2012;
    if (r == 0) ggmq_uow_end(1);
    done(cc, rc, r);
    ev("MQBACK", "", comp(r), r, "", NULL, 0);
    return 0;
}

/* SRRCMIT (ReturnCode) / SRRBACK (ReturnCode) -- W11 (#11508). RRS commits / backs out the unit of recovery MQ joins
 * through CSQBRSTB: the local unit of work ends as MQCMIT / MQBACK ends it. ASSUMED: return code 0, no MQ event. The
 * twin of QueueManager.srrcmit / srrback. */
int SRRCMIT(unsigned char *retcode) {
    load("SRRCMIT");
    ggmq_uow_end(0);
    put32(retcode, 0);
    return 0;
}

int SRRBACK(unsigned char *retcode) {
    load("SRRBACK");
    ggmq_uow_end(1);
    put32(retcode, 0);
    return 0;
}

/* MQINQ (Hconn, Hobj, SelectorCount, Selectors, IntAttrCount, IntAttrs, CharAttrLength, CharAttrs, CompCode, Reason)
 * -- W13. Inquires queue depth and modelled queue / queue-manager attributes. */
int MQINQ(unsigned char *hconn, unsigned char *hobj, unsigned char *selcount, unsigned char *selectors,
          unsigned char *intcount, unsigned char *intattrs, unsigned char *charlen, unsigned char *charattrs,
          unsigned char *cc, unsigned char *rc) {
    load("MQINQ");
    int fr = hconn_reason(hconn, planned("MQINQ"));
    if (fr) {
        int fh = handle(hobj);
        done(cc, rc, fr);
        ev("MQINQ", qname(fh >= 0 ? handles[fh].q : -1), comp(fr), fr, "", NULL, 0);
        return 0;
    }
    int h = handle(hobj), q = h >= 0 ? handles[h].q : -1;
    int sc = be32(selcount), ic = be32(intcount), cl = be32(charlen), r = 0;
    if (h >= 0 && qkind[q] == Q_MANAGED) refuse("MQINQ", "inquiring on a subscription's managed queue");
    if (h < 0) r = 2019;                                   /* MQRC_HOBJ_ERROR */
    else if (!(handles[h].opts & OO_INQUIRE)) r = 2038;    /* MQRC_NOT_OPEN_FOR_INQUIRE */
    else if (sc < 0) r = 2065;                             /* MQRC_SELECTOR_COUNT_ERROR */
    else if (ic < 0) r = 2021;                             /* MQRC_INT_ATTR_COUNT_ERROR */
    else if (cl < 0) r = 2006;                             /* MQRC_CHAR_ATTR_LENGTH_ERROR */
    else {
        int ii = 0, ci = 0;
        for (int i = 0; i < sc; i++) {
            int sel = be32(selectors + 4 * i);
            if (sel == 2 || sel == 3 || sel == 5 || sel == 6 || sel == 15 || sel == 20) {
                int val = 0;
                if (sel == 15 && qmaxd[q] < 0) refuse("MQINQ", "MQIA_MAX_Q_DEPTH on a queue whose case states no max_depth (IBM gives no default for an installation's MAXDEPTH)");
                if (sel == 2) val = qmgr_ccsid;
                else if (sel == 3) {
                    for (int k = 0; k < nmsgs; k++)
                        if (msgs[k].q == q && msgs[k].state == AVAIL) val++;
                } else if (sel == 5) val = qpers[q];
                else if (sel == 15) {
                    val = qmaxd[q];
                    int held = 0;
                    for (int k = 0; k < nmsgs; k++)
                        if (msgs[k].q == q && msgs[k].state == AVAIL) held++;
                    if (held > val) refuse("MQINQ", "MQIA_MAX_Q_DEPTH below the queue's current depth (MQPUT does not enforce MAXDEPTH, MQRC_Q_FULL is not modelled)");
                }
                else if (sel == 6) val = qprio[q];
                else val = 1; /* MQQT_LOCAL */
                if (ii < ic) put32(intattrs + 4 * ii, val);
                else if (!r) r = 2022; /* MQRC_INT_ATTR_COUNT_TOO_SMALL */
                ii++;
            } else if (sel == 2016 || sel == 2015) {
                unsigned char tmp[48];
                pad(tmp, sel == 2016 ? qnames[q] : qmgr, 48);
                int avail = cl - ci;
                int take = avail < 48 ? (avail > 0 ? avail : 0) : 48;
                if (take > 0) memcpy(charattrs + ci, tmp, (size_t)take);
                if (avail < 48 && !r) r = 2008; /* MQRC_CHAR_ATTRS_TOO_SHORT */
                ci += take;
            } else {
                refuse("MQINQ", "an MQINQ selector other than CURRENT_Q_DEPTH, MAX_Q_DEPTH, DEF_PRIORITY, DEF_PERSISTENCE, Q_TYPE, CODED_CHAR_SET_ID, Q_NAME, Q_MGR_NAME");
            }
        }
    }
    done(cc, rc, r);
    ev("MQINQ", qname(q), comp(r), r, "", NULL, 0);
    return 0;
}

/* MQSET (Hconn, Hobj, SelectorCount, Selectors, IntAttrCount, IntAttrs, CharAttrLength, CharAttrs, CompCode, Reason)
 * -- W6 (#11412). One shape: the single selector 6 (MQIA_DEF_PRIORITY), which IBM MQ 9.4 "MQSET" Table 1 does not
 * list, so the call fails and sets nothing. INFERRED (owner ruling 2026-12-21): the reason is 2067. */
int MQSET(unsigned char *hconn, unsigned char *hobj, unsigned char *selcount, unsigned char *selectors,
          unsigned char *intcount, unsigned char *intattrs, unsigned char *charlen, unsigned char *charattrs,
          unsigned char *cc, unsigned char *rc) {
    (void)intattrs;
    (void)charattrs;
    load("MQSET");
    int fr = hconn_reason(hconn, planned("MQSET"));
    int h = handle(hobj), q = h >= 0 ? handles[h].q : -1, r = fr;
    if (!r && h < 0) r = 2019;                                 /* MQRC_HOBJ_ERROR */
    else if (!r && !(handles[h].opts & OO_SET)) r = 2040;      /* MQRC_NOT_OPEN_FOR_SET */
    else if (!r) {
        if (be32(selcount) != 1 || be32(selectors) != 6 || be32(intcount) < 0 || be32(charlen) < 0)
            refuse("MQSET", "an MQSET other than the one selector MQIA_DEF_PRIORITY");
        r = 2067; /* MQRC_SELECTOR_ERROR */
    }
    done(cc, rc, r);
    ev("MQSET", qname(q), comp(r), r, "", NULL, 0);
    return 0;
}

/* IBM's MQCBD version 1 message consumer with no options; whether it names exactly one of the two routines */
static int callback_named_once(const unsigned char *d) {
    if (memcmp(d, "CBD ", 4) != 0 || be32(d + 4) != 1 || be32(d + 8) != 1 || be32(d + 12) != 0)
        refuse("MQCB", "a CallbackDesc other than a version 1 MQCBD of a message consumer with no options");
    int function = (d[20] | d[21] | d[22] | d[23]) != 0, name = 0;
    for (int i = 24; i < 152; i++) name |= d[i] != 0 && d[i] != ' ';
    return function != name;
}

/* What a REGISTER keeps. MsgDesc, GetMsgOpts and CallbackArea are copied at the call (assumed). */
static void registration(int h, const unsigned char *d, const unsigned char *md, const unsigned char *gmo) {
    int max = be32(d + 152), n = 0;
    if (max < -1) refuse("MQCB", "a MaxMsgLength below MQCBD_FULL_MSG_LENGTH (MQRC_MAX_MSG_LENGTH_ERROR)");
    memset(&callbacks[h], 0, sizeof callbacks[h]);
    callbacks[h].gen = ++generation;
    callbacks[h].max = max;
    memcpy(callbacks[h].area, d + 16, 4);
    if (!(d[20] | d[21] | d[22] | d[23])) {
        while (n < 128 && d[24 + n]) n++;
        while (n && (d[23 + n] == ' ' || (d[23 + n] >= 9 && d[23 + n] <= 13))) n--;
        memcpy(callbacks[h].name, d + 24, (size_t)n);
    }
    if (!memcmp(md, "MD  ", 4) && !memcmp(gmo, "GMO ", 4)) {
        callbacks[h].has_desc = 1;
        memcpy(callbacks[h].md, md, be32(md + 4) == 2 ? 364 : MDLEN);
        memcpy(callbacks[h].gmo, gmo, be32(gmo + 4) == 2 ? 80 : 72);
    }
}

/* MQCB (Hconn, Operation, CallbackDesc, Hobj, MsgDesc, GetMsgOpts, CompCode, Reason) -- W6, W17 (#11607): a handle's
 * callback is registered, suspended, resumed and deregistered; MQCTL delivers to it. The twin of QueueManager.mqcb. */
int MQCB(unsigned char *hconn, unsigned char *operation, unsigned char *cbdesc, unsigned char *hobj, unsigned char *md,
         unsigned char *gmo, unsigned char *cc, unsigned char *rc) {
    load("MQCB");
    int r = hconn_reason(hconn, planned("MQCB"));
    int h = handle(hobj), q = h >= 0 ? handles[h].q : -1;
    if (!r) {
        int op = be32(operation);
        int reg = op == 256 || op == (256 | 65536) || op == (256 | 131072);
        if (op == 0 || (op & ~(256 | 512 | 65536 | 131072)) != 0) r = 2488; /* MQRC_OPERATION_ERROR */
        else if (!reg && op != 512 && op != 65536 && op != 131072) refuse("MQCB", "this combination of Operation values");
        else if (h < 0) r = 2019; /* MQRC_HOBJ_ERROR */
        else if (reg) {
            if (!(handles[h].opts & (OO_INPUT | OO_BROWSE))) r = 2037; /* MQRC_NOT_OPEN_FOR_INPUT */
            else if (!callback_named_once(cbdesc)) {
                r = 2486; /* MQRC_CALLBACK_ROUTINE_ERROR */
                callbacks[h].state = 0; /* IBM: an error while replacing a callback deregisters it */
            } else {
                registration(h, cbdesc, md, gmo);
                callbacks[h].state = (op & 65536) ? 2 : 1;
            }
        } else if (!callbacks[h].state) r = 2448; /* MQRC_CALLBACK_NOT_REGISTERED */
        else callbacks[h].state = op == 512 ? 0 : op == 65536 ? 2 : 1;
    }
    done(cc, rc, r);
    ev("MQCB", qname(q), comp(r), r, "", NULL, 0);
    return 0;
}

static int any_active(void) {
    for (int i = 0; i < MAXH; i++)
        if (callbacks[i].state == 1) return 1;
    return 0;
}

/* One turn for handle `h`: -1 when its consumer is not called, 1 when it is given a message that left the queue, else
 * 0. The twin of QueueManager.serve. */
static int serve(const unsigned char *hconn, int h) {
    if (callbacks[h].state != 1) return -1;
    ggmq_consumer_fn fn = NULL;
    for (int i = 0; i < nroutines; i++)
        if (!strcmp(routines[i].name, callbacks[h].name)) fn = routines[i].fn;
    if (!fn) refuse("MQCTL", "delivering messages to a callback named by pointer or by an unknown name");
    if (!callbacks[h].has_desc) refuse("MQCTL", "delivering to a callback registered without an MQMD and an MQGMO");
    unsigned char md[364], gmo[80], datalen[4], context[48], conn[4];
    memcpy(md, callbacks[h].md, sizeof md);
    memcpy(gmo, callbacks[h].gmo, sizeof gmo);
    int o = be32(gmo + 8);
    int wait = (o & GMO_WAIT) ? be32(gmo + 12) : -1; /* NO_WAIT is never told of an empty queue, as unlimited */
    if (started == 1 && wait > 0) refuse("MQCTL", "a finite WaitInterval under MQOP_START");
    int size = callbacks[h].max, gen = callbacks[h].gen, max = callbacks[h].max;
    if (size < 0) {
        size = 0;
        for (int i = 0; i < nmsgs; i++) size += msgs[i].q == handles[h].q ? msgs[i].len : 0;
    }
    unsigned char *buffer = calloc(1, (size_t)size + 1);
    int got[3];
    take(h, md, gmo, size, buffer, datalen, 1, got);
    int r = got[0], total = got[1];
    if (r == 2033) {
        if (wait < 0 || (wait == 0 && callbacks[h].told)) {
            free(buffer);
            return -1;
        }
        callbacks[h].told = 1;
    } else if (total < 0 || (r != 0 && r != 2079 && r != 2080)) {
        char why[64];
        snprintf(why, sizeof why, "a delivery whose get answers reason %d", r);
        refuse("MQCTL", why);
    } else {
        callbacks[h].told = 0;
    }
    int gone = total >= 0 && r != 2080 && !(o & (GMO_BROWSE_FIRST | GMO_BROWSE_NEXT | GMO_BROWSE_CURSOR));
    memset(context, 0, sizeof context); /* MQCBC version 1 */
    memcpy(context, "CBC ", 4);
    put32(context + 4, 1);
    put32(context + 8, gone ? 6 : 7); /* MQCBCT_MSG_REMOVED, MQCBCT_MSG_NOT_REMOVED */
    put32(context + 12, h + 1);
    memcpy(context + 16, callbacks[h].area, 4);
    put32(context + 24, comp(r));
    put32(context + 28, r);
    put32(context + 36, total < 0 ? 0 : total);
    put32(context + 40, max < 0 ? got[2] : max);
    char extra[96];
    snprintf(extra, sizeof extra, " len=%d options=%d", total, be32(gmo + 8));
    add_wait(extra, sizeof extra, gmo);
    ev("MQDELIVER", qname(handles[h].q), comp(r), r, extra, buffer, got[2]);
    memcpy(conn, hconn, 4);
    in_consumer = 1;
    fn(conn, md, gmo, total < 0 ? NULL : buffer, context);
    in_consumer = 0;
    if (callbacks[h].gen == gen) memcpy(callbacks[h].area, context + 16, 4);
    free(buffer);
    return gone ? 1 : 0;
}

/* Deliver on the caller, one message a turn, until a consumer stops or suspends the connection, no consumer is left
 * active, or (MQOP_START) there is nothing to deliver. Nothing else fills a queue meanwhile (W2), so a MQOP_START_WAIT
 * with nothing left to call stops the run by name. The twin of QueueManager.deliver. */
static void deliver(const unsigned char *hconn) {
    int turns = 0;
    ask = 0;
    for (;;) {
        if (!any_active()) {
            if (started == 2) started = 0; /* IBM: an implicit MQOP_STOP */
            return;
        }
        int removed = -1, last = last_served; /* -1: no consumer was called */
        for (int i = 1; i <= MAXH && removed < 0; i++) {
            int h = (last + i) % MAXH;
            removed = serve(hconn, h);
            if (removed >= 0) last_served = h;
        }
        if (removed < 0) {
            if (started == 2) refuse("MQCTL", "a MQOP_START_WAIT nothing can end (no producer fills the queues, W2)");
            return;
        }
        if (ask == 1) {
            started = 0;
            return;
        }
        if (ask == 2) {
            held = 1;
            return;
        }
        if (++turns > 10000) refuse("MQCTL", "a delivery of more than 10000 turns that does not end");
    }
}

/* MQCTL (Hconn, Operation, ControlOpts, CompCode, Reason) -- W6, W17 (#11607): START and START_WAIT deliver on the
 * caller; STOP, SUSPEND and RESUME. The twin of QueueManager.mqctl. */
int MQCTL(unsigned char *hconn, unsigned char *operation, unsigned char *ctlopts, unsigned char *cc, unsigned char *rc) {
    (void)ctlopts;
    load("MQCTL");
    int r = hconn_reason(hconn, planned("MQCTL"));
    if (!r) {
        int op = be32(operation), any = 0;
        for (int i = 0; i < MAXH; i++) any |= callbacks[i].state != 0;
        if (op == 1 || op == 2) {
            if (in_consumer) refuse("MQCTL", "a start from inside a consumer (MQRC_ENVIRONMENT_ERROR)");
            if (op == 1 && !batch_mode) refuse("MQCTL", "MQOP_START under CICS");
            if (started) refuse("MQCTL", "a start of a connection that is already started");
            if (!any_active()) r = 2488; /* MQRC_OPERATION_ERROR: no registered, unsuspended consumer (W17) */
            else {
                started = op;
                deliver(hconn);
            }
        } else if (op == 4) {
            if (in_consumer) ask = 1;
            else started = held = 0;
        } else if (op == 65536 || op == 131072) {
            r = any ? 0 : 2448;
            /* a STOP already asked for outranks a suspension, and RESUME cancels only a suspension */
            if (!r && in_consumer) ask = op == 65536 ? (ask == 1 ? 1 : 2) : (ask == 2 ? 0 : ask);
            else if (!r && started) {
                int resumed = op == 131072 && held;
                held = op == 65536;
                if (resumed) deliver(hconn);
            }
        } else r = 2488;
    }
    done(cc, rc, r);
    ev("MQCTL", "", comp(r), r, "", NULL, 0);
    return 0;
}

/* MQSTAT (Hconn, Type, Stat, CompCode, Reason) -- W6 (#11407): MQSTAT_TYPE_ASYNC_ERROR (0) on a version 1 MQSTS. It
 * reports asynchronous puts, which the model refuses (MQPMO_ASYNC_RESPONSE), so CompCode, Reason and the three counts of
 * the MQSTS are zero; its other fields are left alone (assumed). The twin of QueueManager.mqstat. */
int MQSTAT(unsigned char *hconn, unsigned char *type, unsigned char *sts, unsigned char *cc, unsigned char *rc) {
    load("MQSTAT");
    int r = hconn_reason(hconn, planned("MQSTAT"));
    if (!r) {
        if (be32(type) != 0) refuse("MQSTAT", "a Type other than MQSTAT_TYPE_ASYNC_ERROR");
        if (memcmp(sts, "STAT", 4) != 0) refuse("MQSTAT", "an MQSTS whose StrucId is not 'STAT'");
        if (be32(sts + 4) != 1) refuse("MQSTAT", "an MQSTS version other than 1");
        for (int off = 8; off <= 24; off += 4) put32(sts + off, 0);
    }
    done(cc, rc, r);
    ev("MQSTAT", "", comp(r), r, "", NULL, 0);
    return 0;
}

/* MQCRTMH (W6, #11407): only the call that must fail, an MQCMHO whose StrucId is not 'CMHO'; no handle is created. */
int MQCRTMH(unsigned char *hconn, unsigned char *cmho, unsigned char *hmsg, unsigned char *cc, unsigned char *rc) {
    (void)hmsg;
    load("MQCRTMH");
    int r = hconn_reason(hconn, planned("MQCRTMH"));
    if (!r) {
        if (!memcmp(cmho, "CMHO", 4)) refuse("MQCRTMH", "creating a message handle");
        r = 2461; /* MQRC_CMHO_ERROR */
    }
    done(cc, rc, r);
    ev("MQCRTMH", "", comp(r), r, "", NULL, 0);
    return 0;
}

/* The other message-handle verbs: no handle exists, so a run that reaches one stops by name. */
#define MESSAGE_HANDLE_VERB(v) \
    int v(void) { load(#v); refuse(#v, "message handles and properties"); return 0; }
MESSAGE_HANDLE_VERB(MQDLTMH)
MESSAGE_HANDLE_VERB(MQSETMP)
MESSAGE_HANDLE_VERB(MQINQMP)
MESSAGE_HANDLE_VERB(MQDLTMP)
MESSAGE_HANDLE_VERB(MQMHBUF)
MESSAGE_HANDLE_VERB(MQBUFMH)
