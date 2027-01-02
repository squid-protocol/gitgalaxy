/*
 * ggdli.c -- the IMS DL/I database model of the equivalence harness (#4893): what a batch DL/I program (IMS calls its
 * ENTRY 'DLITCBL' with its PCBs; it issues CALL 'CBLTDLI') runs against under GnuCOBOL, which has no IMS. Its Java twin
 * is the det runtime's cobolrt/dli/DetDli.java: the same rules, the same refusals. Register family I
 * (docs/language_status/register/I*.md) states every rule, every assumption and every refusal; the reference is IBM's
 * IMS Application Programming (DL/I calls, SSAs, the DB PCB mask, current position) and IMS Messages and Codes (DL/I
 * status codes).
 *
 *   CALL 'GGDLINIT' USING pcb-1 ... pcb-n      the harness's driver, before it enters the program: binds each DB PCB of
 *                                              the PSB (psb.cfg, in order) to the area passed, and fills its mask
 *   CALL 'CBLTDLI'  USING function pcb io-area [ssa-1 ... ssa-15]   (CEETDLI, #5233: the same list)
 *   CALL 'GGDLIEND'                            the driver, after the program returns: writes each database
 *   CALL 'GGDLIBMP' USING io-pcb pcb-1 ... pcb-n   the driver of a BMP (#5857): IMS passes the I/O PCB first (PSB
 *                                              CMPAT=YES); the DB PCBs are bound as GGDLINIT does, the PSB scheduled
 *
 * Inputs ($GGDLI_DIR, written by tests/tools/equivalence_ims.py from the case's DBD / PSB sources and seed):
 *   dbd.cfg    DBD <name> / SEGM <dbd> <name> <parent name or 0> <bytes> /
 *              FIELD <dbd> <segment> <field> <start> <bytes> <type C|X|P> <S sequence field | - search field>
 *   psb.cfg    PCB <dbd> <procopt> <keylen>, one line per DB PCB in PSB order; GSAM <dbd> <procopt> <record length>
 *              [LARGE: a large format data set, #10046] for a GSAM PCB (#5233), in the same order (the program's USING
 *              lists them as the PSB does)
 *   seed.<dbd> the database in hierarchic sequence: per segment, its 8-byte name and its BYTES of data
 * Output ($GGDLI_OUT/<dbd>.out): each database at the end, in the seed's format; each GSAM database (#5233) the records
 * inserted through its PCB, one record length each, in order.
 * A GSAM PCB (register I5, #5233) is a load-mode output file: ISRT with an I/O area alone appends one fixed-length record (the
 * DBD's RECORD length, taken from the I/O area), status blank. Any other function answers AM (IBM: the call is not
 * compatible with the PCB's processing option, here load); an ISRT with a record search argument (RSA) stops the run by name.
 *
 * Modelled (IMS Messages and Codes, "DL/I status codes"): GU GHU GN GHN GNP GHNP ISRT REPL DLET through a DB PCB, with
 * unqualified SSAs and SSAs qualified by one field (EQ GT LT GE LE NE and their symbolic forms) on a C / X field (a
 * byte comparison) or a P field whose operands both carry the same positive sign (where IMS's packed and logical
 * comparisons agree); status blank, GA, GK, GE, GB, GP, II, DJ, DA, AC, AJ, AK, AD, AM. A DB PCB with PROCOPT L / LS (#5233, load_isrt) takes only ISRT, in hierarchic and key order: LB, LC, LD, LE. Command codes F, L, -, C (the first SSA; GU, GN, ISRT),
 * D and P (on a get) are modelled (#5233, check_codes). Anything else -- the other command codes, the # operator, another function, a call
 * whose answer depends on what this model leaves open (register I5)
 * -- writes "CBLTDLI: ... is not modelled" to stderr and ends the run (exit 98): no proof rests on a guess.
 * Each call returns 0 (RETURN-CODE 0, register I1).
 * A case's fault run may plan a DL/I status on a call (GGDLI_FAULTS, see planned_dli, #5857).
 */
extern int cob_get_num_params(void);      /* libcob: the argument count of the current CALL */
extern void *cob_get_param_data(int num); /* libcob: its argument `num`, from 1 */
extern int cob_get_param_size(int num);   /* libcob: that argument's length in bytes */
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAXSEG 255 /* IBM: a database holds at most 255 segment types */
#define MAXFLD 255 /* IBM: a segment type holds at most 255 fields */
#define MAXDBFLD 1000 /* IBM: and a database at most 1000 */
#define MAXPCB 2500 /* IBM: at most 2500 database PCBs in a PSB (PSBGEN) */
#define MAXAREAS 192 /* GnuCOBOL's, not IBM's: cobc takes at most 192 arguments on a CALL */
#define MAXDB 32767 /* IBM: at most 32767 databases defined in a system (the DMB number is a halfword; APAR PK40245) */
#define MAXSSA 15

typedef struct {
    char name[9];
    int db, parent, bytes, level, key; /* key: the sequence field (index into flds), or -1 */
    int fields; /* how many FIELDs the DBD states on it */
} Segm;
typedef struct {
    char name[9];
    int seg, start, bytes;
    char type;
} Fld;
typedef struct Node {
    int seg;
    unsigned char *data;
    struct Node *parent, *first, *next;
    struct Node *tail; /* load_db only: the last child it appended */
} Node;
enum { POS_START, POS_AT, POS_UNKNOWN };
enum { PAR_NONE, PAR_AT, PAR_UNKNOWN };
typedef struct {
    int db, keylen, sensegs;
    char procopt[5];
    unsigned char *mask;
    int pos;          /* POS_START: before the first segment; POS_AT: on `at`; POS_UNKNOWN: left open (register I3) */
    Node *at;
    int par;          /* parentage: PAR_AT on `parent` */
    Node *parentage;
    Node *hold;       /* the segment a get-hold call returned, until a call on this PCB other than a successful REPL */
    int holdstale;    /* a hold IBM does not state: the next REPL / DLET is refused by name */
    Node *holdpath[MAXSSA]; /* #5233: the segments a D-coded get-hold returned, in I/O area order (nhp 0: only the held one) */
    int holdskip[MAXSSA];   /* command code N, per holdpath entry */
    int nhp;
    int load;         /* #5233: PROCOPT L / LS on a DB PCB (load mode): ISRT only, in hierarchic and key order */
    Node *loadlast;   /* the segment the last successful load ISRT inserted */
    int gsam;         /* #5233: a GSAM PCB (load mode): db is -1, `out` collects the records ISRT appended */
    int reclen;
    int large;        /* #10046: a GSAM PCB on a large format data set */
    char dbname[9];
    unsigned char *out;
    size_t outlen;
    int prevknown;    /* `at` is the previous segment for GA / GK */
    int tp;           /* #4893 (I7): IMS TM PCB (I/O PCB or Alternate TP PCB) */
    int is_io;        /* 1 only for the I/O PCB */
    int modifiable;   /* 1 for a modifiable Alternate TP PCB (TPPCB *) */
    char tp_dest[9];
    char tp_mod[9];
    unsigned char **tp_buf;
    int *tp_len;
    int tp_nbuf, tp_cap;
} Pcb;
typedef struct {
    int is_spa;
    char dest[9], mod[9];
    unsigned char *spa;
    int spa_len;
    unsigned char **segs;
    int *lens;
    int nsegs;
} TmMsg;
typedef struct {
    char name[9];
    Node root; /* a virtual node: its children are the root segments */
} Db;

static Segm *segs; /* the segment types, fields and databases of the run: grown as dbd.cfg states them (#10081) */
static Fld *flds;
static Db *dbs;
static int capseg, capfld, capdb;
static Pcb pcbs[MAXPCB];
static Pcb io_pcb; /* #4893 (I7): bound by GGDLIBMP for IMS TM message calls */
static int has_io_pcb;
static TmMsg *tm_in, *tm_out;
static int n_tm_in, cap_tm_in, n_tm_out, cap_tm_out;
static int tm_next, tm_cur = -1, tm_seg, tm_seq, tm_in_spa, tm_present;
static int nseg, nfld, ndb, npcb, loaded, refused;
static int bmp; /* 1 in a BMP entered by GGDLIBMP: PCB numbers of an EXEC DLI count the I/O PCB (#5857) */

static void refuse(const char *what) {
    fprintf(stderr, "CBLTDLI: %s is not modelled\n", what);
    refused = 1; /* a refused run writes no database (the atexit dump of an EXEC DLI task) */
    exit(98);
}

/* Room for one more entry after the `used` of a table, the new ones zeroed. No pointer into a table outlives load(). */
static void *grow(void *table, int used, int *cap, size_t size) {
    if (used < *cap) return table;
    int more = *cap ? *cap * 2 : 64;
    char *t = realloc(table, more * size);
    if (!t) refuse("a database configuration there is no storage for");
    memset(t + *cap * size, 0, (more - *cap) * size);
    *cap = more;
    return t;
}

static void name8(char *out, const unsigned char *in) {
    memcpy(out, in, 8);
    out[8] = 0;
    for (int i = 7; i >= 0 && out[i] == ' '; i--) out[i] = 0;
}

static int find_seg(int db, const char *name) {
    for (int i = 0; i < nseg; i++)
        if (segs[i].db == db && !strcmp(segs[i].name, name)) return i;
    return -1;
}

static int find_fld(int seg, const char *name) {
    for (int i = 0; i < nfld; i++)
        if (flds[i].seg == seg && !strcmp(flds[i].name, name)) return i;
    return -1;
}

static FILE *open_in(const char *file) {
    const char *dir = getenv("GGDLI_DIR");
    if (!dir) dir = getenv("GGCICS_DIR"); /* a CICS task: the scenario's directory holds the stated databases */
    char path[4096];
    if (!dir) refuse("a run with no database stated (GGDLI_DIR)");
    snprintf(path, sizeof path, "%s/%s", dir, file);
    return fopen(path, "rb");
}

static int key_cmp(const Node *a, const unsigned char *kb) {
    const Fld *k = &flds[segs[a->seg].key];
    return memcmp(a->data + k->start - 1, kb, k->bytes);
}

/* #11427 (I9): a segment with no sequence field has twins in the order they were loaded (the seed's); nothing here can place
 * a new one among them, replace or delete one, so every write path refuses. */
static void need_key(int seg) {
    if (segs[seg].key < 0) refuse("an ISRT, REPL or DLET of a segment with no sequence field (twin order is the load order: read-only)");
}

/* A child in its place: after the twins of earlier segment types (DBD order), among its own twins in key order. */
static void link_child(Node *parent, Node *n) {
    Node **p = &parent->first;
    const Fld *k = &flds[segs[n->seg].key];
    while (*p && ((*p)->seg < n->seg || ((*p)->seg == n->seg && key_cmp(*p, n->data + k->start - 1) < 0)))
        p = &(*p)->next;
    n->next = *p;
    *p = n;
    n->parent = parent;
}

static void load_db(int d) {
    char file[64];
    snprintf(file, sizeof file, "seed.%s", dbs[d].name);
    FILE *f = open_in(file);
    if (!f) return; /* no seed: an empty database */
    Node **last = calloc(nseg + 1, sizeof *last); /* per segment type, the last one read */
    if (!last) refuse("a database configuration there is no storage for");
    unsigned char nm[8];
    while (fread(nm, 1, 8, f) == 8) {
        char name[9];
        name8(name, nm);
        int s = find_seg(d, name);
        if (s < 0) refuse("a seed segment the DBD does not define");
        Node *n = calloc(1, sizeof *n);
        n->seg = s;
        n->data = malloc(segs[s].bytes);
        if (fread(n->data, 1, segs[s].bytes, f) != (size_t)segs[s].bytes) refuse("a truncated seed");
        Node *parent = segs[s].parent < 0 ? &dbs[d].root : last[segs[s].parent];
        if (!parent) refuse("a seed segment before its parent");
        /* the seed must already be in hierarchic sequence: appended, it lands last among its parent's children */
        Node *prev = parent->tail; /* #11193: kept, not walked to: a walk per segment made a large load quadratic */
        if (prev && (prev->seg > s || (prev->seg == s && segs[s].key >= 0 && key_cmp(prev, n->data + flds[segs[s].key].start - 1) >= 0)))
            refuse("a seed not in hierarchic sequence (twins in byte order of their keys)");
        n->parent = parent;
        if (prev)
            prev->next = n;
        else
            parent->first = n;
        parent->tail = n;
        last[s] = n;
        for (int c = 0; c < nseg; c++)
            if (segs[c].db == d && segs[c].level > segs[s].level) last[c] = NULL;
    }
    free(last);
    fclose(f);
}

static void load(void) {
    if (loaded) return;
    loaded = 1;
    FILE *f = open_in("dbd.cfg");
    if (!f) refuse("a run with no dbd.cfg");
    char line[512], a[64], b[64], c[64], e[64], g[8], h[8];
    int x, y, dbsegs = 0, dbflds = 0; /* the segment types and fields of the DBD being read */
    while (fgets(line, sizeof line, f)) {
        if (sscanf(line, "DBD %63s", a) == 1) {
            dbsegs = 0;
            dbflds = 0;
            if (ndb == MAXDB) refuse("more than 32767 databases");
            dbs = grow(dbs, ndb, &capdb, sizeof *dbs);
            snprintf(dbs[ndb].name, 9, "%.8s", a);
            dbs[ndb].root.seg = -1;
            ndb++;
        } else if (sscanf(line, "SEGM %63s %63s %63s %d", a, b, c, &x) == 4) {
            if (dbsegs++ == MAXSEG) refuse("more than 255 segment types in a database");
            segs = grow(segs, nseg, &capseg, sizeof *segs);
            Segm *s = &segs[nseg];
            s->db = ndb - 1;
            snprintf(s->name, 9, "%.8s", b);
            s->bytes = x;
            s->key = -1;
            s->fields = 0;
            s->parent = strcmp(c, "0") ? find_seg(ndb - 1, c) : -1;
            s->level = s->parent < 0 ? 1 : segs[s->parent].level + 1;
            nseg++;
        } else if (sscanf(line, "FIELD %63s %63s %63s %d %d %7s %7s", a, b, e, &x, &y, g, h) == 7) {
            int of = find_seg(ndb - 1, b);
            if (of < 0) refuse("a FIELD on a segment the DBD does not define");
            if (segs[of].fields++ == MAXFLD) refuse("more than 255 fields in a segment type");
            if (dbflds++ == MAXDBFLD) refuse("more than 1000 fields in a database");
            flds = grow(flds, nfld, &capfld, sizeof *flds);
            Fld *fl = &flds[nfld];
            fl->seg = of;
            snprintf(fl->name, 9, "%.8s", e);
            fl->start = x;
            fl->bytes = y;
            fl->type = g[0];
            if (h[0] == 'S') segs[fl->seg].key = nfld;
            nfld++;
        }
    }
    fclose(f);
    /* #11427 (I9): a segment with no sequence field is read-only here: every write path refuses it (need_key) */
    for (int d = 0; d < ndb; d++) load_db(d);
}

static void put_fullword(unsigned char *p, int v) {
    p[0] = (unsigned char)(v >> 24);
    p[1] = (unsigned char)(v >> 16);
    p[2] = (unsigned char)(v >> 8);
    p[3] = (unsigned char)v;
}

typedef unsigned char *P;

/* The PSB's DB PCBs (psb.cfg, in order) into pcbs[], masks unbound; a PSB read again starts afresh (EXEC DLI SCHD). */
static void read_psb(void) {
    FILE *f = open_in("psb.cfg");
    if (!f) refuse("a run with no psb.cfg");
    char line[256], a[64], b[64], kind[8], fmt[64], more[2];
    int k;
    npcb = 0;
    while (fgets(line, sizeof line, f)) {
        int n = sscanf(line, "%7s %63s %63s %d %63s %1s", kind, a, b, &k, fmt, more);
        if (n >= 2 && !strcmp(kind, "TPPCB")) {
            if (npcb == MAXPCB) refuse("more than 2500 database PCBs in a PSB");
            Pcb *p = &pcbs[npcb];
            memset(p, 0, sizeof *p);
            p->db = -1;
            p->tp = 1;
            p->modifiable = !strcmp(a, "*");
            if (!p->modifiable) snprintf(p->tp_dest, 9, "%.8s", a);
            npcb++;
            continue;
        }
        if (n < 4) continue;
        int gsam = !strcmp(kind, "GSAM");
        if (!gsam && strcmp(kind, "PCB")) continue;
        if (npcb == MAXPCB) refuse("more than 2500 database PCBs in a PSB");
        Pcb *p = &pcbs[npcb];
        memset(p, 0, sizeof *p);
        p->db = -1;
        snprintf(p->procopt, 5, "%.4s", b);
        if (gsam) {
            if (strcmp(p->procopt, "LS")) { /* a read puts an RSA in the mask's key feedback area: not modelled */
                char what[64];
                snprintf(what, sizeof what, "a GSAM PCB with PROCOPT %s (only LS, load mode)", p->procopt);
                refuse(what);
            }
            for (int i = 0; i < npcb; i++)
                if (!strcmp(pcbs[i].dbname, a)) refuse("two GSAM PCBs on one database");
            if (n > 4 && !(n == 5 && !strcmp(fmt, "LARGE"))) refuse("a GSAM data set format other than LARGE");
            p->large = n == 5;
            p->gsam = 1;
            p->reclen = k;
            snprintf(p->dbname, 9, "%.8s", a);
            npcb++;
            continue;
        }
        for (int d = 0; d < ndb; d++)
            if (!strcmp(dbs[d].name, a)) p->db = d;
        p->keylen = k;
        p->load = !strcmp(p->procopt, "L") || !strcmp(p->procopt, "LS");
        for (int s = 0; s < nseg; s++)
            if (segs[s].db == p->db) p->sensegs++;
        npcb++;
    }
    fclose(f);
}

/* The mask of a PCB with no position: DBD name, level 00, status blank, PROCOPT, sensitive segments, empty key feedback
 * (a GSAM PCB's key feedback length is 12, large format 16, register I4) */
static void init_mask(Pcb *p) {
    memset(p->mask, ' ', 36);
    const char *nm = p->gsam ? p->dbname : dbs[p->db].name;
    memcpy(p->mask, nm, strlen(nm));
    /* GSAM: at scheduling the segment name is the database type (register I4); the level stays blank (register I5) */
    if (p->gsam) memcpy(p->mask + 20, "GSAM", 4);
    else memcpy(p->mask + 8, "00", 2);
    memcpy(p->mask + 12, p->procopt, strlen(p->procopt));
    put_fullword(p->mask + 16, 0);
    put_fullword(p->mask + 28, p->gsam ? (p->large ? 16 : 12) : 0); /* GSAM: 12, a large format data set 16 */
    put_fullword(p->mask + 32, p->sensegs);
    memset(p->mask + 36, 0, p->keylen);
    p->pos = POS_START;
    p->par = PAR_NONE;
}

int GGDLINIT(void) { /* its arguments are read from libcob: a PSB's PCB count is not fixed */
    load();
    read_psb();
    if (npcb > MAXAREAS) refuse("an entry of more than 192 PCB areas");
    if (cob_get_num_params() != npcb) refuse("an entry whose USING does not list one area per PCB of the PSB");
    for (int i = 0; i < npcb; i++) {
        pcbs[i].mask = cob_get_param_data(i + 1);
        init_mask(&pcbs[i]);
    }
    return 0;
}

/* ---- IMS TM helpers (register I7, #4893) ---------------------------------------------------------------------- */
static int tm_unhex(const char *h, unsigned char **out) {
    int n = (int)strlen(h) / 2;
    unsigned char *buf = malloc(n > 0 ? (size_t)n : 1);
    for (int i = 0; i < n; i++) {
        unsigned v = 0;
        sscanf(h + 2 * i, "%2x", &v);
        buf[i] = (unsigned char)v;
    }
    *out = buf;
    return n;
}

static void init_tp_mask(Pcb *p, int len) {
    int n = p->is_io ? (len < 36 ? len : 36) : 12;
    memset(p->mask, ' ', (size_t)n);
    if (p->tp_dest[0]) memcpy(p->mask, p->tp_dest, strlen(p->tp_dest));
    if (p->is_io && len >= 24) {
        put_fullword(p->mask + 12, 0);
        put_fullword(p->mask + 16, 0);
        put_fullword(p->mask + 20, 0);
    }
}

static void load_tm(void) {
    n_tm_in = n_tm_out = tm_next = tm_seg = tm_seq = tm_in_spa = tm_present = 0;
    tm_cur = -1;
    FILE *f = open_in("tm.in");
    if (!f) return;
    tm_present = 1;
    static char line[65536];
    while (fgets(line, sizeof line, f)) {
        char *tok = strtok(line, " \t\r\n");
        if (!tok || (strcmp(tok, "MSG") != 0 && strcmp(tok, "SPA") != 0)) continue;
        int is_spa = strcmp(tok, "SPA") == 0;
        char *dest = strtok(NULL, " \t\r\n");
        char *mod = strtok(NULL, " \t\r\n");
        if (!dest || !mod) continue;
        tm_in = grow(tm_in, n_tm_in, &cap_tm_in, sizeof *tm_in);
        TmMsg *m = &tm_in[n_tm_in++];
        memset(m, 0, sizeof *m);
        m->is_spa = is_spa;
        if (strcmp(dest, "-") != 0) snprintf(m->dest, 9, "%.8s", dest);
        if (strcmp(mod, "-") != 0) snprintf(m->mod, 9, "%.8s", mod);
        if (is_spa) {
            char *sh = strtok(NULL, " \t\r\n");
            if (sh) m->spa_len = tm_unhex(sh, &m->spa);
        }
        int scap = 0;
        char *hx;
        while ((hx = strtok(NULL, " \t\r\n")) != NULL) {
            if (m->nsegs == scap) {
                scap = scap ? scap * 2 : 4;
                m->segs = realloc(m->segs, (size_t)scap * sizeof *m->segs);
                m->lens = realloc(m->lens, (size_t)scap * sizeof *m->lens);
            }
            m->lens[m->nsegs] = tm_unhex(hx, &m->segs[m->nsegs]);
            m->nsegs++;
        }
    }
    fclose(f);
}

static void flush_tp(Pcb *p) {
    if (!p || !p->tp_nbuf) return;
    tm_out = grow(tm_out, n_tm_out, &cap_tm_out, sizeof *tm_out);
    TmMsg *m = &tm_out[n_tm_out++];
    memset(m, 0, sizeof *m);
    snprintf(m->dest, 9, "%.8s", p->tp_dest);
    snprintf(m->mod, 9, "%.8s", p->tp_mod);
    m->segs = p->tp_buf;
    m->lens = p->tp_len;
    m->nsegs = p->tp_nbuf;
    p->tp_buf = NULL;
    p->tp_len = NULL;
    p->tp_nbuf = p->tp_cap = 0;
    p->tp_mod[0] = '\0';
    tm_present = 1;
}

static void flush_all_tp(void) {
    if (has_io_pcb) flush_tp(&io_pcb);
    for (int i = 0; i < npcb; i++)
        if (pcbs[i].tp) flush_tp(&pcbs[i]);
}

/* A BMP / MPP driver (#5857, I7, twin of DetDli.enterBmp): arg 1 is the I/O PCB, the rest alt/DB PCBs in PSB order. */
static int scheduled;
int GGDLIBMP(void) {
    load();
    read_psb();
    if (npcb + 1 > MAXAREAS) refuse("an entry of more than 192 PCB areas"); /* the I/O PCB is one */
    if (cob_get_num_params() != npcb + 1) refuse("a BMP whose USING does not list the I/O PCB and one area per PCB of the PSB");
    memset(&io_pcb, 0, sizeof io_pcb);
    io_pcb.db = -1;
    io_pcb.tp = 1;
    io_pcb.is_io = 1;
    io_pcb.mask = cob_get_param_data(1);
    has_io_pcb = 1;
    if (cob_get_param_size(1) >= 36) init_tp_mask(&io_pcb, (int)cob_get_param_size(1));
    for (int i = 0; i < npcb; i++) {
        pcbs[i].mask = cob_get_param_data(i + 2);
        if (pcbs[i].tp) init_tp_mask(&pcbs[i], 12);
        else init_mask(&pcbs[i]);
    }
    load_tm();
    bmp = 1;
    scheduled = 1;
    return 0;
}

static void dump_node(FILE *f, const Node *n) {
    for (const Node *c = n->first; c; c = c->next) {
        char nm[8];
        memset(nm, ' ', 8);
        memcpy(nm, segs[c->seg].name, strlen(segs[c->seg].name));
        fwrite(nm, 1, 8, f);
        fwrite(c->data, 1, segs[c->seg].bytes, f);
        dump_node(f, c);
    }
}

static void write_dbs(void) {
    const char *out = getenv("GGDLI_OUT");
    if (!out) out = getenv("GGCICS_OUT");
    if (!out) return;
    load();
    for (int d = 0; d < ndb; d++) {
        char path[4096];
        snprintf(path, sizeof path, "%s/%s.out", out, dbs[d].name);
        FILE *f = fopen(path, "wb");
        if (!f) refuse("an unwritable GGDLI_OUT");
        dump_node(f, &dbs[d].root);
        fclose(f);
    }
    for (int i = 0; i < npcb; i++) { /* #5233: each GSAM database, the records its PCB took */
        if (!pcbs[i].gsam) continue;
        char path[4096];
        snprintf(path, sizeof path, "%s/%s.out", out, pcbs[i].dbname);
        FILE *f = fopen(path, "wb");
        if (!f) refuse("an unwritable GGDLI_OUT");
        if (pcbs[i].outlen) fwrite(pcbs[i].out, 1, pcbs[i].outlen, f);
        fclose(f);
    }
    flush_all_tp();
    if (tm_present) {
        char path[4096];
        snprintf(path, sizeof path, "%s/tm.out", out);
        FILE *f = fopen(path, "w");
        if (!f) refuse("an unwritable GGDLI_OUT");
        for (int i = 0; i < n_tm_out; i++) {
            if (tm_out[i].is_spa) {
                fprintf(f, "SPA %s ", tm_out[i].dest[0] ? tm_out[i].dest : "-");
                for (int k = 0; k < tm_out[i].spa_len; k++) fprintf(f, "%02X", tm_out[i].spa[k]);
                fputc('\n', f);
                continue;
            }
            fprintf(f, "OUT %s %s", tm_out[i].dest[0] ? tm_out[i].dest : "-", tm_out[i].mod[0] ? tm_out[i].mod : "-");
            for (int j = 0; j < tm_out[i].nsegs; j++) {
                fputc(' ', f);
                for (int k = 0; k < tm_out[i].lens[j]; k++) fprintf(f, "%02X", tm_out[i].segs[j][k]);
            }
            fputc('\n', f);
        }
        fclose(f);
    }
}

static int scheduled_once;
static void write_dbs_unless_refused(void) {
    if (!refused) write_dbs();
}

int GGDLIEND(void) {
    write_dbs();
    return 0;
}

/* ---- the database's hierarchic sequence ---------------------------------------------------------------------- */
static Node *next_in_seq(Node *n) {
    if (n->first) return n->first;
    while (n) {
        if (n->next) return n->next;
        n = n->parent;
    }
    return NULL;
}

static Node *db_first(int d) { return dbs[d].root.first; }

static int descends(const Node *n, const Node *anc) {
    for (const Node *p = n->parent; p; p = p->parent)
        if (p == anc) return 1;
    return 0;
}

static Node *last_in_subtree(Node *n) {
    while (n->first) {
        Node *c = n->first;
        while (c->next) c = c->next;
        n = c;
    }
    return n;
}

/* segment type t is `anc` or below it */
static int descends_type(int t, int anc) {
    for (; t >= 0; t = segs[t].parent)
        if (t == anc) return 1;
    return 0;
}

static Node *ancestor_of_type(Node *n, int seg) {
    for (; n && n->parent; n = n->parent)
        if (n->seg == seg) return n;
    return NULL;
}

/* ---- SSAs ------------------------------------------------------------------------------------------------------ */
#define MAX_QUALS 1024 /* IBM: "a maximum of 1024 qualification statements on a call" (#4893) */
typedef struct {
    int fld, op; /* op 0 EQ 1 GT 2 LT 3 GE 4 LE 5 NE */
    const unsigned char *value;
    int or_; /* #5233: joined to the statement before by OR (else AND); unused on the first */
} Term;
typedef struct {
    int first, last, par, path, enq, up, vee, norepl; /* command codes F, L, P, D, Q, U, V and N (#5233) */
    Node *anchor; /* U / V: the node at this level on the current position (set per call by get) */
    const unsigned char *cat; /* command code C (#5233): the concatenated key in the parentheses, else NULL */
    int npre, pre[MAXSSA]; /* #4893: C after unqualified D SSAs: the segment types of those SSAs */
    int seg, fld, op; /* fld -1: unqualified; the first statement (terms[0]) is mirrored here */
    const unsigned char *value;
    int nterms;
    Term *terms; /* into quals: the call's statements, this SSA's in a row */
} Ssa;

static Term quals[MAX_QUALS]; /* refilled by each parse_ssas; static, so an Ssa stays small on the stack */

static const char *OPS[][3] = {{"EQ", " =", "= "}, {"GT", " >", "> "}, {"LT", " <", "< "},
                               {"GE", ">=", "=>"}, {"LE", "<=", "=<"}, {"NE", "\xac=", "=\xac"}};

/* The bytes of a concatenated key down to a segment type (#5233, command code C). */
static int cat_length(int seg) {
    int len = 0;
    for (int t = seg; t >= 0; t = segs[t].parent) {
        if (segs[t].key < 0) refuse("the command code C on a segment with no sequence field");
        len += flds[segs[t].key].bytes;
    }
    return len;
}

/* Command code C (#5233): the concatenated key becomes one SSA per level, qualified EQ on that level's key; the
 * SSAs after it, for lower levels, stay as passed (#4893). */
static int expand_cat(Ssa *s, int k) {
    static Term catterms[MAXSSA]; /* not quals: the later SSAs' statements are there */
    if (!k || !s[0].cat) return k;
    int path[MAXSSA], depth = 0;
    for (int t = s[0].seg; t >= 0; t = segs[t].parent) {
        if (depth == MAXSSA) refuse("more than 15 SSAs");
        path[depth++] = t;
    }
    if (depth + k - 1 > MAXSSA) refuse("more than 15 SSAs");
    Ssa src = s[0];
    const unsigned char *at = src.cat;
    memmove(&s[depth], &s[1], (size_t)(k - 1) * sizeof *s);
    for (int i = 0; i < depth; i++) {
        Ssa *x = &s[i];
        int t = path[depth - 1 - i];
        memset(x, 0, sizeof *x); /* s[1..] is stale stack from the call before */
        x->seg = t;
        x->fld = segs[t].key;
        x->op = 0;
        x->value = at;
        x->nterms = 1;
        x->terms = &catterms[i]; /* a C SSA parsed no statement */
        x->terms[0].fld = x->fld;
        x->terms[0].op = 0;
        x->terms[0].value = at;
        x->terms[0].or_ = 0;
        at += flds[x->fld].bytes;
    }
    for (int j = 0; j < src.npre; j++)
        for (int i = 0; i < depth; i++)
            if (s[i].seg == src.pre[j]) s[i].path = 1; /* #4893: PATIENT *D then ILLNESS *C(key): the path call returns PATIENT too */
    s[0].cat = src.cat; /* a GNP reads the levels at and above its parent from position (#4893) */
    s[depth - 1].par = src.par;
    s[depth - 1].path = src.path; /* #4893: D on the C SSA codes the C segment's own level */
    s[depth - 1].first = src.first;
    s[depth - 1].norepl = src.norepl; /* #4893: N beside D on the C SSA (a get-hold) leaves the C segment out of the path REPL */
    return depth + k - 1;
}

/* The SSAs of a call: 0, or the status code that rejects them. */
static const char *parse_ssas(int db, unsigned char **raw, int n, Ssa *out) {
    int used = 0; /* qualification statements on this call */
    for (int i = 0; i < n; i++) {
        char nm[9];
        name8(nm, raw[i]);
        memset(&out[i], 0, sizeof out[i]); /* the caller's stack: no field (anchor too) may be read as left there */
        out[i].seg = find_seg(db, nm);
        out[i].fld = -1;
        if (out[i].seg < 0) return "AC";
        unsigned char q = raw[i][8];
        if (q == ' ') continue;
        const unsigned char *at = raw[i] + 9;
        if (q == '*') {
            /* #5233: command codes, each one of A-Z 0-9 or '-', then '(' or a blank; F, L, P, C, D, N, Q, U, V and - are modelled */
            while ((*at >= 'A' && *at <= 'Z') || (*at >= '0' && *at <= '9') || *at == '-') {
                if (*at == 'F')
                    out[i].first = 1;
                else if (*at == 'L')
                    out[i].last = 1;
                else if (*at == 'P')
                    out[i].par = 1;
                else if (*at == 'D')
                    out[i].path = 1;
                else if (*at == 'N')
                    out[i].norepl = 1;
                else if (*at == 'Q')
                    out[i].enq = 1; /* #5233: enqueue; no effect with one program, checked in check_codes */
                else if (*at == 'U')
                    out[i].up = 1;
                else if (*at == 'V')
                    out[i].vee = 1;
                else if (*at == 'C')
                    out[i].cat = at; /* the key itself is placed below */
                else if (*at != '-') {
                    char what[40];
                    snprintf(what, sizeof what, "the command code %c", *at);
                    refuse(what);
                }
                at++;
            }
            if (*at != ' ' && *at != '(') return "AJ";
            if (*at == ' ' && out[i].cat) return "AJ";
            if (*at == ' ') continue;
            at++;
            if (out[i].cat) {
                /* #5233: command code C, SEG*C(concatenated key): the keys from the root down to this segment */
                int len = cat_length(out[i].seg);
                if (at[len] != ')') return "AJ";
                out[i].cat = at;
                continue;
            }
        } else if (q != '(')
            return "AJ";
        out[i].terms = &quals[used];
        for (;;) {
            if (used == MAX_QUALS) refuse("more than 1024 qualification statements on a call");
            Term *m = &out[i].terms[out[i].nterms];
            name8(nm, at);
            m->fld = find_fld(out[i].seg, nm);
            if (m->fld < 0) return "AK";
            m->op = -1;
            for (int o = 0; o < 6; o++)
                for (int v = 0; v < 3; v++)
                    if (!memcmp(at + 8, OPS[o][v], 2)) m->op = o;
            if (m->op < 0) return "AJ";
            m->value = at + 10;
            unsigned char end = at[10 + flds[m->fld].bytes];
            char t = flds[m->fld].type;
            int bool_op = end == '&' || end == '*' || end == '+' || end == '|';
            if (t != 'C' && t != 'X' && t != 'P' && (end == ')' || bool_op))
                refuse("a qualification on a field of a type other than C, X or P");
            out[i].nterms++;
            used++;
            if (end == ')') break;
            if (end == '#') refuse("a boolean SSA with the independent AND operator (#)");
            if (!bool_op) return "AJ";
            out[i].terms[out[i].nterms].or_ = end == '+' || end == '|';
            at += 11 + flds[m->fld].bytes;
        }
        out[i].fld = out[i].terms[0].fld;
        out[i].op = out[i].terms[0].op;
        out[i].value = out[i].terms[0].value;
    }
    return 0;
}

/* #4893: any SSA of the call carries D (a path call) */
static int has_path(const Ssa *s, int k) {
    for (int i = 0; i < k; i++)
        if (s[i].path) return 1;
    return 0;
}

/* #4893: any SSA after the first carries L */
static int has_last_low(const Ssa *s, int k) {
    for (int i = 1; i < k; i++)
        if (s[i].last) return 1;
    return 0;
}

/* #4893: any SSA of the call carries U or V (the current position qualifies it: #5233) */
static int has_uv(const Ssa *s, int k) {
    for (int i = 0; i < k; i++)
        if (s[i].up || s[i].vee) return 1;
    return 0;
}

/* Command code C after unqualified D SSAs (#4893; IBM IMS 15.4 APIs, "C command code": "To return segments to your program in the
 * path to the segment specified by the concatenated key, you can use unqualified SSA containing the D command code", e.g. PATIENT *D
 * then ILLNESS *C(key)). On a GU / GHU / GN / GHN / GNP / GHNP the leading D SSAs are folded into the C SSA: each names one of the C segment's
 * ancestors, in hierarchic order, with no other code and no qualification; expand_cat then marks those levels D. Any other C that
 * is not first stays refused by check_codes. */
static int fold_path_before_cat(const char *fn, Ssa *s, int k) {
    int c = -1;
    for (int i = 0; i < k && c < 0; i++)
        if (s[i].cat) c = i;
    if (c <= 0 || !(!strncmp(fn, "GU", 2) || !strncmp(fn, "GHU", 3) || !strncmp(fn, "GN  ", 4) || !strncmp(fn, "GHN ", 4) ||
          !strncmp(fn, "GNP ", 4) || !strncmp(fn, "GHNP", 4)))
        return k;
    int anc[MAXSSA], n = 0;
    for (int t = segs[s[c].seg].parent; t >= 0; t = segs[t].parent) {
        if (n == MAXSSA) return k;
        anc[n++] = t;
    }
    int pre[MAXSSA], from = n; /* anc runs from the parent up: walk it from the root down */
    for (int i = 0; i < c; i++) {
        const Ssa *x = &s[i];
        if (x->fld >= 0 || !x->path || x->par || x->first || x->last || x->enq || x->up || x->vee || x->norepl) return k;
        int at = -1;
        for (int j = from - 1; j >= 0; j--)
            if (anc[j] == x->seg) {
                at = j;
                break;
            }
        if (at < 0) return k;
        from = at;
        pre[i] = x->seg;
    }
    Ssa src = s[c];
    memmove(&s[1], &s[c + 1], (size_t)(k - c - 1) * sizeof *s);
    s[0] = src;
    s[0].npre = c;
    memcpy(s[0].pre, pre, (size_t)c * sizeof *pre);
    return k - c;
}

/* Command codes (#5233): Q on a get (no effect: one program, so no other program to wait for); F and L on a GU / GHU or an ISRT (a unique sequence field: no effect on ISRT, and F none on GU,
 * which starts from the first twin); L only as the last SSA, or on a GU before it too, below the root (also on a GN or GNP: U or V beside it too; qualified too, but not on an ISRT; on a GNP only below the root, on a GU / GN at the root IBM disregards it). C on the first SSA of a GU, GN or ISRT,
 * not an ISRT's object segment, no other command code beside it in a longer list (IBM IMS 13 APIs, "C command code",
 * pp. 213-215). Anything else is refused. */
static void check_codes(const char *fn, const Ssa *s, int k) {
    int gu = !strncmp(fn, "GU", 2) || !strncmp(fn, "GHU", 3), is = !strncmp(fn, "ISRT", 4);
    int gn = !strncmp(fn, "GN  ", 4) || !strncmp(fn, "GHN ", 4);
    int is_gnp = !strncmp(fn, "GNP ", 4) || !strncmp(fn, "GHNP", 4);
    if (k > 1 && s[0].cat)
        for (int i = 0; i < k; i++)
            if ((s[i].par && i > 0 && !(gu || gn || is_gnp || is)) || (s[i].first && !(gu || is)) || (s[i].last && i > 0 && !(gu || is || gn || is_gnp)) || (s[i].path && i > 0 && !(gu || gn || is_gnp || is)) || (s[i].enq && is) || ((s[i].up || s[i].vee) && i > 0 && !(gu || gn || is_gnp || (is && i < k - 1)))) /* #4893: L, P, Q, U and V on the C SSA of a get are accepted, F too on a GU and an ISRT, U and V on a lower SSA of a get or an ISRT's parent */
                refuse("the command code C beside another SSA with a command code");
    for (int i = 0; i < k; i++) {
        /* #4893: L beside C on the C SSA of a get or ISRT is accepted (lower SSAs may follow): every key is unique, so the last twin that satisfies it is the only one */
        if (s[i].cat && (!(gu || gn || is_gnp || is) || i != 0))
            refuse("the command code C other than on the first SSA of a GU, GN, GNP or ISRT");
        if (s[i].cat && is && k == 1) refuse("the command code C on an ISRT's object segment"); /* IBM: unqualified */
        if (s[i].path && fn[0] != 'G' && !is) { /* D on an ISRT is the path insert (#5233) */
            char what[40];
            snprintf(what, sizeof what, "the command code D on a %.4s", fn);
            refuse(what);
        }
        if (s[i].norepl && (fn[0] != 'G' || fn[1] != 'H' || !s[i].path)) {
            char what[64];
            snprintf(what, sizeof what, "the command code N other than with D on a get-hold call (%.4s)", fn);
            refuse(what);
        }
        if (s[i].enq && fn[0] != 'G') { /* #5233: Q (enqueue) is modelled on the gets, where it changes nothing */
            char what[40];
            snprintf(what, sizeof what, "the command code Q on a %.4s", fn);
            refuse(what);
        }
        if ((s[i].up || s[i].vee) && fn[0] != 'G' && !(is && (s[i].cat || (s[0].cat && i > 0 && i < k - 1 && !has_path(s, k) && !has_last_low(s, k))))) { /* #4893: U / V on a lower parent SSA after an ISRT's C: the position qualifies that level */ /* #4893: U / V on an ISRT's C SSA (Table 57 allows them on ISRT): ignored, the C SSA is qualified */
            char what[48];
            snprintf(what, sizeof what, "the command code %c on a %.4s", s[i].up ? 'U' : 'V', fn);
            refuse(what);
        }
        if (s[i].par && !(gu || gn || is || !strncmp(fn, "GNP ", 4) || !strncmp(fn, "GHNP", 4))) {
            char what[40];
            snprintf(what, sizeof what, "the command code P on a %.4s", fn);
            refuse(what);
        }
        if (s[i].first && !gu && !is) {
            char what[40];
            snprintf(what, sizeof what, "the command code F on a %.4s", fn);
            refuse(what);
        }
        /* #4893: a qualified L takes the last twin that satisfies the qualification, on a GU, GN or GNP below the root */
        if (s[i].last && !s[i].cat && (!(gu || is || gn || is_gnp) || (i != k - 1 && !(gu || ((gn || is_gnp) && !has_uv(s, k))) && !is) || (is_gnp && segs[s[i].seg].parent < 0) || (s[i].fld >= 0 && is && i == k - 1)))
            refuse("the command code L other than on an SSA of a GU or an ISRT's parent, on the last SSA of a GN or ISRT (qualified only on a get) or of a GNP (below the root)");
    }
}

static int packed_sign(const unsigned char *p, int n) {
    for (int i = 0; i < n; i++) {
        if ((p[i] >> 4) > 9) return -1;
        if (i < n - 1 && (p[i] & 15) > 9) return -1;
    }
    return p[n - 1] & 15;
}

static int term_holds(const Node *n, const Term *m) {
    const Fld *f = &flds[m->fld];
    const unsigned char *a = n->data + f->start - 1;
    if (f->type == 'P') {
        int sa = packed_sign(a, f->bytes), sb = packed_sign(m->value, f->bytes);
        if (sa < 0 || sb < 0 || sa != sb || (sa != 0xC && sa != 0xF))
            refuse("a P-field qualification on operands that are not both valid with one positive sign");
    }
    int c = memcmp(a, m->value, f->bytes);
    switch (m->op) {
    case 0: return c == 0;
    case 1: return c > 0;
    case 2: return c < 0;
    case 3: return c >= 0;
    case 4: return c <= 0;
    default: return c != 0;
    }
}

/* IBM: statements joined by AND form a set, and the SSA holds when any set does. Every statement is evaluated (no
   short circuit) so a refusal does not depend on the data. */
static int qualifies(const Node *n, const Ssa *s) {
    if (s->fld < 0) return 1;
    int any = 0, set = term_holds(n, &s->terms[0]);
    for (int k = 1; k < s->nterms; k++) {
        if (s->terms[k].or_) {
            any |= set;
            set = 1;
        }
        set &= term_holds(n, &s->terms[k]);
    }
    return any | set;
}

/* #4893, L before the last SSA of a GU / GHU, the twin of DetDli.descendL: each level takes the first twin that satisfies
 * its SSA, or with L (below the root) the last one, and the levels below are searched under that twin only; when they find
 * nothing the next twin of a level above is tried, never another twin of an L level. *reached keeps the deepest twin that
 * satisfied its SSA, the call's feedback if the path is not found. */
static Node *descend_l(const Ssa *s, int k, int i, Node *parent, Node **reached) {
    Node *only = NULL;
    if (s[i].last && segs[s[i].seg].parent >= 0) {
        for (Node *c = parent->first; c; c = c->next)
            if (c->seg == s[i].seg && qualifies(c, &s[i]) && (!s[i].anchor || c == s[i].anchor)) only = c;
    }
    for (Node *c = only ? only : parent->first; c; c = only ? NULL : c->next) {
        if (c->seg != s[i].seg || !qualifies(c, &s[i]) || (s[i].anchor && c != s[i].anchor)) continue; /* #4893: U / V fix the twin at their level to the one position is on */
        if (!*reached || segs[c->seg].level > segs[(*reached)->seg].level) *reached = c;
        Node *r = i == k - 1 ? c : descend_l(s, k, i + 1, c, reached);
        if (r) return r;
    }
    return NULL;
}

/* n (of the last SSA's type) satisfies every SSA: each one's segment type is n or an ancestor of n */
static int satisfies(Node *n, const Ssa *s, int k) {
    if (k == 0) return 1;
    if (n->seg != s[k - 1].seg) return 0;
    for (int i = 0; i < k; i++) {
        Node *a = ancestor_of_type(n, s[i].seg);
        if (!a || !qualifies(a, &s[i])) return 0;
        if (s[i].anchor && a != s[i].anchor) return 0; /* #5233: U / V */
    }
    return 1;
}

/* SSAs in hierarchic order, each the child of the one before: 0, "AC", or a refusal */
static const char *chain(const Ssa *s, int k) {
    for (int i = 1; i < k; i++) {
        int p = segs[s[i].seg].parent;
        if (p == s[i - 1].seg) continue;
        while (p >= 0 && p != s[i - 1].seg) p = segs[p].parent;
        if (p < 0) return "AC";
        refuse("SSAs that leave out an intermediate level");
    }
    return 0;
}

/* ---- the PCB mask ---------------------------------------------------------------------------------------------- */
static void status(Pcb *p, const char *st) { memcpy(p->mask + 10, st, 2); }

/* #5857: DL/I status faults, the twin of DetDli.planned. GGDLI_FAULTS names a plan file, one fault per line:
 *     <FUNCTION> <NTH> <STATUS>        e.g.  GNP 3 AM        (NTH `*`: every call)
 * FUNCTION is GU GN GNP ISRT REPL or DLET (a get-hold counts as its get), CHKP, or (#5233) SCHD; every call of it counts, whether or
 * not it faults. The planned call is NOT performed: the PCB (DIBSTAT for CHKP) answers the status, except FW (a warning), which
 * is performed and then answers FW in place of a blank status. Each fault that
 * fires is appended to GGDLI_FAULTS_LOG as `DLI <FUNCTION> <NTH> <STATUS>`. */
static const char *planned_dli(const char *fn) {
    typedef struct { char fn[5]; int nth; char st[3]; int seen; } Fault;
    static Fault *plan; /* grown: every line of the plan is read, as DetDli.loadFaults reads it */
    static int np = -1, capplan;
    if (np < 0) {
        np = 0;
        const char *path = getenv("GGDLI_FAULTS");
        FILE *f = path ? fopen(path, "r") : NULL;
        Fault one = {{0}, 0, {0}, 0};
        char nth[16];
        while (f && fscanf(f, "%4s %15s %2s", one.fn, nth, one.st) == 3) {
            one.nth = nth[0] == '*' ? 0 : atoi(nth);
            plan = grow(plan, np, &capplan, sizeof *plan);
            plan[np++] = one;
        }
        if (f) fclose(f);
    }
    if (!np) return NULL;
    char key[5];
    memcpy(key, fn, 4);
    key[4] = 0;
    for (int i = 3; i >= 0 && key[i] == ' '; i--) key[i] = 0;
    if (key[0] == 'G' && key[1] == 'H') memmove(key + 1, key + 2, strlen(key + 2) + 1);
    const char *hit = NULL;
    for (int i = 0; i < np; i++) {
        if (strcmp(plan[i].fn, key)) continue;
        plan[i].seen++;
        if (!hit && (plan[i].nth == 0 || plan[i].nth == plan[i].seen)) {
            hit = plan[i].st;
            const char *log = getenv("GGDLI_FAULTS_LOG");
            FILE *l = log ? fopen(log, "a") : NULL;
            if (l) {
                fprintf(l, "DLI %s %d %s\n", key, plan[i].seen, plan[i].st);
                fclose(l);
            }
        }
    }
    return hit;
}

static void feedback(Pcb *p, Node *n) {
    char lv[3];
    Node *path[MAXSEG];
    int depth = 0, len = 0;
    if (!n || !n->parent) {
        memcpy(p->mask + 8, "00", 2);
        memset(p->mask + 20, ' ', 8);
        put_fullword(p->mask + 28, 0);
        return;
    }
    snprintf(lv, sizeof lv, "%02d", segs[n->seg].level);
    memcpy(p->mask + 8, lv, 2);
    memset(p->mask + 20, ' ', 8);
    memcpy(p->mask + 20, segs[n->seg].name, strlen(segs[n->seg].name));
    for (Node *a = n; a && a->parent; a = a->parent) path[depth++] = a;
    for (int i = depth - 1; i >= 0; i--) {
        if (segs[path[i]->seg].key < 0) continue; /* I9: no sequence field: nothing in the key feedback (ASSUMED) */
        const Fld *k = &flds[segs[path[i]->seg].key];
        if (len + k->bytes > p->keylen) refuse("a concatenated key longer than the PCB's KEYLEN");
        memcpy(p->mask + 36 + len, path[i]->data + k->start - 1, k->bytes);
        len += k->bytes;
    }
    put_fullword(p->mask + 28, len);
}

static int allows(const Pcb *p, char what) {
    return strchr(p->procopt, 'A') != NULL || strchr(p->procopt, what) != NULL;
}

static Pcb *find_pcb(unsigned char *mask) {
    if (has_io_pcb && io_pcb.mask == mask) return &io_pcb;
    for (int i = 0; i < npcb; i++)
        if (pcbs[i].mask == mask) return &pcbs[i];
    refuse("a PCB the program was not passed");
    return NULL;
}

/* GU / GN / GNP and their holds */
static void get(Pcb *p, const char *fn, unsigned char *io, Ssa *s, int k, int hold) {
    if (!allows(p, 'G')) {
        status(p, "AM");
        return;
    }
    if (hold && strchr(p->procopt, 'O')) refuse("a get-hold call under PROCOPT O");
    const char *bad = chain(s, k);
    if (bad) {
        status(p, bad);
        return;
    }
    Node *n = NULL, *from = NULL, *bound = NULL;
    int gu = fn[1] == 'U' || fn[2] == 'U', gnp = !gu && strstr(fn, "NP") != NULL;
    /* #5233: command codes U and V take the current position as qualification: U at its own level, V at its level and
     * every level above; the node there is the position's ancestor-or-self of that type */
    int vee = -1;
    for (int i = 0; i < k; i++)
        if (s[i].vee) vee = i;
    for (int i = 0; i < k; i++) {
        s[i].anchor = NULL;
        if (s[i].up || i <= vee) {
            if (p->pos != POS_AT) refuse(i <= vee ? "the command code V with no established position" : "the command code U with no established position");
            s[i].anchor = ancestor_of_type(p->at, s[i].seg);
            if (!s[i].anchor) refuse(i <= vee ? "the command code V at a level the current position is not on" : "the command code U at a level the current position is not on");
        }
    }
    if (gu) {
        if (k && segs[s[0].seg].parent >= 0) refuse("a GU whose SSAs leave out the root level");
        from = db_first(p->db);
    } else {
        if (gnp) {
            if (p->par == PAR_NONE) {
                status(p, "GP");
                return;
            }
            if (p->par == PAR_UNKNOWN) refuse("a GNP after a call that leaves parentage open");
            bound = p->parentage;
            if (k) {
                /* #4893: C stands for the SSAs from the root down: on a GNP only its object segment must be below the parent */
                int q = segs[s[s[0].cat ? k - 1 : 0].seg].parent;
                if (!descends_type(q, bound->seg)) refuse("a GNP whose SSAs name a segment outside its parent");
            }
        }
        if (p->pos == POS_UNKNOWN) refuse("a GN / GNP after a call that leaves position open");
        if (bound && (p->pos != POS_AT || (p->at != bound && !descends(p->at, bound))))
            refuse("a GNP whose position is outside its parent");
        /* #4893: IBM, GNP: SSAs at or above the parent level are satisfied by current position, else GE and position
         * unchanged; the PCB's feedback is the parent's, as on any qualified GNP that finds nothing */
        if (gnp && k && s[0].cat)
            for (int i = 0; i < k; i++) {
                Node *a = ancestor_of_type(bound, s[i].seg);
                if (a && !qualifies(a, &s[i])) {
                    status(p, "GE");
                    feedback(p, bound);
                    return;
                }
            }
        from = p->pos == POS_START ? db_first(p->db) : next_in_seq(p->at);
    }
    int has_p = 0;
    for (int i = 0; i < k; i++) has_p |= s[i].par;
    int mid_l = 0;
    Node *reached = NULL;
    for (int i = 0; i < k - 1; i++) mid_l |= s[i].last;
    if (mid_l && gnp && (p->at != bound || segs[s[0].seg].parent != bound->seg)) /* #4893: a GNP that has read under its parent searches forward; IBM does not say which twin an L before the last SSA picks then */
        refuse("the command code L before the last SSA of a GNP / GHNP unless position is the parent itself and the first SSA is its child");
    if (mid_l && !gu && !gnp && p->pos != POS_START) /* #4893: IBM does not say which twin an L before the last SSA picks when a GN searches forward */
        refuse("the command code L before the last SSA of a GN / GHN unless position is the start of the database");
    if (mid_l) n = descend_l(s, k, 0, gnp ? bound : &dbs[p->db].root, &reached); /* #4893: L before the last SSA: a GU, a GN from the start, a GNP at its parent (check_codes) */
    else
    for (Node *c = from; c; c = next_in_seq(c)) {
        if (bound && !descends(c, bound)) break;
        if (k ? satisfies(c, s, k) : 1) {
            n = c;
            break;
        }
    }
    if (n && k && s[k - 1].last && segs[s[k - 1].seg].parent >= 0) { /* #4893: IBM disregards L at the root level */ /* #5233: the last twin of the type under the parent the path found (#4893: that satisfies; GU, GN, GNP) */
        Node *l = n;
        for (Node *c = n->next; c; c = c->next)
            if (c->seg == n->seg && (s[k - 1].fld < 0 || satisfies(c, s, k))) l = c;
        n = l;
    }
    if (!n) {
        int qualified = 0;
        for (int i = 0; i < k; i++) qualified |= s[i].fld >= 0;
        if (gu) {
            Node *best = mid_l ? reached : NULL;
            for (int j = k - 1; j >= 1 && !best; j--)
                for (Node *c = from; c; c = next_in_seq(c))
                    if (satisfies(c, s, j)) {
                        best = c;
                        break;
                    }
            status(p, "GE");
            feedback(p, best);
            p->pos = POS_UNKNOWN;
            p->par = PAR_UNKNOWN;
        } else if (gnp) {
            if (qualified) {
                /* #5233 (register I5): GE, the parent's feedback, parentage as it was; where IMS leaves position after a
                 * qualified search that finds nothing is not stated, so it is unknown and the next GN / GNP stops by name */
                status(p, "GE");
                feedback(p, bound);
                p->pos = POS_UNKNOWN;
                if (has_p) p->par = PAR_UNKNOWN; /* #4893: as below */
                return;
            }
            status(p, "GE");
            feedback(p, bound);
            p->pos = POS_AT;
            p->at = last_in_subtree(bound);
            p->prevknown = 0;
            /* #4893: P is valid if its level was satisfied, else no parentage (APIs p.208); not tracked */
            if (has_p) p->par = PAR_UNKNOWN;
        } else {
            if (qualified) refuse("a qualified GN that finds nothing (GE or GB: IMS's sequence-field search)");
            status(p, "GB");
            p->pos = POS_START;
            p->prevknown = 0;
            /* #4893: IBM keeps P's parentage when its level was satisfied; which levels were is not tracked */
            if (has_p) p->par = PAR_UNKNOWN;
        }
        return;
    }
    const char *st = "  ";
    if (!gu && k == 0 && p->prevknown && p->pos == POS_AT) {
        if (segs[n->seg].level < segs[p->at->seg].level)
            st = "GA";
        else if (segs[n->seg].level == segs[p->at->seg].level && n->seg != p->at->seg)
            st = "GK";
    }
    /* #5233: command code D, a path call: each D-coded SSA's segment (the found one's ancestor of that type), in
     * hierarchic order, then the found segment itself; D on the last SSA adds nothing */
    unsigned char *at = io;
    int np = 0;
    for (int i = 0; i < k - 1; i++)
        if (s[i].path) {
            Node *a = ancestor_of_type(n, s[i].seg);
            np++;
            memcpy(at, a->data, segs[a->seg].bytes);
            at += segs[a->seg].bytes;
        }
    memcpy(at, n->data, segs[n->seg].bytes);
    status(p, st);
    feedback(p, n);
    p->pos = POS_AT;
    p->at = n;
    p->prevknown = 1;
    if (!gnp || has_p) { /* #4893: a GNP moves parentage only with P, after its search under the old parent (APIs p.208) */
        p->par = PAR_AT;
        p->parentage = n;
        for (int i = 0; i < k; i++) /* #5233: command code P sets parentage at the level of its SSA (a get); with several, the lowest wins */
            if (s[i].par) p->parentage = ancestor_of_type(n, s[i].seg);
    }
    if (hold) {
        p->hold = n;
        if (np > 0 || s[k - 1].norepl) { /* #5233: a path get-hold: REPL replaces each segment returned, but those coded N */
            int j = 0;
            for (int i = 0; i < k - 1; i++)
                if (s[i].path) {
                    p->holdpath[j] = ancestor_of_type(n, s[i].seg);
                    p->holdskip[j++] = s[i].norepl;
                }
            p->holdpath[j] = n;
            p->holdskip[j++] = s[k - 1].norepl;
            p->nhp = j;
        }
    }
}

/* Path ISRT (#5233, command code D on an SSA before the last): twin of DetDli.pathIsrt. The I/O area holds each D-coded segment and
 * then the last, in hierarchic order; a level is found by the sequence field in its slice (D-coded) or by its SSA, and a missing
 * D-coded one is inserted from its slice. A D-coded segment that exists is kept as is (a GU with a concatenated key resets every flag of the SSAs it expands: stale stack made it a path call). The area's size is the program's job here. */
static void path_isrt(Pcb *p, unsigned char *io, Ssa *s, int k) {
    if (segs[s[0].seg].parent >= 0) refuse("an ISRT whose SSAs leave out the root level");
    unsigned char *at = io;
    Node *parent = &dbs[p->db].root;
    for (int i = 0; i < k; i++) {
        int t = s[i].seg, coded = i == k - 1 || s[i].path;
        need_key(t);
        const Fld *key = &flds[segs[t].key];
        Node *found = NULL;
        int last_twin = s[i].last && !coded && i > 0; /* #4893: L on an uncoded parent SSA of a path insert (check_codes) takes the last twin that satisfies it; the root disregards L */
        for (Node *c = parent->first; c; c = c->next)
            if (c->seg == t && (coded ? key_cmp(c, at + key->start - 1) == 0 : satisfies(c, s, i + 1))) {
                found = c;
                if (!last_twin) break;
            }
        if (i == k - 1) {
            if (found) {
                status(p, "II");
                feedback(p, parent->parent ? parent : NULL);
                p->pos = POS_UNKNOWN;
                p->par = PAR_UNKNOWN;
                return;
            }
            Node *n = calloc(1, sizeof *n);
            n->seg = t;
            n->data = malloc(segs[t].bytes);
            memcpy(n->data, at, segs[t].bytes);
            link_child(parent, n);
            status(p, "  ");
            feedback(p, n);
            p->pos = POS_AT;
            p->at = n;
            p->prevknown = 0;
            p->par = PAR_UNKNOWN;
            return;
        }
        if (!found && !coded) {
            status(p, "GE");
            feedback(p, parent->parent ? parent : NULL);
            p->pos = POS_UNKNOWN;
            p->par = PAR_UNKNOWN;
            return;
        }
        if (!found) {
            Node *n = calloc(1, sizeof *n);
            n->seg = t;
            n->data = malloc(segs[t].bytes);
            memcpy(n->data, at, segs[t].bytes);
            n->parent = parent; /* so the SSA's qualification can be read before the segment is linked */
            if (!satisfies(n, s, i + 1)) refuse("a path ISRT whose segment does not satisfy its own SSA");
            link_child(parent, n);
            found = n;
        } else if (!satisfies(found, s, i + 1)) {
            refuse("a path ISRT whose existing segment does not satisfy its own SSA");
        }
        if (coded) at += segs[t].bytes;
        parent = found;
    }
}

/* ISRT: the last SSA names the type inserted (unqualified); the SSAs before it locate the parent, from the root, or
 * there are none and current position does */
static void load_isrt(Pcb *p, unsigned char *io, Ssa *s, int k) {
    if (k > 1) refuse("a load-mode ISRT with SSAs before the last");
    int t = s[0].seg;
    Node *root = &dbs[p->db].root;
    if (!p->loadlast && root->first) refuse("load mode into a database that already holds segments");
    Node *parent = segs[t].parent < 0 ? root : ancestor_of_type(p->loadlast, segs[t].parent);
    if (!parent) {
        status(p, "LD");
        return;
    }
    need_key(t);
    const Fld *key = &flds[segs[t].key];
    Node *last = parent->first;
    while (last && last->next) last = last->next;
    if (last) {
        const char *bad = NULL;
        if (last->seg > t)
            bad = "LE";
        else if (last->seg == t) {
            int c = key_cmp(last, io + key->start - 1);
            bad = c == 0 ? "LB" : c > 0 ? "LC" : NULL;
        }
        if (bad) {
            status(p, bad);
            return;
        }
    }
    Node *n = calloc(1, sizeof *n);
    n->seg = t;
    n->data = malloc(segs[t].bytes);
    memcpy(n->data, io, segs[t].bytes);
    link_child(parent, n);
    p->loadlast = n;
    status(p, "  ");
    feedback(p, n);
    p->pos = POS_AT;
    p->at = n;
    p->prevknown = 0;
    p->par = PAR_UNKNOWN;
}

static void isrt(Pcb *p, unsigned char *io, Ssa *s, int k) {
    if (!p->load && !allows(p, 'I')) {
        status(p, "AM");
        return;
    }
    if (k == 0) refuse("an ISRT with no SSA");
    if (s[k - 1].fld >= 0) refuse("an ISRT whose last SSA is qualified");
    const char *bad = chain(s, k);
    if (bad) {
        status(p, bad);
        return;
    }
    if (p->load) {
        load_isrt(p, io, s, k);
        return;
    }
    /* #4893: U / V on a lower parent SSA after an ISRT's C (check_codes): as on a get, U at its own level, V at its level and every level above */
    int vee = -1;
    for (int i = 0; i < k; i++)
        if (s[i].vee) vee = i;
    for (int i = 0; i < k; i++) {
        s[i].anchor = NULL;
        if (s[i].up || i <= vee) {
            if (p->pos != POS_AT) refuse(i <= vee ? "the command code V with no established position" : "the command code U with no established position");
            s[i].anchor = ancestor_of_type(p->at, s[i].seg);
            if (!s[i].anchor) refuse(i <= vee ? "the command code V at a level the current position is not on" : "the command code U at a level the current position is not on");
        }
    }
    for (int i = 0; i < k - 1; i++)
        if (s[i].path) {
            path_isrt(p, io, s, k);
            return;
        }
    int t = s[k - 1].seg;
    Node *parent;
    if (segs[t].parent < 0) {
        if (k > 1) refuse("an ISRT of a root with SSAs before it");
        parent = &dbs[p->db].root;
    } else if (k == 1) {
        if (p->pos != POS_AT) refuse("an ISRT that relies on a position left open");
        parent = ancestor_of_type(p->at, segs[t].parent);
        if (!parent) refuse("an ISRT whose parent is not on the current position's path");
    } else {
        if (segs[s[0].seg].parent >= 0) refuse("an ISRT whose SSAs leave out the root level");
        parent = NULL;
        int mid_l = 0; /* #4893: L on a parent SSA (check_codes): that level takes the last twin that satisfies it, the walk of descend_l (the root disregards L) */
        for (int i = 0; i < k - 1; i++) mid_l |= s[i].last;
        Node *reached = NULL;
        if (mid_l) parent = descend_l(s, k - 1, 0, &dbs[p->db].root, &reached);
        else
            for (Node *c = db_first(p->db); c; c = next_in_seq(c))
                if (satisfies(c, s, k - 1)) {
                    parent = c;
                    break;
                }
        if (!parent) {
            Node *best = mid_l ? reached : NULL;
            for (int j = k - 2; j >= 1 && !best; j--)
                for (Node *c = db_first(p->db); c; c = next_in_seq(c))
                    if (satisfies(c, s, j)) {
                        best = c;
                        break;
                    }
            status(p, "GE");
            feedback(p, best);
            p->pos = POS_UNKNOWN;
            p->par = PAR_UNKNOWN;
            return;
        }
    }
    need_key(t);
    const Fld *key = &flds[segs[t].key];
    for (Node *c = parent->first; c; c = c->next)
        if (c->seg == t && key_cmp(c, io + key->start - 1) == 0) {
            status(p, "II");
            feedback(p, parent->parent ? parent : NULL);
            p->pos = POS_UNKNOWN;
            p->par = PAR_UNKNOWN;
            return;
        }
    Node *n = calloc(1, sizeof *n);
    n->seg = t;
    n->data = malloc(segs[t].bytes);
    memcpy(n->data, io, segs[t].bytes);
    link_child(parent, n);
    status(p, "  ");
    feedback(p, n);
    p->pos = POS_AT;
    p->at = n;
    p->prevknown = 0;
    p->par = PAR_UNKNOWN;
}

/* REPL / DLET: on the segment the previous call on this PCB held */
static void change(Pcb *p, int dlet, unsigned char *io, Node *held, int k, Node **path, const int *skip, int npath) {
    if (!allows(p, dlet ? 'D' : 'R')) {
        status(p, "AM");
        return;
    }
    if (k) refuse(dlet ? "a DLET with SSAs" : "a REPL with SSAs");
    if (!held) {
        if (p->holdstale) refuse("a REPL / DLET after an unsuccessful REPL / DLET, or after another PCB deleted the held segment");
        status(p, "DJ");
        return;
    }
    if (npath) { /* #5233: REPL after a D-coded get-hold: each segment from its slice of the area, except those coded N */
        if (dlet) refuse("a DLET after a path call (command code D)");
        unsigned char *at = io;
        for (int i = 0; i < npath; i++) {
            need_key(path[i]->seg);
            const Fld *pk = &flds[segs[path[i]->seg].key];
            if (!skip[i] && key_cmp(path[i], at + pk->start - 1) != 0) {
                status(p, "DA");
                return;
            }
            at += segs[path[i]->seg].bytes;
        }
        status(p, "  ");
        at = io;
        for (int i = 0; i < npath; i++) {
            if (!skip[i]) memcpy(path[i]->data, at, segs[path[i]->seg].bytes);
            at += segs[path[i]->seg].bytes;
        }
        return;
    }
    need_key(held->seg);
    const Fld *key = &flds[segs[held->seg].key];
    if (key_cmp(held, io + key->start - 1) != 0) {
        status(p, "DA");
        return;
    }
    status(p, "  ");
    if (!dlet) {
        memcpy(held->data, io, segs[held->seg].bytes);
        return;
    }
    /* position: on the segment before the deleted one in hierarchic sequence (the next call goes on after it) */
    Node *prev = NULL;
    for (Node *c = db_first(p->db); c && c != held; c = next_in_seq(c)) prev = c;
    Node **link = &held->parent->first;
    while (*link != held) link = &(*link)->next;
    *link = held->next;
    for (int i = 0; i < npcb; i++) { /* another PCB on the deleted segments has its position left open */
        Pcb *o = &pcbs[i];
        if (o != p && o->hold && (o->hold == held || descends(o->hold, held))) {
            o->hold = NULL;
            o->nhp = 0;
            o->holdstale = 1;
        }
        if (o != p && o->db == p->db && o->pos == POS_AT && (o->at == held || descends(o->at, held)))
            o->pos = POS_UNKNOWN;
        if (o->par == PAR_AT && (o->parentage == held || descends(o->parentage, held))) o->par = PAR_UNKNOWN;
    }
    p->pos = prev ? POS_AT : POS_START;
    p->at = prev;
    p->prevknown = 0;
}

/* One DL/I call: args[0] function, args[1] the PCB mask, args[2] the I/O area, args[3..n-1] the SSAs */
/* #5233: a GSAM PCB in load mode. ISRT with an I/O area alone appends reclen bytes of it as one record; every other
 * function is not compatible with the load processing option (AM). A GSAM call takes no SSA: what may follow the I/O
 * area is one record search argument (RSA), which IMS would fill with a disk address, so it stops the run by name (#10046). */
static void gsam_call(Pcb *p, const char *fn, P *args, int n) {
    if (strcmp(fn, "ISRT")) {
        status(p, "AM");
        return;
    }
    if (n < 3) refuse("a GSAM ISRT with no I/O area");
    if (n == 4) refuse("a GSAM ISRT with a record search argument (RSA)");
    if (n > 4) refuse("a GSAM ISRT with more arguments than an I/O area and an RSA");
    p->out = realloc(p->out, p->outlen + p->reclen);
    if (!p->out) refuse("memory for a GSAM record");
    memcpy(p->out + p->outlen, args[2], p->reclen);
    p->outlen += p->reclen;
    status(p, "  ");
}

/* IMS TM call on I/O PCB or Alternate TP PCB (register I7, #4893; twin of DetDli.tmCall) */
static void tm_call(Pcb *p, const char *fn, P *args, int n) {
    if (!strcmp(fn, "GU  ")) {
        if (!p->is_io) { status(p, "AD"); return; }
        if (n < 3) refuse("an IMS TM GU with no I/O area");
        flush_all_tp();
        if (tm_next >= n_tm_in) { tm_cur = -1; tm_seg = 0; status(p, "QC"); return; }
        tm_cur = tm_next++;
        tm_seq++;
        TmMsg *m = &tm_in[tm_cur];
        snprintf(p->tp_dest, 9, "%.8s", m->dest);
        if (m->is_spa) {
            tm_seg = 0;
            tm_in_spa = 1;
            memcpy(args[2], m->spa, (size_t)m->spa_len);
        } else {
            tm_seg = 1;
            tm_in_spa = 0;
            memcpy(args[2], m->segs[0], (size_t)m->lens[0]);
        }
        memset(p->mask, ' ', 8);
        if (m->dest[0]) memcpy(p->mask, m->dest, strlen(m->dest));
        put_fullword(p->mask + 20, tm_seq);
        memset(p->mask + 24, ' ', 8);
        if (m->mod[0]) memcpy(p->mask + 24, m->mod, strlen(m->mod));
        status(p, "  ");
        return;
    }
    if (!strcmp(fn, "GN  ")) {
        if (!p->is_io) { status(p, "AD"); return; }
        if (n < 3) refuse("an IMS TM GN with no I/O area");
        if (tm_cur < 0 || tm_seg >= tm_in[tm_cur].nsegs) { status(p, "QD"); return; }
        memcpy(args[2], tm_in[tm_cur].segs[tm_seg], (size_t)tm_in[tm_cur].lens[tm_seg]);
        tm_seg++;
        status(p, "  ");
        return;
    }
    if (!strcmp(fn, "ISRT") || !strcmp(fn, "PURG")) {
        if (!strcmp(fn, "PURG")) {
            flush_tp(p);
            if (n < 3) { status(p, "  "); return; }
        } else if (n < 3) {
            refuse("an IMS TM ISRT with no I/O area");
        }
        if (!p->is_io && !p->tp_dest[0]) { status(p, "QH"); return; }
        int ll = (args[2][0] << 8) | args[2][1];
        if (p->is_io && tm_in_spa) {
            if (ll < 12) { status(p, "QF"); return; }
            tm_out = grow(tm_out, n_tm_out, &cap_tm_out, sizeof *tm_out);
            TmMsg *sm = &tm_out[n_tm_out++];
            memset(sm, 0, sizeof *sm);
            sm->is_spa = 1;
            char tb[9];
            int k = 8;
            memcpy(tb, args[2] + 4, 8);
            tb[8] = '\0';
            while (k > 0 && (tb[k - 1] == ' ' || tb[k - 1] == '\0')) tb[--k] = '\0';
            snprintf(sm->dest, 9, "%.8s", tb);
            sm->spa = malloc((size_t)ll);
            memcpy(sm->spa, args[2], (size_t)ll);
            sm->spa_len = ll;
            tm_in_spa = 0;
            tm_present = 1;
            status(p, "  ");
            return;
        }
        if (ll < 5) { status(p, "QF"); return; }
        if (p->tp_nbuf == 0 && n >= 4) {
            char mb[9];
            int k = 8;
            memcpy(mb, args[3], 8);
            mb[8] = '\0';
            while (k > 0 && (mb[k - 1] == ' ' || mb[k - 1] == '\0')) mb[--k] = '\0';
            snprintf(p->tp_mod, 9, "%.8s", mb);
        }
        if (p->tp_nbuf == p->tp_cap) {
            p->tp_cap = p->tp_cap ? p->tp_cap * 2 : 4;
            p->tp_buf = realloc(p->tp_buf, (size_t)p->tp_cap * sizeof *p->tp_buf);
            p->tp_len = realloc(p->tp_len, (size_t)p->tp_cap * sizeof *p->tp_len);
        }
        unsigned char *cp = malloc((size_t)ll);
        memcpy(cp, args[2], (size_t)ll);
        p->tp_buf[p->tp_nbuf] = cp;
        p->tp_len[p->tp_nbuf] = ll;
        p->tp_nbuf++;
        status(p, "  ");
        return;
    }
    if (!strcmp(fn, "CHNG")) {
        if (!p->modifiable) { status(p, "AD"); return; }
        if (n < 3) refuse("an IMS TM CHNG with no destination name");
        char db[9];
        int k = 8;
        memcpy(db, args[2], 8);
        db[8] = '\0';
        while (k > 0 && (db[k - 1] == ' ' || db[k - 1] == '\0')) db[--k] = '\0';
        if (!db[0]) { status(p, "A1"); return; }
        flush_tp(p);
        snprintf(p->tp_dest, 9, "%.8s", db);
        memset(p->mask, ' ', 8);
        memcpy(p->mask, db, strlen(db));
        status(p, "  ");
        return;
    }
    status(p, "AD");
}

static int do_call_run(P *args, int n, int *fw) {
    load();
    if (n < 2) refuse("a call with fewer than a function and a PCB");
    Pcb *p = find_pcb(args[1]);
    char fn[5];
    memcpy(fn, args[0], 4);
    fn[4] = 0;
    if (p->tp) {
        tm_call(p, fn, args, n);
        return 0;
    }
    Node *held = p->hold;
    p->hold = NULL;
    Node *hpath[MAXSSA];
    int hskip[MAXSSA], nhpath = p->nhp;
    memcpy(hpath, p->holdpath, sizeof hpath);
    memcpy(hskip, p->holdskip, sizeof hskip);
    p->nhp = 0;
    /* pessimistic: a REPL / DLET on a hold leaves it unstated unless it succeeds (below) */
    p->holdstale = (!strcmp(fn, "REPL") || !strcmp(fn, "DLET")) && (held || p->holdstale);
    static const char *KNOWN[] = {"GU  ", "GHU ", "GN  ", "GHN ", "GNP ", "GHNP", "ISRT", "REPL", "DLET", NULL};
    static const char *OTHER[] = {"CHKP", "XRST", "ROLB", "ROLL", "ROLS", "SETS", "SETU", "SYNC", "LOG ", "STAT", "GSCD",
                                  "FLD ", "POS ", "INIT", "INQY", "SNAP", "PCB ", "TERM", "GMSG", "ICMD", "RCMD", "CMD ",
                                  "GCMD", "AUTH", "CHNG", "PURG", "DEQ ", "SETO", "APSB", "DPSB", "GSTA", NULL};
    int known = 0;
    for (int i = 0; KNOWN[i]; i++) known |= !strcmp(fn, KNOWN[i]);
    const char *fault = known ? planned_dli(fn) : NULL;
    if (fault && !strcmp(fault, "FW")) { /* a warning: the call is performed, then answers FW in place of blank (do_call) */
        *fw = 1;
        fault = NULL;
    }
    if (fault) {
        status(p, fault);
        return 0;
    }
    if (!known) {
        for (int i = 0; OTHER[i]; i++)
            if (!strcmp(fn, OTHER[i])) refuse("a DL/I call other than GU GHU GN GHN GNP GHNP ISRT REPL DLET");
        /* #10046: GSAM's own calls, not an unknown code */
        if (p->gsam && (!strcmp(fn, "OPEN") || !strcmp(fn, "CLSE"))) refuse("a GSAM OPEN or CLSE call");
        status(p, "AD");
        return 0;
    }
    if (p->gsam) {
        gsam_call(p, fn, args, n);
        return 0;
    }
    if (n < 3) refuse("a database call with no I/O area");
    int k = n - 3;
    if (k > MAXSSA) refuse("more than 15 SSAs");
    Ssa s[MAXSSA];
    const char *bad = parse_ssas(p->db, args + 3, k, s);
    if (bad) {
        status(p, bad);
        return 0;
    }
    k = fold_path_before_cat(fn, s, k);
    check_codes(fn, s, k);
    k = expand_cat(s, k);
    if (fn[0] == 'G')
        get(p, fn, args[2], s, k, fn[1] == 'H');
    else if (!strcmp(fn, "ISRT"))
        isrt(p, args[2], s, k);
    else {
        change(p, fn[0] == 'D', args[2], held, k, hpath, hskip, nhpath);
        if (!memcmp(p->mask + 10, "  ", 2)) {
            p->holdstale = 0;
            if (fn[0] == 'R') { /* IBM: more than one REPL or DLET may follow one get-hold */
                p->hold = held;
                p->nhp = nhpath; /* holdpath / holdskip are untouched */
            }
        }
    }
    return 0;
}

/* FW (IBM, EXEC DLI Commands for CICS and IMS, DIB status codes: "More buffer space is required than normally allowed") is
 * a warning, not a failure: the planned call runs as it would, and a call that answered blank answers FW instead. A call
 * that answered anything else (GE, GB, ...) keeps its own status. ASSUMPTION (register I5): the command completed. */
static int do_call(P *args, int n) {
    int fw = 0;
    int r = do_call_run(args, n, &fw);
    if (fw) {
        Pcb *p = find_pcb(args[1]);
        if (!memcmp(p->mask + 10, "  ", 2)) status(p, "FW");
    }
    return r;
}

int CBLTDLI(P a0, P a1, P a2, P a3, P a4, P a5, P a6, P a7, P a8, P a9, P a10, P a11, P a12, P a13, P a14, P a15,
            P a16, P a17) {
    P args[18] = {a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12, a13, a14, a15, a16, a17};
    return do_call(args, cob_get_num_params());
}

/* #5233: CALL 'CEETDLI' (Language Environment's interface) takes the same USING list as CBLTDLI. */
int CEETDLI(P a0, P a1, P a2, P a3, P a4, P a5, P a6, P a7, P a8, P a9, P a10, P a11, P a12, P a13, P a14, P a15,
            P a16, P a17) {
    P args[18] = {a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12, a13, a14, a15, a16, a17};
    return do_call(args, cob_get_num_params());
}

/* ---- EXEC DLI under CICS (#5278, register I5) -----------------------------------------------------------------
 * The harness lowers each EXEC DLI command to one of these (the Java twin is DetDli.schedule / terminate / get / execIsrt /
 * execChange). The databases are read from $GGDLI_DIR, else $GGCICS_DIR, and written at exit to $GGDLI_OUT, else
 * $GGCICS_OUT. DIBSTAT (2 bytes) is the first argument of each.
 *   CALL 'GGDLIPSB' USING psb BY VALUE length               the PSB name of the SCHD that follows (#11193)
 *   CALL 'GGDLISCHD' USING dibstat BY VALUE nodhabend      EXEC DLI SCHD PSB(..) [NODHABEND]
 *   CALL 'GGDLITERM' USING dibstat                         EXEC DLI TERM
 *   CALL 'GGDLIX'    USING dibstat verb BY VALUE pcb-number io BY VALUE seglength spec-1 value-1 BY VALUE length-1 [spec-2 ...]
 *                          verb: GU GN GNP ISRT REPL DLET (4 bytes); spec: segment(8) field(8) operator(2), the field
 *                          blank for an unqualified SSA; a REPL / DLET names its segment in spec-1 only. */
static int by_value(P a) { return (int)(long)a; }

static void set_dibstat(P dibstat, const char *st) { memcpy(dibstat, st, 2); }

/* #11193: the PSB name of every SCHD the program issues, faulted and TC ones too, trimmed and in hex, a line each in
 * psb.sched beside the databases (DetDli.leave writes the same file): a wrong name leaves no other trace here. */
int GGDLIPSB(P psb, P psblen) {
    const char *name = psb;
    int len = by_value(psblen);
    const char *dir = getenv("GGDLI_OUT");
    if (!dir) dir = getenv("GGCICS_OUT");
    if (!dir) return 0;
    while (len > 0 && (unsigned char)name[len - 1] <= ' ') len--;
    while (len > 0 && (unsigned char)*name <= ' ') name++, len--;
    char path[4096];
    snprintf(path, sizeof path, "%s/psb.sched", dir);
    FILE *f = fopen(path, "a");
    if (!f) refuse("a psb.sched that cannot be written");
    for (int i = 0; i < len; i++) fprintf(f, "%02X", (unsigned char)name[i]);
    fputc('\n', f);
    fclose(f);
    return 0;
}

int GGDLISCHD(P dibstat, P nodhabend) {
    if (bmp) refuse("an EXEC DLI SCHD in a BMP");
    const char *fault = planned_dli("SCHD"); /* #5233: not performed, DIBSTAT answers the status */
    if (fault && !(!strcmp(fault, "TC") && !scheduled)) {
        set_dibstat(dibstat, fault);
        return 0;
    }
    /* A planned TC says the task already holds the PSB: schedule it (a TERM after it is valid), DIBSTAT TC. */
    if (scheduled) {
        if (!by_value(nodhabend)) refuse("a SCHD of a PSB already scheduled, without NODHABEND (the task would abend)");
        set_dibstat(dibstat, "TC");
        return 0;
    }
    load();
    read_psb();
    for (int i = 0; i < npcb; i++) {
        pcbs[i].mask = calloc(1, 36 + pcbs[i].keylen);
        init_mask(&pcbs[i]);
    }
    if (!scheduled_once) {
        scheduled_once = 1;
        atexit(write_dbs_unless_refused);
    }
    scheduled = 1;
    set_dibstat(dibstat, fault ? fault : "  ");
    return 0;
}

int GGDLITERM(P dibstat) {
    if (bmp) refuse("an EXEC DLI TERM in a BMP");
    if (!scheduled) refuse("a TERM with no PSB scheduled");
    scheduled = 0;
    npcb = 0;
    set_dibstat(dibstat, "  ");
    return 0;
}

int GGDLIX(P dibstat, P verb, P pcbnum, P io, P seglen, P s1, P v1, P l1, P s2, P v2, P l2, P s3, P v3, P l3) {
    int n = cob_get_num_params();
    if (!scheduled) refuse("an EXEC DLI command with no PSB scheduled");
    int num = by_value(pcbnum) - bmp;
    if (bmp && num < 1) refuse("an EXEC DLI database command on PCB(1), the I/O PCB");
    if (num < 1 || num > npcb) refuse("a PCB number the scheduled PSB does not have");
    Pcb *p = &pcbs[num - 1];
    if (p->gsam) refuse("an EXEC DLI command on a GSAM PCB"); /* #10046 */
    char fn[5];
    memcpy(fn, verb, 4);
    fn[4] = 0;
    int upd = strchr(p->procopt, 'A') || strchr(p->procopt, 'R') || strchr(p->procopt, 'D');
    if (!strcmp(fn, "GU  ")) memcpy(fn, upd ? "GHU " : "GU  ", 4);
    else if (!strcmp(fn, "GN  ")) memcpy(fn, upd ? "GHN " : "GN  ", 4);
    else if (!strcmp(fn, "GNP ")) memcpy(fn, upd ? "GHNP" : "GNP ", 4);
    P specs[3] = {s1, s2, s3}, vals[3] = {v1, v2, v3}, lens[3] = {l1, l2, l3};
    int k = (n - 5) / 3;
    unsigned char *ssa[3];
    for (int i = 0; i < k; i++) {
        int vl = by_value(lens[i]);
        int q = specs[i][8] != ' ' || specs[i][9] != ' ';
        ssa[i] = calloc(1, 20 + vl + 1);
        memset(ssa[i], ' ', 20 + vl);
        memcpy(ssa[i], specs[i], 8);
        if (q && (!strcmp(fn, "REPL") || !strcmp(fn, "DLET"))) refuse("a REPL / DLET with a WHERE");
        if (q) {
            ssa[i][8] = '(';
            memcpy(ssa[i] + 9, specs[i] + 8, 8);
            memcpy(ssa[i] + 17, specs[i] + 16, 2);
            memcpy(ssa[i] + 19, vals[i], vl);
            ssa[i][19 + vl] = ')';
        }
    }
    int change = !strcmp(fn, "REPL") || !strcmp(fn, "DLET");
    if (change) {
        char nm[9];
        name8(nm, specs[0]);
        if (p->hold && strcmp(segs[p->hold->seg].name, nm))
            refuse("an EXEC DLI REPL / DLET whose SEGMENT is not the held segment's type");
        /* IBM (APIs, REPL command): SEGLENGTH must be at least the segment's length; absent, the harness passes more */
        if (!strcmp(fn, "REPL") && p->hold && segs[p->hold->seg].bytes > by_value(seglen))
            refuse("an EXEC DLI REPL whose SEGLENGTH is shorter than the segment");
        k = 0;
    }
    /* IBM (APIs, ISRT command): as for REPL; -1 is a stated length like any other */
    if (!strcmp(fn, "ISRT") && k > 0) {
        Ssa parsed[3];
        if (!parse_ssas(p->db, ssa, k, parsed) && segs[parsed[k - 1].seg].bytes > by_value(seglen))
            refuse("an ISRT whose SEGLENGTH is shorter than the segment");
    }
    /* IBM (APIs, GU / GN / GNP commands): SEGLENGTH must hold the longest segment the call can process: the last
     * SEGMENT's, else the longest of the PCB's database */
    if (fn[0] == 'G') {
        Ssa parsed[3];
        int longest = 0;
        if (k > 0) {
            longest = parse_ssas(p->db, ssa, k, parsed) ? INT_MIN : segs[parsed[k - 1].seg].bytes;
        } else {
            for (int s = 0; s < nseg; s++)
                if (segs[s].db == p->db && segs[s].bytes > longest) longest = segs[s].bytes;
        }
        if (longest > by_value(seglen))
            refuse("an EXEC DLI get whose SEGLENGTH is shorter than the longest segment it can process");
    }
    P args[6] = {(P)fn, p->mask, io, k > 0 ? ssa[0] : NULL, k > 1 ? ssa[1] : NULL, k > 2 ? ssa[2] : NULL};
    do_call(args, 3 + k);
    if (change) { /* the command level allows one REPL / DLET per get: no hold is left behind */
        p->hold = NULL;
        p->nhp = 0;
        p->holdstale = 0;
    }
    memcpy(dibstat, p->mask + 10, 2);
    return 0;
}

/* EXEC DLI CHKP ID(area) in a BMP (#5857, the twin of DetDli.checkpoint): DIBSTAT blank, every database position
 * released (the next GN starts at the beginning). The ID is 8 bytes; each performed checkpoint appends it, in hex, to
 * chkp.log beside the databases (#11193; register I5). */
static void record_chkp(P id) {
    const char *dir = getenv("GGDLI_OUT");
    if (!dir) dir = getenv("GGCICS_OUT");
    if (!dir) return;
    char path[4096];
    snprintf(path, sizeof path, "%s/chkp.log", dir);
    FILE *f = fopen(path, "a");
    if (!f) refuse("a chkp.log that cannot be written");
    for (int i = 0; i < 8; i++) fprintf(f, "%02X", ((const unsigned char *)id)[i]);
    fputc('\n', f);
    fclose(f);
}

int GGDLICHKP(P dibstat, P id, P idlen) {
    if (!bmp) refuse("an EXEC DLI CHKP outside a BMP entered by USING its I/O PCB");
    if (by_value(idlen) != 8) refuse("a CHKP ID that is not 8 bytes");
    const char *fault = planned_dli("CHKP");
    if (fault) {
        set_dibstat(dibstat, fault);
        return 0;
    }
    for (int i = 0; i < npcb; i++) {
        Pcb *p = &pcbs[i];
        p->pos = POS_START;
        p->at = NULL;
        p->par = PAR_NONE;
        p->parentage = NULL;
        p->hold = NULL;
        p->holdstale = 0;
        p->prevknown = 0;
    }
    record_chkp(id);
    set_dibstat(dibstat, "  ");
    return 0;
}
