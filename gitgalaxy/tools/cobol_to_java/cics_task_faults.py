#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy Tool: CicsTask's fault injection (#4023, #4623, #6271, split out by #5274)
#
# PURPOSE:
# The faults family of the CICS task runtime the transaction forge emits (CICS_TASK_JAVA): withFaults (the equivalence
# harness's injected conditions), injected (the plan lookup, counted per command and resource), the planned DUPKEY
# held back for the read (dupkeyOr), the fault / abend log (logFault, logAbend) and planned (the {RESP, RESP2} of a
# SEND-MAP / RECEIVE-MAP / SYNCPOINT / ROLLBACK). The forge splices FAULTS_JAVA into CicsTask as one span, so the class
# holds the same members in a different order.
# ==============================================================================

FAULTS_JAVA = """\
    /** #4023 follow-up: the equivalence harness's injected conditions for this task, as its stub reads them
     *  (faults.cfg: `CMD FILE NTH RESP [RESP2]`, NTH `*` = every one; DFHRESP numbers), and the file each one
     *  that fires is appended to (`CMD FILE NTH RESP RESP2`). Commands are counted per task. */
    public CicsTask withFaults(List<String> plan, java.nio.file.Path log) {
        List<String[]> parsed = new ArrayList<>();
        for (String line : plan) {
            String[] w = line.trim().split("[ ]+");
            if (w.length >= 4) {
                parsed.add(w);
            }
        }
        this.faultPlan = List.copyOf(parsed);
        this.faultLog = log;
        return this;
    }

    /** #4623: a planned DUPKEY (15) is not a failure of the read: IBM retrieves the record through the non-unique
     *  alternate index and answers DUPKEY (RESP2 140) because another with the same key follows. So `injected`
     *  holds it back (the read runs), and a read that did find a record asks here for its outcome. */
    private int[] deferredDupkey;  // {n, resp, resp2} of the plan line, and its command and file
    private String deferredWhat;

    private int[] dupkeyOr() {
        if (deferredDupkey == null) {
            return new int[] {0, 0};
        }
        int[] d = deferredDupkey;
        deferredDupkey = null;
        logFault(deferredWhat, d[0], d[1], d[2]);
        return new int[] {d[1], d[2]};
    }

    private void logFault(String what, int n, int resp, int resp2) {
        if (faultLog != null) {
            try {
                java.nio.file.Files.writeString(faultLog, what + " " + n + " " + resp + " " + resp2
                        + System.lineSeparator(), java.nio.file.StandardOpenOption.CREATE,
                        java.nio.file.StandardOpenOption.APPEND);
            } catch (java.io.IOException e) {
                throw new java.io.UncheckedIOException(e);
            }
        }
    }

    private void logAbend(String what, int n, String code) {
        if (faultLog != null) {
            try {
                java.nio.file.Files.writeString(faultLog, what + " " + n + " ABEND " + code
                        + System.lineSeparator(), java.nio.file.StandardOpenOption.CREATE,
                        java.nio.file.StandardOpenOption.APPEND);
            } catch (java.io.IOException e) {
                throw new java.io.UncheckedIOException(e);
            }
        }
    }

    /** #5126 (X64): the 6 bytes of EIBRCODE the latest planned condition states (the plan line's sixth column on a
     *  non-ABEND row, 12 hex digits), else null -- cleared by every `injected`, as the stub's. Unstated, the program's
     *  field is left as it was; nothing is guessed (register X64). */
    private byte[] rcode;

    public byte[] rcode() {
        return root().rcode;
    }

    private static byte[] rcodeOf(String[] f) {
        if (f.length < 6 || !f[5].matches("[0-9A-Fa-f]{12}")) {
            return null;
        }
        byte[] b = new byte[6];
        for (int i = 0; i < 6; i++) {
            b[i] = (byte) Integer.parseInt(f[5].substring(2 * i, 2 * i + 2), 16);
        }
        return b;
    }

    private int[] injected(String cmd, String file) {
        rcode = null;
        if (faultPlan.isEmpty()) {
            return null;
        }
        int n = faultSeen.merge(cmd + " " + file, 1, Integer::sum);
        deferredDupkey = null;
        for (String[] f : faultPlan) {
            if (f[0].equals(cmd) && f[1].equals(file) && ("*".equals(f[2]) || Integer.parseInt(f[2]) == n)) {
                int resp = Integer.parseInt(f[3]);
                int resp2 = f.length > 4 ? Integer.parseInt(f[4]) : 0;
                if (resp == -1 && f.length > 5) {  // #6271 (X70): `CMD FILE NTH -1 0 ABCODE` abends the task, as the stub
                    CicsTask at = running == null ? this : running;  // #6882: the level of the program that issued it
                    String exit = at.abend(f[5], "system", null, false);
                    if (exit != null) {
                        at.unwoundTo = exit;  // the exit at this level: the port reads it with abendExit()
                    }
                    logAbend(cmd + " " + file, n, f[5]);
                    return new int[] {0, 0};
                }
                rcode = rcodeOf(f);
                if (resp == 15) {  // DUPKEY: the read goes on, see dupkeyOr
                    deferredDupkey = new int[] {n, resp, resp2};
                    deferredWhat = cmd + " " + file;
                    return null;
                }
                logFault(cmd + " " + file, n, resp, resp2);
                return new int[] {resp, resp2};
            }
        }
        return null;
    }

    /** #6072: whether no region can define a file of this name (`name` as the command gave it, trailing blanks
     *  dropped). IBM, EXEC CICS READ (and every file command): FILE(filename) is "up to 8 characters long, padded
     *  with trailing blanks if necessary", and a CSD file name has no blank in it (DEFINE FILE: 1-8 characters from
     *  A-Z 0-9 $ @ # and a few symbols). So a name that is empty or has a blank before its last character -- a
     *  data-area name whose prefix was never moved in (ZECS000's ZF-FCT, '    FILE', when RETRIEVE answered NOTFND)
     *  -- is FILENOTFOUND in every region. A definable name the project has no store for is not decided here. */
    public static boolean undefinableFile(String name) {
        return name.isEmpty() || name.indexOf(' ') >= 0;
    }

    /** #6072: a file command's planned condition (injected), else FILENOTFOUND (12) for a name no region can define,
     *  as the stub answers a name its files.cfg lacks (planned first, then the name, in the stub's order). RESP2 1, IBM's
     *  "not defined to CICS"; the
     *  stub now answers it too (register X75). Null: the command goes on. */
    private int[] fileFault(String cmd, String file) {
        int[] planned = injected(cmd, file);
        if (planned != null || (!undefinableFile(file) && !undefinedInRegion(file))) {
            return planned;
        }
        return new int[] {12, 1};
    }

    /** #7487: the files the region defines (the CSD's names, install symbols resolved: ZC01FILE, not the template
     *  ZC@ID@FILE), as the stub's files.cfg states them. A task of another instance (ZC02) names a file this region does
     *  not define: FILENOTFOUND, never the first instance's store reached through the template's shape. Not stated
     *  (never called): every definable name is the project's to decide, as before. */
    private java.util.Set<String> regionFiles;

    public CicsTask withRegionFiles(java.util.Set<String> names) {
        this.regionFiles = names;
        return this;
    }

    public boolean undefinedInRegion(String file) {
        java.util.Set<String> defined = root().regionFiles;
        return defined != null && !defined.contains(file.stripTrailing());
    }

    /** #6271 (register X71): the {RESP, RESP2} a scenario's fault plan gives this SEND-MAP / RECEIVE-MAP (`name` the map),
     *  SYNCPOINT or ROLLBACK (`name` "-") -- {0, 0} when none: the command then runs, and a planned one is not performed. */
    public int[] planned(String cmd, String name) {
        int[] p = root().injected(cmd, name);
        return p == null ? new int[] {0, 0} : p;
    }

    /** A planned SEND MAP fault abended the task: thrown so that nothing after the command runs. */
    public static final class SendMapAbended extends RuntimeException {
    }

    /** A SEND MAP that codes no RESP, in a hand-written port: a planned fault abends the task with the command's
     *  condition (IBM CICS TS, SEND MAP) and throws {@link SendMapAbended}. */
    public void checkSendMap(String map) {
        int resp = planned("SEND-MAP", map)[0];
        if (resp != 0) {
            abendOnCondition(resp == 35 ? "TSIOERR" : resp == 38 ? "INVMPSZ" : "INVREQ");
            throw new SendMapAbended();
        }
    }

"""
