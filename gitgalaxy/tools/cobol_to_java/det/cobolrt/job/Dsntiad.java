package __PACKAGE__.cobolrt.job;

import java.sql.Connection;
import java.sql.SQLException;
import java.sql.SQLWarning;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * IBM's DSNTIAD sample program as a batch step (#11322): the CREATE TABLE, CREATE INDEX, INSERT and table GRANT
 * statements of SYSIN run on the application's database. The Java side of {@code runnable} in det/dsntiad.py, which
 * decides whether a deck is run at all; the two must read a statement alike and refuse the same ones.
 *
 * <p>Left out, each named in the log (owner ruling 2026-12-23): the statements that make or grant Db2 for z/OS storage
 * (STOGROUP, DATABASE, TABLESPACE), and the clauses CCSID EBCDIC, IN database.tablespace and COPY YES / NO.
 *
 * <p>Reference: IBM Db2 13 for z/OS Application Programming and SQL Guide, "DSNTIAD sample program": columns 1-72, a
 * semicolon ends a statement, RC 0, 4 for a warning, 8 for an error. ASSUMED (docs/language_status/register/Q12.md):
 * each statement is committed by itself and a failed one does not stop the step.
 */
public final class Dsntiad {
    private static final int COLUMNS = 72;
    private static final String NAME = "[\\w$#@]+";
    private static final Pattern SQLID = Pattern.compile("SET\\s+CURRENT\\s+SQLID\\s*=\\s*'([^']{1,8})'",
            Pattern.CASE_INSENSITIVE);
    private static final Pattern STORAGE = Pattern.compile(
            "(CREATE\\s+(?:STOGROUP|DATABASE|TABLESPACE)|GRANT\\s+DBADM\\s+ON\\s+DATABASE"
            + "|GRANT\\s+USE\\s+OF\\s+TABLESPACE)\\s+(" + NAME + "(?:\\." + NAME + ")?)\\s.*",
            Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final Pattern RUN = Pattern.compile(
            "(CREATE\\s+(?:TABLE|INDEX|UNIQUE\\s+INDEX)|INSERT\\s+INTO|GRANT\\s+ALL\\s+PRIVILEGES\\s+ON\\s+TABLE)\\s+("
            + NAME + "(?:\\." + NAME + ")?)[\\s(].*", Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final Pattern TABLE_TAIL = Pattern.compile("\\s(?:CCSID\\s+EBCDIC|IN\\s+" + NAME + "\\." + NAME
            + ")$", Pattern.CASE_INSENSITIVE);
    private static final Pattern INDEX_TAIL = Pattern.compile("\\sCOPY\\s+(?:YES|NO)$", Pattern.CASE_INSENSITIVE);
    /** Db2: the index is not built, an index of the same columns is already there (the primary key's own). */
    private static final int SAME_INDEX = 605;

    private Dsntiad() {
    }

    /** A statement the model does not cover. */
    public static final class Refused extends RuntimeException {
        private static final long serialVersionUID = 1L;

        public Refused(String message) {
            super(message);
        }
    }

    /** The return code and the log lines of one run. */
    public static final class Result {
        public int rc;
        public final List<String> log = new ArrayList<>();
    }

    /** SYSIN's statements: columns 1-72 of each record, split on a {@code ;} outside quotes. */
    // [rule RT-DSNT-TIAD-SYSIN]
    static List<String> statements(String sysin) {
        List<String> out = new ArrayList<>();
        StringBuilder cur = new StringBuilder();
        for (String raw : sysin.split("\r\n|\n|\r", -1)) {
            String line = raw.substring(0, Math.min(raw.length(), COLUMNS));
            char quote = 0;
            for (char ch : line.toCharArray()) {
                if (quote == 0 && ch == ';') {
                    out.add(cur.toString().strip());
                    cur.setLength(0);
                    continue;
                }
                if (quote != 0) {
                    quote = ch == quote ? 0 : quote;
                } else if (ch == '\'' || ch == '"') {
                    quote = ch;
                }
                cur.append(ch);
            }
            if (quote != 0) {
                throw new Refused("a literal or delimited name that continues onto the next record");
            }
            cur.append(' ');
        }
        if (!cur.toString().isBlank()) {
            throw new Refused("a statement without a closing semicolon");
        }
        return out;
    }

    /** The statement without the z/OS-only clauses at its end; each clause left out is added to {@code left}. */
    private static String portable(String stmt, Pattern tail, List<String> left) {
        String sql = stmt;
        for (Matcher m = tail.matcher(sql); m.find(); m = tail.matcher(sql)) {
            left.add(words(m.group()));
            sql = sql.substring(0, m.start()).stripTrailing();
        }
        return sql;
    }

    private static String words(String text) {
        return String.join(" ", Arrays.asList(text.strip().split("\\s+")));
    }

    /** Run the step on {@code db}; its schema is put back. */
    // [rule RT-DSNT-TIAD-RUN]
    public static Result run(String sysin, Connection db) throws SQLException {
        Result res = new Result();
        String schema = db.getSchema();
        try {
            for (String stmt : statements(sysin)) {
                one(stmt, db, res);
            }
        } finally {
            if (schema != null) {
                db.setSchema(schema);
            }
        }
        return res;
    }

    private static void one(String stmt, Connection db, Result res) {
        Matcher storage = STORAGE.matcher(stmt);
        if (storage.matches()) {
            res.log.add("left out, z/OS storage only: " + words(storage.group(1)) + " " + storage.group(2));
            return;
        }
        Matcher id = SQLID.matcher(stmt);
        Matcher run = RUN.matcher(stmt);
        boolean set = id.matches();
        if (!set && !run.matches()) {
            throw new Refused("a statement that is not modelled");
        }
        String what = set ? "SET CURRENT SQLID" : words(run.group(1)) + " " + run.group(2);
        List<String> left = new ArrayList<>();
        String verb = what.toUpperCase(java.util.Locale.ROOT);
        String sql = verb.startsWith("CREATE TABLE") ? portable(stmt, TABLE_TAIL, left)
                : verb.startsWith("CREATE") ? portable(stmt, INDEX_TAIL, left) : stmt;
        try (Statement st = db.createStatement()) {
            if (set) {
                db.setSchema(id.group(1));
            } else {
                st.execute(sql);
            }
            String note = left.isEmpty() ? "" : ", left out: " + String.join(", ", left);
            for (SQLWarning w = st.getWarnings(); w != null; w = w.getNextWarning()) {
                if (w.getErrorCode() == SAME_INDEX) {
                    note += ", not built: the key's own index has the same columns";
                } else {
                    res.rc = Math.max(res.rc, 4);
                    note += ", warning: " + w.getMessage();
                }
            }
            res.log.add(what + " ran" + note);
        } catch (SQLException e) {
            res.rc = 8;
            res.log.add(what + " failed: " + e.getMessage());
        }
    }
}
