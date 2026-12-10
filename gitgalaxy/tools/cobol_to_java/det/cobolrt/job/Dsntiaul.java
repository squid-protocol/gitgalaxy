package __PACKAGE__.cobolrt.job;

import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.CharsetEncoder;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * IBM's DSNTIAUL unload step with PARMS('SQL') (#10497, part of #4890): the SELECT statements of SYSIN unloaded to
 * SYSREC00, SYSREC01, ... in order. The Java side of det/dsntiaul.py, which is the oracle's model of the step; the two
 * must write the same bytes and refuse the same inputs ({@link Refused}) with the same text. The caller has already
 * read SYSTSIN, so the program is DSNTIAUL and {@code parms} is its PARMS string.
 *
 * <p>Reference: IBM Db2 13 for z/OS Application Programming and SQL Guide, "DSNTIAUL sample program": complete
 * statements ending with a semicolon, columns 1-72, one SYSRECnn per SELECT, records of at most 32760 bytes. The record
 * bytes (fixed CHAR(n) NOT NULL columns in cp037, back to back) are ASSUMED: docs/language_status/register/F7.md.
 */
public final class Dsntiaul {
    private static final int MAX_LRECL = 32760;
    private static final int MAX_SELECTS = 100;
    private static final int COLUMNS = 72;
    private static final Pattern WORD = Pattern.compile("[A-Za-z]*");
    private static final Pattern SYSREC = Pattern.compile("SYSREC[0-9]{2}");
    private static final Charset EBCDIC = Charset.forName("IBM037");

    private Dsntiaul() {
    }

    /** An input the model does not cover. */
    public static final class Refused extends RuntimeException {
        private static final long serialVersionUID = 1L;

        public Refused(String message) {
            super(message);
        }
    }

    /** The records of one SYSRECnn data set. */
    public static final class Unload {
        public final int lrecl;
        public final List<byte[]> records;

        Unload(int lrecl, List<byte[]> records) {
            this.lrecl = lrecl;
            this.records = records;
        }
    }

    /** SYSIN's statements: columns 1-72 of each record, split on a {@code ;} outside quotes. */
    // [rule RT-DSNT-SYSIN]
    static List<String> statements(String sysin) {
        List<String> out = new ArrayList<>();
        StringBuilder cur = new StringBuilder();
        for (String raw : sysin.split("\r\n|\n|\r", -1)) {
            char[] line = Arrays.copyOf(raw.toCharArray(), COLUMNS);
            Arrays.fill(line, Math.min(raw.length(), COLUMNS), COLUMNS, ' ');
            char quote = 0;
            for (int i = 0; i < COLUMNS; i++) {
                char ch = line[i];
                char next = i + 1 < COLUMNS ? line[i + 1] : 0;
                if (quote != 0) {
                    quote = ch == quote ? 0 : quote;
                } else if (ch == '\'' || ch == '"') {
                    quote = ch;
                } else if (ch == '-' && next == '-' || ch == '/' && next == '*') {
                    throw new Refused("an SQL comment in SYSIN");
                } else if (ch == ';') {
                    out.add(trimBlanks(cur.toString()));
                    cur.setLength(0);
                    continue;
                }
                cur.append(ch);
            }
            if (quote != 0) {
                throw new Refused("a literal or delimited name that continues onto the next record");
            }
        }
        if (!trimBlanks(cur.toString()).isEmpty()) {
            throw new Refused("a statement without a closing semicolon");
        }
        for (String stmt : out) {
            Matcher word = WORD.matcher(stmt);
            if (!word.lookingAt() || !word.group().equalsIgnoreCase("SELECT")) {
                throw new Refused("a statement that is not a SELECT");
            }
        }
        if (out.isEmpty()) {
            throw new Refused("no SELECT statement in SYSIN");
        }
        return out;
    }

    private static String trimBlanks(String s) {
        int from = 0;
        int to = s.length();
        while (from < to && s.charAt(from) == ' ') {
            from++;
        }
        while (to > from && s.charAt(to - 1) == ' ') {
            to--;
        }
        return s.substring(from, to);
    }

    private static byte[] field(String value, int length) {
        if (value == null) {
            throw new Refused("a NULL value");
        }
        CharsetEncoder encoder = EBCDIC.newEncoder();
        ByteBuffer data;
        try {
            data = encoder.encode(java.nio.CharBuffer.wrap(value));
        } catch (CharacterCodingException e) {
            throw new Refused("a character cp037 cannot hold");
        }
        if (data.remaining() != length) {
            throw new Refused("a CHAR(" + length + ") value that is not " + length + " characters");
        }
        byte[] out = new byte[length];
        data.get(out);
        for (int i = 0; i < length; i++) { // JDKs differ on X'15' and X'25': CDRA's LF and NEL, as Python's cp037
            char c = value.charAt(i);
            if (c == '\n' || c == '\u0085') {
                out[i] = (byte) (c == '\n' ? 0x25 : 0x15);
            }
        }
        return out;
    }

    private static Unload unload(Connection db, String stmt) throws SQLException {
        try (Statement st = db.createStatement(); ResultSet rows = st.executeQuery(stmt)) {
            ResultSetMetaData meta = rows.getMetaData();
            int[] lengths = new int[meta.getColumnCount()];
            long lrecl = 0;
            for (int i = 0; i < lengths.length; i++) {
                if (!"CHAR".equals(meta.getColumnTypeName(i + 1))) {
                    throw new Refused("a " + meta.getColumnTypeName(i + 1) + " column");
                }
                if (meta.isNullable(i + 1) != ResultSetMetaData.columnNoNulls) {
                    throw new Refused("a nullable column (its null indicator is not modelled)");
                }
                lengths[i] = meta.getPrecision(i + 1);
                lrecl += lengths[i];
            }
            if (lrecl > MAX_LRECL) {
                throw new Refused("a record over 32760 bytes");
            }
            List<byte[]> records = new ArrayList<>();
            while (rows.next()) {
                byte[] record = new byte[(int) lrecl];
                int at = 0;
                for (int i = 0; i < lengths.length; i++) {
                    System.arraycopy(field(rows.getString(i + 1), lengths[i]), 0, record, at, lengths[i]);
                    at += lengths[i];
                }
                records.add(record);
            }
            return new Unload((int) lrecl, records);
        }
    }

    /**
     * Run the step. {@code dds} maps each DD name of the step to whether it is DUMMY; the result holds the data sets
     * written. A SELECT the database rejects is its SQLException.
     */
    // [rule RT-DSNT-RECORD]
    public static Map<String, Unload> run(String parms, String sysin, Connection db, Map<String, Boolean> dds)
            throws SQLException {
        if (!"SQL".equals(parms)) {
            throw new Refused("DSNTIAUL with any PARMS but 'SQL'");
        }
        List<String> selects = statements(sysin);
        if (selects.size() > MAX_SELECTS) {
            throw new Refused("more than 100 SELECT statements");
        }
        List<String> names = new ArrayList<>();
        for (int i = 0; i < selects.size(); i++) {
            names.add((i < 10 ? "SYSREC0" : "SYSREC") + i);
        }
        for (String name : names) {
            if (!dds.containsKey(name)) {
                throw new Refused("no " + name + " DD for its SELECT");
            }
        }
        for (String name : new TreeSet<>(dds.keySet())) {
            if (SYSREC.matcher(name).matches() && !names.contains(name)) {
                throw new Refused("a " + name + " DD with no SELECT");
            }
        }
        if (!Boolean.TRUE.equals(dds.get("SYSPUNCH"))) {
            throw new Refused("a SYSPUNCH DD that is not DUMMY");
        }
        Map<String, Unload> out = new LinkedHashMap<>();
        for (int i = 0; i < selects.size(); i++) {
            Unload written = unload(db, selects.get(i));
            if (!dds.get(names.get(i))) {
                out.put(names.get(i), written);
            }
        }
        return out;
    }
}
