package __PACKAGE__.cobolrt.job;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * IBM's DSNTEP2 sample program as a stubbed batch step (#11321, part of #4890): the SELECT and SET CURRENT SQLID
 * statements of SYSIN run on the application's database. The Java side of det/dsntep2.py, which is the oracle's model
 * of the step; the two must run the same statements and refuse the same inputs ({@link Refused}) with the same text.
 * The caller has already read SYSTSIN, so the program is DSNTEP2 and {@code parms} is its PARMS string.
 *
 * <p>Reference: IBM Db2 13 for z/OS Application Programming and SQL Guide, "DSNTEP2 and DSNTEP4 sample programs":
 * statements ending with a semicolon, columns 1-72, return codes 0, 4, 8 and 12, MAXERRORS 10. The SYSPRINT report
 * layout, the RC of a run that goes on after a failed statement (8) and the effect of SET CURRENT SQLID (none) are
 * ASSUMED: docs/language_status/register/Q11.md.
 */
public final class Dsntep2 {
    private static final int MAXERRORS = 10;
    private static final int COLUMNS = 72;
    private static final Pattern PARMS = Pattern.compile("/?ALIGN\\((MID|LHS)\\)", Pattern.CASE_INSENSITIVE);
    private static final Pattern SQLID = Pattern.compile("SET\\s+CURRENT\\s+SQLID\\s*=\\s*'[^']{1,8}'",
            Pattern.CASE_INSENSITIVE);
    private static final Pattern SELECT = Pattern.compile("SELECT\\b.*", Pattern.CASE_INSENSITIVE | Pattern.DOTALL);

    private Dsntep2() {
    }

    /** An input the model does not cover. */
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
    // [rule RT-DSNT-TEP2-SYSIN]
    static List<String> statements(String sysin) {
        List<String> out = new ArrayList<>();
        StringBuilder cur = new StringBuilder();
        for (String raw : sysin.split("\r\n|\n|\r", -1)) {
            if (raw.startsWith("*")) {
                throw new Refused("a * comment record in SYSIN");
            }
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
                    throw new Refused("an SQL comment or --#SET control statement in SYSIN");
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
            if (!SELECT.matcher(stmt).matches() && !SQLID.matcher(stmt).matches()) {
                throw new Refused("a statement that is not a SELECT or SET CURRENT SQLID");
            }
        }
        if (out.isEmpty()) {
            throw new Refused("no statement in SYSIN");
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

    /** Run the step; {@code dds} maps each DD name of the step to its kind (SYSOUT, DUMMY or a data set's). */
    // [rule RT-DSNT-TEP2-RUN]
    public static Result run(String parms, String sysin, Connection db, Map<String, String> dds) throws SQLException {
        String squeezed = parms == null ? "" : parms.replaceAll("\\s+", "");
        if (!squeezed.isEmpty() && !PARMS.matcher(squeezed).matches()) {
            throw new Refused("DSNTEP2 with a parameter but ALIGN(MID) / ALIGN(LHS)");
        }
        String print = dds.get("SYSPRINT");
        if (!"SYSOUT".equals(print) && !"DUMMY".equals(print)) {
            throw new Refused("a SYSPRINT that is not SYSOUT or DUMMY");
        }
        Result res = new Result();
        int errors = 0;
        for (String stmt : statements(sysin)) {
            Matcher id = SQLID.matcher(stmt);
            if (id.matches()) {
                res.log.add("SET CURRENT SQLID");
                continue;
            }
            try (Statement st = db.createStatement(); ResultSet rs = st.executeQuery(stmt)) {
                int rows = 0;
                while (rs.next()) {
                    rows++;
                }
                res.log.add("SELECT returned " + rows + " row(s)");
            } catch (SQLException e) {
                errors++;
                res.rc = 8;
                res.log.add("SELECT failed: " + e.getMessage());
                if (errors >= MAXERRORS) {
                    break;
                }
            }
        }
        return res;
    }
}
