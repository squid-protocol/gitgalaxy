package __PACKAGE__.cobolrt.batch;

import __PACKAGE__.batch.CobolFiles;
import __PACKAGE__.batch.DatasetResolver;
import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.nio.charset.Charset;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Iterator;
import java.util.List;
import java.util.Optional;
import java.util.function.Function;
import java.util.function.Supplier;
import __PACKAGE__.cobolrt.Storage;

/**
 * The files of a deterministic port: each SELECT is one DetFile over its FD record's storage. Every operation goes
 * through CobolFiles (so planned statuses -- the harness's fault injection -- apply) and returns the FILE STATUS.
 */
public final class DetFiles {
    private DetFiles() {
    }

    public interface DetFile {
        // [rule RT-FILE-FILE-STATUS]
        String open(String mode);

        String close();

        /** CLOSE ... WITH LOCK (#11410): a CLOSE, after which an OPEN of the file is status 38 (IBM Language Reference,
         *  CLOSE statement and file status 38). */
        default String closeWithLock() {
            throw new UnsupportedOperationException("CLOSE WITH LOCK of a file the det runtime does not lock");
        }

        String readNext();

        /** A keyed READ: the record whose bytes [keyOffset, keyOffset + keyLength) equal the record area's. */
        // [rule RT-FILE-KEYED-READ]
        String readKey(int keyOffset, int keyLength);

        String write(int length);

        String rewrite(int length);

        /** START: position the file at the first record whose key (bytes [keyOffset, keyOffset + keyLength) of the
         *  record area) satisfies `op` ("=", ">" or ">="): READ NEXT continues from there (an indexed file only). */
        default String start(String op, int keyOffset, int keyLength) {
            throw new UnsupportedOperationException("START of a file that is not indexed");
        }

        /** A READ of a relative file at the RELATIVE KEY's value (#11410). */
        default String readSlot(int slot) {
            throw new UnsupportedOperationException("a relative READ of a file that is not relative");
        }

        /** A WRITE of a relative file at the RELATIVE KEY's value (#11410). */
        default String writeSlot(int slot, int length) {
            throw new UnsupportedOperationException("a relative WRITE of a file that is not relative");
        }

        /** A REWRITE of a relative file at the RELATIVE KEY's value (#11410). */
        default String rewriteSlot(int slot, int length) {
            throw new UnsupportedOperationException("a relative REWRITE of a file that is not relative");
        }

        /** A DELETE of a relative file's record at the RELATIVE KEY's value (#11410). */
        default String deleteSlot(int slot) {
            throw new UnsupportedOperationException("a relative DELETE of a file that is not relative");
        }

        /** START of a relative file: position at the first slot that satisfies `op` ("=", ">" or ">=") (#11410). */
        default String startSlot(String op, int slot) {
            throw new UnsupportedOperationException("a relative START of a file that is not relative");
        }

        /** The slot number the last sequential READ of a relative file returned (#11410). */
        default int lastSlot() {
            throw new UnsupportedOperationException("lastSlot of a file that is not relative");
        }

        /** The length of the record the last READ returned (a variable-length file only). */
        default int lastLength() {
            throw new UnsupportedOperationException("lastLength of a file of fixed-length records");
        }
    }

    /** A keyed file with no store the translator could bind: OPEN and CLOSE (their statuses) only; a record
     *  operation is a hole. Exact for a program that opens the file and never reads or writes it. */
    public static final class Unbound implements DetFile {
        private final CobolFiles files;
        private final String dd;
        private boolean opened;

        public Unbound(CobolFiles files, String dd) {
            this.files = files;
            this.dd = dd;
        }

        @Override
        public String open(String mode) {
            if (opened) {
                // IBM file status 41: OPEN of an open file; an injected fault answers first (#12394)
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "41";
            }
            String st = files.open(dd);
            opened = st.startsWith("0");
            return st;
        }

        @Override
        public String close() {
            if (!opened) {
                // IBM file status 42: CLOSE of a file that is not open (#12394)
                String planned = files.planned(dd, CobolFiles.Op.CLOSE);
                return planned != null ? planned : "42";
            }
            String st = files.close(dd);
            opened = !st.startsWith("0");
            return st;
        }

        // [rule RT-FILE-UNBOUND-FILE]
        private static RuntimeException hole() {
            return new __PACKAGE__.cobolrt.Hole("a record operation on a file with no store bound");
        }

        @Override
        public String readNext() {
            throw hole();
        }

        @Override
        public String readKey(int keyOffset, int keyLength) {
            throw hole();
        }

        @Override
        public String write(int length) {
            throw hole();
        }

        @Override
        public String rewrite(int length) {
            throw hole();
        }
    }

    /**
     * A relative file (VSAM RRDS, ORGANIZATION IS RELATIVE) read and written by the RELATIVE KEY's slot number
     * (#11410). The dataset holds each occupied slot as a four-digit slot number then the record, in slot order.
     * Statuses follow IBM (Enterprise COBOL Language Reference, "File status key"): a WRITE of an occupied slot is
     * 22, a READ or REWRITE of an empty slot 23, an operation on a file not open 47 (48 for a WRITE on an INPUT file,
     * 49 for a REWRITE on one not open I-O), an OPEN of an open file 41, a CLOSE of a closed one 42. A slot outside
     * 1 to 9999 and the sequential READ, START and DELETE verbs are holes: the port stops by name, never guesses.
     */
    public static final class Relative implements DetFile {
        private boolean locked;

        private final CobolFiles files;
        private final String dd;
        private final Supplier<Path> path;
        private final Storage rec;
        private final int offset;
        private final int reclen;
        private final java.util.TreeMap<Integer, byte[]> slots = new java.util.TreeMap<>();
        private boolean opened;
        private String mode = "";
        private boolean changed;
        private Path heldPath;
        /** #11410: the next sequential READ returns the first slot at or after this one; the last slot it returned. */
        private int pos = 1;
        private int lastSlot;
        private int keyDigits;

        public Relative(CobolFiles files, String dd, Supplier<Path> path, Storage rec, int offset, int reclen) {
            this.files = files;
            this.dd = dd;
            this.path = path;
            this.rec = rec;
            this.offset = offset;
            this.reclen = reclen;
        }

        private static RuntimeException hole(String what) {
            return new __PACKAGE__.cobolrt.Hole(what + " on a relative file: not modelled");
        }

        @Override
        public String open(String mode) {
            if (locked) {
                // IBM file status 38: OPEN of a file closed WITH LOCK; an injected fault answers first (F1, AIXAFLK #11410)
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "38";
            }
            if (opened) {
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "41";
            }
            Path p = path.get();
            boolean input = mode.equals("INPUT") || mode.equals("I-O") || mode.equals("EXTEND");
            String st = files.open(dd, p, input);
            if (!st.startsWith("0")) {
                return st;
            }
            slots.clear();
            changed = false;
            pos = 1;
            heldPath = p;
            try {
                if (input) {
                    byte[] all = Files.readAllBytes(p);
                    int w = 4 + reclen;
                    for (int i = 0; i + w <= all.length; i += w) {
                        int slot = Integer.parseInt(new String(all, i, 4, java.nio.charset.StandardCharsets.US_ASCII));
                        slots.put(slot, Arrays.copyOfRange(all, i + 4, i + w));
                    }
                } else {
                    changed = true;
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            this.mode = mode;
            opened = true;
            return st;
        }

        // [rule RT-FILE-CLOSE-LOCK]
        @Override
        public String closeWithLock() {
            String st = close();
            if (st.startsWith("0")) {
                locked = true;
            }
            return st;
        }

        @Override
        public String close() {
            if (!opened) {
                String planned = files.planned(dd, CobolFiles.Op.CLOSE);
                return planned != null ? planned : "42";
            }
            String st = files.close(dd, () -> {
                if (changed && !mode.equals("INPUT")) {
                    try (OutputStream o = Files.newOutputStream(heldPath)) {
                        for (java.util.Map.Entry<Integer, byte[]> e : slots.entrySet()) {
                            o.write(String.format("%04d", e.getKey()).getBytes(java.nio.charset.StandardCharsets.US_ASCII));
                            o.write(e.getValue());
                        }
                    }
                }
            });
            opened = !st.startsWith("0");
            return st;
        }

        // [rule RT-FILE-RELATIVE]
        @Override
        public String readNext() {
            if (!opened || mode.equals("OUTPUT") || mode.equals("EXTEND")) {
                String planned = files.planned(dd, CobolFiles.Op.READ);
                return planned != null ? planned : "47";
            }
            CobolFiles.Read<java.util.Map.Entry<Integer, byte[]>> r =
                    files.readNext(dd, slots.tailMap(pos, true).entrySet().iterator());
            if (r.record() != null) {
                int slot = r.record().getKey();
                pos = slot + 1;
                if (keyDigits > 0 && slot >= Math.pow(10, keyDigits)) {
                    // IBM file status 14: the relative record number has more significant digits than the RELATIVE KEY
                    // item holds; the record is not delivered and the key item is left as it was
                    return "14";
                }
                System.arraycopy(r.record().getValue(), 0, rec.bytes, offset, reclen);
                lastSlot = slot;
            }
            return r.status();
        }

        // [rule RT-FILE-RELATIVE]
        /** The digits of the RELATIVE KEY item (#11410): a sequential READ of a slot past them is status 14. */
        public Relative withKeyDigits(int digits) {
            this.keyDigits = digits;
            return this;
        }

        // [rule RT-FILE-RELATIVE]
        @Override
        public int lastSlot() {
            return lastSlot;
        }

        // [rule RT-FILE-RELATIVE]
        @Override
        public String startSlot(String op, int slot) {
            if (!opened || mode.equals("OUTPUT") || mode.equals("EXTEND")) {
                String planned = files.planned(dd, CobolFiles.Op.START);
                return planned != null ? planned : "47";
            }
            int k = checked(slot);
            return files.start(dd, () -> {
                java.util.Map.Entry<Integer, byte[]> e = op.equals(">") ? slots.higherEntry(k) : slots.ceilingEntry(k);
                if (e == null || (op.equals("=") && e.getKey() != k)) {
                    return false;
                }
                pos = e.getKey();
                return true;
            });
        }

        // [rule RT-FILE-RELATIVE]
        @Override
        public String deleteSlot(int slot) {
            if (!opened || !mode.equals("I-O")) {
                String planned = files.planned(dd, CobolFiles.Op.DELETE);
                return planned != null ? planned : opened ? "49" : "47";
            }
            int k = checked(slot);
            if (!slots.containsKey(k)) {
                String planned = files.planned(dd, CobolFiles.Op.DELETE);
                return planned != null ? planned : "23";
            }
            return files.delete(dd, () -> {
                slots.remove(k);
                changed = true;
            });
        }

        @Override
        public String readKey(int keyOffset, int keyLength) {
            throw hole("a keyed READ by a record key");
        }

        @Override
        public String write(int length) {
            throw hole("a WRITE with no RELATIVE KEY value");
        }

        @Override
        public String rewrite(int length) {
            throw hole("a REWRITE with no RELATIVE KEY value");
        }

        // [rule RT-FILE-RELATIVE]
        private int checked(int slot) {
            if (slot < 1 || slot > 9999) {
                throw hole("RELATIVE KEY " + slot + " outside 1 to 9999");
            }
            return slot;
        }

        // [rule RT-FILE-FILE-STATUS]
        @Override
        public String readSlot(int slot) {
            if (!opened || mode.equals("OUTPUT") || mode.equals("EXTEND")) {
                String planned = files.planned(dd, CobolFiles.Op.READ);
                return planned != null ? planned : "47";
            }
            int k = checked(slot);
            CobolFiles.Read<byte[]> r = files.read(dd, () -> Optional.ofNullable(slots.get(k)));
            if (r.record() != null) {
                System.arraycopy(r.record(), 0, rec.bytes, offset, reclen);
            }
            return r.status();
        }

        // [rule RT-FILE-FILE-STATUS]
        @Override
        public String writeSlot(int slot, int length) {
            if (!opened || mode.equals("INPUT")) {
                String planned = files.planned(dd, CobolFiles.Op.WRITE);
                return planned != null ? planned : opened ? "48" : "47";
            }
            int k = checked(slot);
            byte[] b = Arrays.copyOfRange(rec.bytes, offset, offset + reclen);
            return files.writeKeyed(dd, () -> slots.containsKey(k), () -> {
                slots.put(k, b);
                changed = true;
            });
        }

        // [rule RT-FILE-FILE-STATUS]
        @Override
        public String rewriteSlot(int slot, int length) {
            if (!opened || !mode.equals("I-O")) {
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : opened ? "49" : "47";
            }
            int k = checked(slot);
            byte[] b = Arrays.copyOfRange(rec.bytes, offset, offset + reclen);
            return files.rewriteKeyed(dd, () -> slots.containsKey(k), () -> {
                slots.put(k, b);
                changed = true;
            });
        }
    }

    /** A sequential (QSAM) dataset: fixed-length records, read and written as raw bytes. */
    public static final class Sequential implements DetFile {
        private boolean locked;

        private final CobolFiles files;
        private final String dd;
        private final Supplier<Path> path;
        private final Storage rec;
        private final int offset;
        private final int reclen;
        private Iterator<byte[]> cursor;
        private OutputStream out;
        /** An I-O file: its records (REWRITE replaces one in place; CLOSE writes them back) and the index of the
         *  record the last successful READ returned (-1 when the last request was not one). */
        private List<byte[]> held;
        private boolean changed;
        private int lastRead = -1;
        private Path heldPath;
        /** The open mode's rights (IBM file status 47, 48, 49): READ needs INPUT or I-O, WRITE needs OUTPUT or EXTEND
         *  on a sequential file, REWRITE needs I-O. All false while the file is closed. */
        private boolean readable;
        private boolean writable;
        private boolean updatable;
        private boolean opened;
        private boolean closeRan;

        public Sequential(CobolFiles files, String dd, Supplier<Path> path, Storage rec, int offset, int reclen) {
            this.files = files;
            this.dd = dd;
            this.path = path;
            this.rec = rec;
            this.offset = offset;
            this.reclen = reclen;
        }

        @Override
        public String open(String mode) {
            if (locked) {
                // IBM file status 38: OPEN of a file closed WITH LOCK; an injected fault answers first (F1, AIXAFLK #11410)
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "38";
            }
            if (opened) {
                // IBM file status 41: OPEN of an open file; an injected fault answers first (#12394)
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "41";
            }
            Path p = path.get();
            List<Path> parts = DatasetResolver.parts(dd, mode, p);
            boolean input = mode.equals("INPUT") || mode.equals("I-O");
            String planned = files.planned(dd, CobolFiles.Op.OPEN);
            // any injected OPEN status but a successful one other than 00 answers for the statement and the file is not
            // touched (an OPEN EXTEND leaves no file behind), so an injected 00 leaves it closed, as the oracle does
            // (#12394); any other first digit 0 (04; #11193) means the file is open
            if (planned != null && (!planned.startsWith("0") || planned.equals("00"))) {
                return planned;
            }
            // IBM file status 35 (F1, AIXAFLK #11410): OPEN EXTEND of a non-OPTIONAL file that is not there
            String st = (input || mode.equals("EXTEND")) && (p == null || !Files.exists(p)) ? "35" : "00";
            if (!st.startsWith("0")) {
                return st;
            }
            readable = input;
            writable = !input;
            updatable = mode.equals("I-O");
            opened = true;
            try {
                if (input) {
                    List<byte[]> recs = new ArrayList<>();
                    for (Path part : parts == null ? java.util.Collections.singletonList(p) : parts) {
                        byte[] all = Files.readAllBytes(part);
                        if (parts != null && all.length % reclen != 0) {
                            throw new UnsupportedOperationException(dd + " concatenates " + part.getFileName()
                                    + ", whose length is no multiple of the " + reclen + " byte record (#4891)");
                        }
                        for (int i = 0; i + reclen <= all.length; i += reclen) {
                            recs.add(Arrays.copyOfRange(all, i, i + reclen));
                        }
                    }
                    cursor = recs.iterator();
                    if (mode.equals("I-O") && parts == null) {
                        held = recs;
                        heldPath = p;
                        changed = false;
                        lastRead = -1;
                        cursor = null;
                    }
                } else if (p != null) {
                    if (p.getParent() != null) {
                        Files.createDirectories(p.getParent());
                    }
                    out = mode.equals("EXTEND")
                            ? Files.newOutputStream(p, StandardOpenOption.CREATE, StandardOpenOption.APPEND)
                            : Files.newOutputStream(p);
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            return planned != null ? planned : st;
        }

        // [rule RT-FILE-CLOSE-LOCK]
        @Override
        public String closeWithLock() {
            closeRan = false;
            String st = close();
            // an injected CLOSE status answers for the statement and the file is not touched, so it is not locked
            if (st.startsWith("0") && closeRan) {
                locked = true;
            }
            return st;
        }

        @Override
        public String close() {
            if (!opened) {
                // IBM file status 42: CLOSE of a file that is not open (F1, AIXAFLK #11410)
                String planned = files.planned(dd, CobolFiles.Op.CLOSE);
                return planned != null ? planned : "42";
            }
            String st = files.close(dd, () -> {
                closeRan = true;
                if (out != null) {
                    out.close();
                    out = null;
                }
                if (held != null) {
                    if (changed) {
                        try (OutputStream o = Files.newOutputStream(heldPath)) {
                            for (byte[] r : held) {
                                o.write(r);
                            }
                        }
                    }
                    held = null;
                    cursor = null;
                    lastRead = -1;
                }
            });
            if (st.startsWith("0")) {
                opened = false;
                readable = false;
                writable = false;
                updatable = false;
            }
            return st;
        }

        @Override
        public String readNext() {
            if (!readable) {
                // IBM file status 47: READ of a file not open INPUT or I-O (#7065, AIXAFES)
                String planned = files.planned(dd, CobolFiles.Op.READ);
                return planned != null ? planned : "47";
            }
            if (held != null && cursor == null) {
                cursor = held.iterator();
                lastRead = -1;
            }
            CobolFiles.Read<byte[]> r = files.readNext(dd, cursor != null ? cursor : List.<byte[]>of().iterator());
            if (r.record() != null) {
                System.arraycopy(r.record(), 0, rec.bytes, offset, reclen);
                lastRead = held != null ? lastRead + 1 : -1;
            } else {
                lastRead = -1;
            }
            return r.status();
        }

        @Override
        public String readKey(int keyOffset, int keyLength) {
            throw new UnsupportedOperationException("keyed READ of a sequential file");
        }

        @Override
        public String write(int length) {
            if (!writable) {
                // IBM file status 48: WRITE of a sequential file not open OUTPUT or EXTEND (#7065, AIXAFES)
                String planned = files.planned(dd, CobolFiles.Op.WRITE);
                return planned != null ? planned : "48";
            }
            byte[] b = Arrays.copyOfRange(rec.bytes, offset, offset + reclen);
            return files.write(dd, () -> {
                if (out != null) {
                    out.write(b);
                }
            });
        }

        /** REWRITE replaces the record the last successful READ returned (IBM: that READ must be the last request
         *  on the file; else status 43) with the record area. A file open in another mode is status 49 (IBM Language
         *  Reference, file status 49: REWRITE on a file not open I-O). */
        // [rule RT-FILE-FILE-STATUS]
        @Override
        public String rewrite(int length) {
            if (!updatable) {
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "49";
            }
            if (held == null) {
                throw new UnsupportedOperationException("REWRITE of a concatenated sequential file");
            }
            int at = lastRead;
            lastRead = -1;
            if (at < 0) {
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "43";
            }
            byte[] b = Arrays.copyOfRange(rec.bytes, offset, offset + reclen);
            return files.rewrite(dd, () -> {
                held.set(at, b);
                changed = true;
            });
        }
    }

    /**
     * A sequential file of variable-length records (RECORD IS VARYING ... DEPENDING ON): each WRITE writes as many
     * bytes of the record area as the DEPENDING ON item holds, framed as GnuCOBOL frames a variable-length record
     * (COB_VARSEQ_FORMAT 0: the length as a big-endian halfword, two zero bytes, then the data). A length outside
     * the FD's FROM / TO range is status 44 (a boundary violation), and nothing is written. Input is read
     * (a READ statement, or a SORT / MERGE USING): each record is read at its own length, the rest of the record area
     * is spaces (as GnuCOBOL leaves it) and lastLength() is the length read. Opened I-O (#11410) the file is held in
     * memory: REWRITE replaces the record the last READ returned, at that record's own length (another length is
     * status 44), and CLOSE writes the records back. A keyed READ is refused by the translator.
     */
    public static final class VarSequential implements DetFile {
        private boolean locked;
        private boolean opened;

        private final CobolFiles files;
        private final String dd;
        private final Supplier<Path> path;
        private final Storage rec;
        private final int offset;
        private final int min;
        private final int max;
        private Iterator<byte[]> cursor;
        private int last;
        private OutputStream out;
        /** An I-O file (#11410): its records (REWRITE replaces one in place, at the length it has; CLOSE frames
         *  them back) and the index of the record the last successful READ returned (-1 when the last request
         *  was not one). */
        private List<byte[]> held;
        private boolean changed;
        private int lastRead = -1;
        private Path heldPath;
        /** The open mode's rights (IBM file status 47, 48, 49): READ needs INPUT or I-O, WRITE needs OUTPUT or EXTEND
         *  on a sequential file, REWRITE needs I-O. All false while the file is closed. */
        private boolean readable;
        private boolean writable;
        private boolean updatable;

        public VarSequential(CobolFiles files, String dd, Supplier<Path> path, Storage rec, int offset, int min,
                int max) {
            this.files = files;
            this.dd = dd;
            this.path = path;
            this.rec = rec;
            this.offset = offset;
            this.min = min;
            this.max = max;
        }

        @Override
        public String open(String mode) {
            if (locked) {
                // IBM file status 38: OPEN of a file closed WITH LOCK; an injected fault answers first (F1, AIXAFLK #11410)
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "38";
            }
            if (opened) {
                // IBM file status 41: OPEN of an open file; an injected fault answers first (#12394)
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "41";
            }
            boolean input = mode.equals("INPUT") || mode.equals("I-O");
            Path p = path.get();
            List<Path> parts = DatasetResolver.parts(dd, mode, p);
            if (mode.equals("I-O") && parts != null) {
                throw new UnsupportedOperationException("OPEN I-O of the concatenated variable-length file " + dd);
            }
            // IBM file status 35 (F1, AIXAFLK #11410): OPEN EXTEND of a non-OPTIONAL file that is not there
            String st = files.open(dd, p, input || mode.equals("EXTEND"));
            if (!st.startsWith("0")) {
                return st;
            }
            readable = input;
            writable = !input;
            updatable = mode.equals("I-O");
            opened = true;
            try {
                if (input) {
                    List<byte[]> recs = new ArrayList<>();
                    for (Path part : parts == null ? java.util.Collections.singletonList(p) : parts) {
                        recs.addAll(frames(Files.readAllBytes(part)));
                    }
                    cursor = recs.iterator();
                    if (mode.equals("I-O")) {
                        held = recs;
                        heldPath = p;
                        changed = false;
                        lastRead = -1;
                        cursor = null;
                    }
                } else if (p != null) {
                    if (p.getParent() != null) {
                        Files.createDirectories(p.getParent());
                    }
                    out = mode.equals("EXTEND")
                            ? Files.newOutputStream(p, StandardOpenOption.CREATE, StandardOpenOption.APPEND)
                            : Files.newOutputStream(p);
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            return st;
        }

        // [rule RT-FILE-CLOSE-LOCK]
        @Override
        public String closeWithLock() {
            String st = close();
            if (st.startsWith("0")) {
                locked = true;
            }
            return st;
        }

        @Override
        public String close() {
            if (!opened) {
                // IBM file status 42: CLOSE of a file that is not open
                String planned = files.planned(dd, CobolFiles.Op.CLOSE);
                return planned != null ? planned : "42";
            }
            String closed = files.close(dd, () -> {
                if (out != null) {
                    out.close();
                    out = null;
                }
                if (held != null) {
                    if (changed) {
                        try (OutputStream o = Files.newOutputStream(heldPath)) {
                            for (byte[] r : held) {
                                o.write(new byte[] {(byte) (r.length >> 8), (byte) r.length, 0, 0});
                                o.write(r);
                            }
                        }
                    }
                    held = null;
                    cursor = null;
                    lastRead = -1;
                }
            });
            if (closed.startsWith("0")) {
                opened = false;
                readable = false;
                writable = false;
                updatable = false;
            }
            return closed;
        }

        /** The data of each record of a file framed as write() frames it; a frame that is not is no file of ours. */
        private List<byte[]> frames(byte[] all) {
            List<byte[]> recs = new ArrayList<>();
            int i = 0;
            while (i < all.length) {
                int n = i + 4 <= all.length ? ((all[i] & 0xff) << 8) | (all[i + 1] & 0xff) : -1;
                if (n < min || n > max || all[i + 2] != 0 || all[i + 3] != 0 || i + 4 + n > all.length) {
                    throw new UnsupportedOperationException("a record of the variable-length file " + dd
                            + " is not framed as GnuCOBOL frames one, or is outside " + min + ".." + max + " bytes");
                }
                recs.add(Arrays.copyOfRange(all, i + 4, i + 4 + n));
                i += 4 + n;
            }
            return recs;
        }

        @Override
        public String readNext() {
            if (!readable) {
                // IBM file status 47: READ of a file not open INPUT or I-O (#7065, AIXAFES)
                String planned = files.planned(dd, CobolFiles.Op.READ);
                return planned != null ? planned : "47";
            }
            if (held != null && cursor == null) {
                cursor = held.iterator();
                lastRead = -1;
            }
            CobolFiles.Read<byte[]> r = files.readNext(dd, cursor != null ? cursor : List.<byte[]>of().iterator());
            if (r.record() != null) {
                last = r.record().length;
                System.arraycopy(r.record(), 0, rec.bytes, offset, last);
                Arrays.fill(rec.bytes, offset + last, offset + max, (byte) ' ');
                lastRead = held != null ? lastRead + 1 : -1;
            } else {
                lastRead = -1;
            }
            return r.status();
        }

        @Override
        public int lastLength() {
            return last;
        }

        @Override
        public String readKey(int keyOffset, int keyLength) {
            throw new UnsupportedOperationException("keyed READ of a sequential file");
        }

        @Override
        public String write(int length) {
            if (!writable) {
                // IBM file status 48: WRITE of a sequential file not open OUTPUT or EXTEND (#7065, AIXAFES)
                String planned = files.planned(dd, CobolFiles.Op.WRITE);
                return planned != null ? planned : "48";
            }
            if (length < min || length > max) {
                return "44";
            }
            byte[] b = new byte[4 + length];
            b[0] = (byte) (length >> 8);
            b[1] = (byte) length;
            System.arraycopy(rec.bytes, offset, b, 4, length);
            return files.write(dd, () -> {
                if (out != null) {
                    out.write(b);
                }
            });
        }

        // [rule RT-FILE-FILE-STATUS]
        @Override
        public String rewrite(int length) {
            if (!updatable) {
                // IBM file status 49: REWRITE of a file not open I-O
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "49";
            }
            int at = lastRead;
            lastRead = -1;
            if (at < 0) {
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "43";
            }
            if (length != held.get(at).length) {
                // a sequential REWRITE cannot change the record's length (IBM: boundary violation); a planned fault
                // is the stub's, and it answers first
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "44";
            }
            byte[] b = Arrays.copyOfRange(rec.bytes, offset, offset + length);
            return files.rewrite(dd, () -> {
                held.set(at, b);
                changed = true;
            });
        }
    }

    /**
     * An indexed (VSAM KSDS) file kept in a repository: records are entities, converted with the generated
     * fromRecord / toRecord. Records are found by comparing key bytes (any key, primary or alternate); the
     * sequential order is the primary key's EBCDIC (cp037) collating sequence, as VSAM's.
     */
    /** #11410: the length of each record of a variable-length KSDS, by DD then primary-key bytes. The entity holds the
     *  record padded to the FD's largest size, so the length a record has lives here: the equivalence test seeds it
     *  from the framed input, a WRITE / REWRITE sets it and a READ reports it. A record with no entry is the
     *  largest size. */
    private static final java.util.Map<String, java.util.Map<String, Integer>> KSDS_LENGTHS =
            new java.util.concurrent.ConcurrentHashMap<>();

    private static java.util.Map<String, Integer> ksdsLengths(String dd) {
        return KSDS_LENGTHS.computeIfAbsent(dd, k -> new java.util.concurrent.ConcurrentHashMap<>());
    }

    private static String ksdsKey(byte[] key) {
        return new String(key, java.nio.charset.StandardCharsets.ISO_8859_1);
    }

    /** The test's seed: the record with this primary key is `length` bytes long. */
    public static void seedKsdsLength(String dd, byte[] key, int length) {
        ksdsLengths(dd).put(ksdsKey(key), length);
    }

    /** The test's dump: the length of the record with this primary key (`dflt` when none is recorded). */
    public static int ksdsLength(String dd, byte[] key, int dflt) {
        return ksdsLengths(dd).getOrDefault(ksdsKey(key), dflt);
    }

    public static void forgetKsdsLengths(String dd) {
        ksdsLengths(dd).clear();
    }

    public static final class Indexed<E> implements DetFile {
        private boolean locked;

        private static final Charset EBCDIC = Charset.forName("IBM037");
        private final CobolFiles files;
        private final String dd;
        private final Storage rec;
        private final int offset;
        private final int reclen;
        private final int keyOffset;
        private final int keyLength;
        private final Supplier<List<E>> all;
        private final Function<E, byte[]> toRecord;
        private final Function<byte[], E> fromRecord;
        private final java.util.function.Consumer<E> save;
        private final Charset cs;
        private Iterator<byte[]> cursor;
        // #5561: the file's own state, for a CALLed program that OPENs in one call and READs in the next: 41 an OPEN
        // of an open file, 42 a CLOSE of a closed one, 47 a READ of a file not open, 46 a sequential READ after the
        // end of file (ISO / IBM file statuses)
        private boolean opened;
        // #11410: the mode of the open, for WRITE (48 on an INPUT file) and REWRITE (49 unless I-O)
        private String mode = "";
        private boolean atEnd;
        // #11410: ACCESS MODE IS SEQUENTIAL: a REWRITE needs a successful READ as the file's last request (else 43)
        private boolean sequentialRewrite;
        private boolean lastReadOk;
        // #11410: ACCESS SEQUENTIAL, OPEN OUTPUT: the last key written, which the next one must be above (else 21)
        private byte[] lastWritten;
        private Function<byte[], Optional<E>> byId;  // the repository's findById on the key's id, when it has one
        // #11410: RECORD VARYING min TO max (a variable-length KSDS): each record's length, by primary key
        private int vmin = -1;
        private int vmax = -1;
        private java.util.Map<String, Integer> lengths;
        private int last;
        private boolean seqAccess;

        /** The FD is RECORD VARYING FROM min TO max: WRITE / REWRITE at a length outside it is status 44 (IBM, file
         *  status 44: a record outside the file's bounds), a REWRITE may change the length (a KSDS, unlike a
         *  sequential file), and READ reports each record's length (lastLength) and status 04 when it is outside. */
        public Indexed<E> withVarying(int min, int max, boolean sequentialAccess) {
            seqAccess = sequentialAccess;
            vmin = min;
            vmax = max;
            lengths = ksdsLengths(dd);
            return this;
        }

        private int lengthOf(byte[] record) {
            return lengths.getOrDefault(ksdsKey(Arrays.copyOfRange(record, keyOffset, keyOffset + keyLength)), reclen);
        }

        /** After a READ copied `record` into the area: its length, the rest of the area spaces, and 04 (IBM: the
         *  record's length is outside the FD's bounds) when that length is outside them. */
        private String afterRead(byte[] record, String status) {
            if (vmin < 0 || record == null) {
                return status;
            }
            last = lengthOf(record);
            Arrays.fill(rec.bytes, offset + last, offset + reclen, (byte) ' ');
            return status.startsWith("0") && (last < vmin || last > vmax) ? "04" : status;
        }

        @Override
        public int lastLength() {
            if (vmin < 0) {
                throw new UnsupportedOperationException("lastLength of a file of fixed-length records");
            }
            return last;
        }

        /** ACCESS MODE IS SEQUENTIAL (IBM Language Reference, REWRITE statement, file status 43): REWRITE answers 43
         *  unless the last request on the file was a successful READ. */
        public Indexed<E> withSequentialRewrite() {
            this.sequentialRewrite = true;
            return this;
        }

        /** A primary-key READ / WRITE / REWRITE through findById (verified against the key bytes). */
        public Indexed<E> withFindById(Function<byte[], Optional<E>> byId) {
            this.byId = byId;
            return this;
        }

        public Indexed(CobolFiles files, String dd, Storage rec, int offset, int reclen, int keyOffset, int keyLength,
                       Supplier<List<E>> all, Function<E, byte[]> toRecord, Function<byte[], E> fromRecord,
                       java.util.function.Consumer<E> save, Charset cs) {
            this.files = files;
            this.dd = dd;
            this.rec = rec;
            this.offset = offset;
            this.reclen = reclen;
            this.keyOffset = keyOffset;
            this.keyLength = keyLength;
            this.all = all;
            this.toRecord = toRecord;
            this.fromRecord = fromRecord;
            this.save = save;
            this.cs = cs;
        }

        private List<byte[]> records() {
            List<byte[]> out = new ArrayList<>();
            for (E e : all.get()) {
                byte[] b = Arrays.copyOf(toRecord.apply(e), reclen);
                out.add(b);
            }
            out.sort(Comparator.comparing(b -> new String(b, keyOffset, keyLength, cs).getBytes(EBCDIC),
                    Arrays::compareUnsigned));
            return out;
        }

        private Optional<byte[]> find(int off, int len, byte[] key) {
            if (byId != null && off == keyOffset && len == keyLength) {
                byte[] rec = new byte[keyOffset + keyLength];
                System.arraycopy(key, 0, rec, keyOffset, Math.min(key.length, keyLength));
                Optional<E> e;
                try {
                    e = byId.apply(rec);
                } catch (RuntimeException notAnId) {
                    return Optional.empty();
                }
                return e.map(x -> Arrays.copyOf(toRecord.apply(x), reclen))
                        .filter(b -> Arrays.equals(b, off, off + len, key, 0, len));
            }
            for (byte[] b : records()) {
                if (Arrays.equals(b, off, off + len, key, 0, len)) {
                    return Optional.of(b);
                }
            }
            return Optional.empty();
        }

        @Override
        public String open(String mode) {
            if (locked) {
                // IBM file status 38: OPEN of a file closed WITH LOCK; an injected fault answers first (F1, AIXAFLK #11410)
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "38";
            }
            if (opened) {
                String planned = files.planned(dd, CobolFiles.Op.OPEN);
                return planned != null ? planned : "41";
            }
            String st = files.open(dd);
            if (st.startsWith("0")) {
                cursor = records().iterator();
                this.mode = mode;
                opened = true;
                atEnd = false;
                lastWritten = null;
            }
            return st;
        }

        // [rule RT-FILE-CLOSE-LOCK]
        @Override
        public String closeWithLock() {
            String st = close();
            if (st.startsWith("0")) {
                locked = true;
            }
            return st;
        }

        @Override
        public String close() {
            if (!opened) {
                String planned = files.planned(dd, CobolFiles.Op.CLOSE);
                return planned != null ? planned : "42";
            }
            String st = files.close(dd);
            if (st.startsWith("0")) {
                opened = false;
            }
            return st;
        }

        @Override
        public String readNext() {
            if (!opened) {
                String planned = files.planned(dd, CobolFiles.Op.READ);
                return planned != null ? planned : "47";
            }
            if (atEnd) {
                String planned = files.planned(dd, CobolFiles.Op.READ);
                return planned != null ? planned : "46";
            }
            CobolFiles.Read<byte[]> r = files.readNext(dd, cursor != null ? cursor : List.<byte[]>of().iterator());
            if (r.record() != null) {
                System.arraycopy(r.record(), 0, rec.bytes, offset, reclen);
            }
            atEnd = r.status().equals("10");
            lastReadOk = r.status().startsWith("0");
            return afterRead(r.record(), r.status());
        }

        /** #11410 (AIXAKSD): START by the primary key or an ALTERNATE RECORD KEY (IBM, START statement; file status 23
         *  when no record satisfies the condition, 47 when the file is not open INPUT or I-O). The records are taken in
         *  the key's order, those with an equal alternate key in the order they were added; READ NEXT then goes on
         *  from the first one the condition accepts. A planned fault answers without moving the position. */
        @Override
        public String start(String op, int off, int len) {
            lastReadOk = false;
            if (!opened || mode.equals("OUTPUT") || mode.equals("EXTEND")) {
                String planned = files.planned(dd, CobolFiles.Op.START);
                return planned != null ? planned : "47";
            }
            boolean declared = off == keyOffset && len == keyLength;
            for (int[] a : alternates) {
                declared |= a[0] == off && a[1] == len;
            }
            if (!declared) {
                throw new UnsupportedOperationException("START on a field that is not a key of the file");
            }
            byte[] key = ebcdic(Arrays.copyOfRange(rec.bytes, offset + off, offset + off + len));
            return files.start(dd, () -> {
                List<byte[]> byKey = new ArrayList<>();
                for (E e : all.get()) {
                    byKey.add(Arrays.copyOf(toRecord.apply(e), reclen));
                }
                byKey.sort(Comparator.comparing(b -> ebcdic(Arrays.copyOfRange(b, off, off + len)),
                        Arrays::compareUnsigned));
                List<byte[]> from = new ArrayList<>();
                boolean equal = false;
                for (byte[] b : byKey) {
                    int c = Arrays.compareUnsigned(ebcdic(Arrays.copyOfRange(b, off, off + len)), key);
                    equal |= c == 0;
                    if (c > 0 || (c == 0 && !op.equals(">"))) {
                        from.add(b);
                    }
                }
                cursor = from.iterator();
                atEnd = false;
                return op.equals("=") ? equal : !from.isEmpty();
            });
        }

        private byte[] ebcdic(byte[] b) {
            return new String(b, cs).getBytes(EBCDIC);
        }

        @Override
        public String readKey(int off, int len) {
            lastReadOk = false;
            if (!opened) {
                String planned = files.planned(dd, CobolFiles.Op.READ);
                return planned != null ? planned : "47";
            }
            byte[] key = Arrays.copyOfRange(rec.bytes, offset + off, offset + off + len);
            CobolFiles.Read<byte[]> r = files.read(dd, () -> find(off, len, key));
            if (r.record() != null) {
                System.arraycopy(r.record(), 0, rec.bytes, offset, reclen);
            }
            lastReadOk = r.status().startsWith("0");
            return afterRead(r.record(), r.status());
        }

        private byte[] area() {
            return Arrays.copyOfRange(rec.bytes, offset, offset + reclen);
        }

        /** #11410: the ALTERNATE RECORD KEYs, each {offset, length, 1 when WITH DUPLICATES}. */
        private int[][] alternates = new int[0][];

        /** Declares the alternate keys (offset, length, duplicates) triples: WRITE and REWRITE then answer 22 for a
         *  duplicate on a unique one and 02 for a duplicate on a WITH DUPLICATES one (IBM, WRITE / REWRITE statement,
         *  file status 02 and 22). */
        public Indexed<E> withAlternates(Object... triples) {
            alternates = new int[triples.length / 3][];
            for (int i = 0; i < alternates.length; i++) {
                alternates[i] = new int[] {(Integer) triples[3 * i], (Integer) triples[3 * i + 1],
                        Boolean.TRUE.equals(triples[3 * i + 2]) ? 1 : 0};
            }
            return this;
        }

        /** 0: no alternate key clashes; 2: only WITH DUPLICATES keys repeat one; 22: a unique key repeats one. The
         *  record `b` itself (same primary key) is not another record. */
        private int alternateClash(byte[] b) {
            if (alternates.length == 0) {
                return 0;
            }
            int clash = 0;
            for (byte[] other : records()) {
                if (Arrays.equals(other, keyOffset, keyOffset + keyLength, b, keyOffset, keyOffset + keyLength)) {
                    continue;
                }
                for (int[] a : alternates) {
                    if (Arrays.equals(other, a[0], a[0] + a[1], b, a[0], a[0] + a[1])) {
                        if (a[2] == 0) {
                            return 22;
                        }
                        clash = 2;
                    }
                }
            }
            return clash;
        }

        private String keyed(boolean write, int length) {
            byte[] b = area();
            if (vmin >= 0) {  // the record is `length` bytes: the rest of its stored area is spaces
                Arrays.fill(b, length, reclen, (byte) ' ');
            }
            byte[] key = Arrays.copyOfRange(b, keyOffset, keyOffset + keyLength);
            int clash = alternateClash(b);
            java.util.function.BooleanSupplier exists = () -> find(keyOffset, keyLength, key).isPresent();
            Runnable run = () -> {
                save.accept(fromRecord.apply(b));
                if (vmin >= 0) {
                    lengths.put(ksdsKey(key), length);
                }
            };
            if (write) {
                String st = files.writeKeyed(dd, () -> exists.getAsBoolean() || clash == 22, run::run);
                return st.equals("00") && clash == 2 ? "02" : st;
            }
            // REWRITE of a record whose unique alternate key another record holds: 22, nothing replaced
            String st = files.rewriteKeyed(dd, exists, clash == 22 ? () -> { } : run::run);
            return clash == 22 && st.equals("00") ? "22" : st.equals("00") && clash == 2 ? "02" : st;
        }

        @Override
        public String write(int length) {
            lastReadOk = false;
            if (opened && mode.equals("INPUT")) {
                String planned = files.planned(dd, CobolFiles.Op.WRITE);
                return planned != null ? planned : "48"; // IBM Language Reference, file status 48: WRITE on a file not open OUTPUT, I-O or EXTEND
            }
            if (vmin >= 0 && seqAccess && mode.equals("I-O")) {
                // a sequential-access KSDS takes WRITE only under OUTPUT or EXTEND (IBM Language Reference, WRITE statement,
                // file status 48); GnuCOBOL gives 48 too (#11410, AIXAVAR), before it looks at the length
                String planned = files.planned(dd, CobolFiles.Op.WRITE);
                return planned != null ? planned : "48";
            }
            if (vmin >= 0 && (length < vmin || length > vmax)) {
                return "44"; // IBM Language Reference, file status 44: a record outside the file's bounds
            }
            // ACCESS SEQUENTIAL is what declares sequentialRewrite, so it marks the access mode here too
            if (!(opened && sequentialRewrite && mode.equals("OUTPUT"))) {
                return keyed(true, length);
            }
            byte[] key = ebcdic(Arrays.copyOfRange(rec.bytes, offset + keyOffset, offset + keyOffset + keyLength));
            if (lastWritten != null && Arrays.compareUnsigned(key, lastWritten) <= 0) {
                String planned = files.planned(dd, CobolFiles.Op.WRITE);
                // IBM Language Reference, file status 21: a sequentially accessed KSDS takes ascending keys only
                return planned != null ? planned : "21";
            }
            String st = keyed(true, length);
            if (st.startsWith("0")) {
                lastWritten = key;
            }
            return st;
        }

        @Override
        public String rewrite(int length) {
            boolean read = lastReadOk;
            lastReadOk = false;
            if (opened && !mode.equals("I-O")) {
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "49"; // IBM Language Reference, file status 49: REWRITE on a file not open I-O
            }
            if (opened && sequentialRewrite && !read) {
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "43"; // IBM Language Reference, file status 43: no READ before the REWRITE
            }
            if (vmin >= 0 && (length < vmin || length > vmax)) {
                String planned = files.planned(dd, CobolFiles.Op.REWRITE);
                return planned != null ? planned : "44";
            }
            return keyed(false, length);
        }
    }
}
