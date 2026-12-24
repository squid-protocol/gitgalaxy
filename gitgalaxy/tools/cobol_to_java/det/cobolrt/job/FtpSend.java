package __PACKAGE__.cobolrt.job;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The batch step {@code PGM=FTP} whose input only sends: the session of subcommands run against a real FTP server
 * (RFC 959), as the z/OS Communications Server FTP client runs it with its default settings.
 *
 * <p>IBM (z/OS 3.1 IP User's Guide and Commands, "FTP return codes"): by default the client ignores any error of the
 * session and ends with return code zero. So a refused logon or transfer is in the {@link Result#log}, marked, and is not
 * thrown. (IP Configuration Reference, TRAILINGBLANKS): the trailing blanks of a fixed format data set are not sent.
 *
 * <p>Different here, with the same file on the server: data connections are opened by this client (EPSV, then PASV), as
 * z/OS does with FWFRIENDLY TRUE, not by the server; and the host of a PASV reply is ignored for the control one's.
 */
public final class FtpSend {
    private static final Pattern PUT = Pattern.compile("PUT +'([A-Z0-9$@#.]{1,44})' +([^\\s';+]+)", Pattern.CASE_INSENSITIVE);
    private static final Pattern CD = Pattern.compile("CD +([^\\s';+]+)", Pattern.CASE_INSENSITIVE);
    private static final Pattern EPSV = Pattern.compile("\\(\\|\\|\\|(\\d{1,5})\\|\\)");
    private static final Pattern PASV = Pattern.compile("(?:\\d{1,3},){4}(\\d{1,3}),(\\d{1,3})");
    private static final int PORT = 21;

    private FtpSend() {
    }

    /** A subcommand or data this class does not cover. */
    public static final class Refused extends UnsupportedOperationException {
        private static final long serialVersionUID = 1L;

        public Refused(String message) {
            super(message);
        }
    }

    /** Where to log on. {@code host} may end in {@code :port}. */
    public record Logon(String host, String user, String password) {
        @Override
        public String toString() {
            return "Logon[" + host + "]"; // never the user or the password
        }
    }

    /** The records of the data set a PUT names. */
    public interface Source {
        List<byte[]> records(String dsn) throws IOException;
    }

    /** What the session did, one line per step, never the logon; {@code errors} are the failures z/OS ignores. */
    public record Result(List<String> log, List<String> errors) {
    }

    /** An error of the session: the client goes on to the next subcommand, or ends when the connection is gone. */
    private static final class Failed extends IOException {
        private static final long serialVersionUID = 1L;

        Failed(String message) {
            super(message);
        }
    }

    /** Run the subcommands, one per line, on the server. Every one is checked before anything is sent. */
    // [rule RT-FTP-SESSION]
    public static Result run(String subcommands, Logon logon, Source source, Charset data, int timeoutMillis) {
        List<String> commands = check(subcommands);
        List<String> log = new ArrayList<>();
        List<String> errors = new ArrayList<>();
        int colon = logon.host().lastIndexOf(':');
        String host = colon < 0 ? logon.host() : logon.host().substring(0, colon);
        int port = colon < 0 ? PORT : Integer.parseInt(logon.host().substring(colon + 1));
        for (String part : List.of(logon.user(), logon.password())) {
            if (part.isEmpty() || part.chars().anyMatch(Character::isISOControl)) {
                throw new Refused("an FTP user or password that is empty or holds a control character");
            }
        }
        try (Session session = new Session(host, port, timeoutMillis)) {
            session.expect(session.reply(), 2, "connect");
            String asked = session.send("USER " + logon.user());
            if (asked.startsWith("3")) {
                asked = session.send("PASS " + logon.password());
            }
            session.expect(asked.substring(0, 3), 2, "logon"); // the server's text could quote the user
            log.add("connected to " + host + " and logged on");
            for (String command : commands) {
                try {
                    log.add(command + ": " + session.one(command, source, data));
                } catch (Failed e) {
                    log.add(command + ": FAILED " + e.getMessage());
                    errors.add(command + ": " + e.getMessage());
                }
            }
        } catch (IOException e) {
            errors.add("the session ended: " + e.getMessage());
            log.add("the session ended: " + e.getMessage());
        }
        return new Result(log, errors);
    }

    private static List<String> check(String subcommands) {
        List<String> out = new ArrayList<>();
        for (String line : subcommands.split("\n")) {
            String command = line.strip();
            if (command.isEmpty()) {
                continue;
            }
            if (!command.toUpperCase(Locale.ROOT).matches("ASCII|PWD|DIR|QUIT") && !CD.matcher(command).matches()
                    && !PUT.matcher(command).matches()) {
                throw new Refused("the FTP subcommand " + command.split(" ")[0]);
            }
            out.add(command);
        }
        return out;
    }

    /** A fixed-length data set as ASCII-type lines: no trailing blanks, each record ended by CR LF. */
    // [rule RT-FTP-ASCII]
    public static byte[] ascii(List<byte[]> records, Charset data) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        for (int r = 0; r < records.size(); r++) {
            String text;
            try {
                text = data.newDecoder().decode(ByteBuffer.wrap(records.get(r))).toString();
            } catch (CharacterCodingException e) {
                throw new Refused("record " + (r + 1) + ": bytes that are not " + data.name());
            }
            int end = text.length();
            while (end > 0 && text.charAt(end - 1) == ' ') {
                end--;
            }
            for (int i = 0; i < end; i++) {
                char c = text.charAt(i);
                if (c < ' ' || c > '~') {
                    throw new Refused(String.format(Locale.ROOT, "record %d column %d: the character U+%04X, which is not "
                            + "printable ASCII (IBM's translation table for it is not modelled)", r + 1, i + 1, (int) c));
                }
                out.write(c);
            }
            out.write('\r');
            out.write('\n');
        }
        return out.toByteArray();
    }

    /** One control connection. */
    private static final class Session implements AutoCloseable {
        // The JCL asks for plain FTP, which has no encryption: register X89 states the risk.
        // nosemgrep: java.lang.security.audit.crypto.unencrypted-socket.unencrypted-socket
        private final Socket control = new Socket();
        private final BufferedReader in;
        private final String host;
        private final int timeout;
        private boolean typed;

        Session(String host, int port, int timeout) throws IOException {
            this.host = host;
            this.timeout = timeout;
            try {
                control.connect(new InetSocketAddress(host, port), timeout);
                control.setSoTimeout(timeout);
                in = new BufferedReader(new InputStreamReader(control.getInputStream(), StandardCharsets.ISO_8859_1));
            } catch (IOException e) {
                control.close();
                throw e;
            }
        }

        String one(String command, Source source, Charset data) throws IOException {
            String word = command.split(" ")[0].toUpperCase(Locale.ROOT);
            switch (word) {
                case "ASCII":
                    typed = true;
                    return expect(send("TYPE A"), 2, word);
                case "PWD":
                    return expect(send("PWD"), 2, word);
                case "CD":
                    Matcher cd = CD.matcher(command);
                    cd.matches();
                    return expect(send("CWD " + cd.group(1)), 2, word);
                case "DIR":
                    return transfer("LIST", null);
                case "QUIT":
                    return expect(send("QUIT"), 2, word);
                default:
                    Matcher put = PUT.matcher(command);
                    put.matches();
                    if (!typed) { // the server's default type is ASCII, but say so
                        expect(send("TYPE A"), 2, word);
                        typed = true;
                    }
                    List<byte[]> records;
                    try {
                        records = source.records(put.group(1));
                    } catch (IOException e) {
                        throw new Failed("the data set " + put.group(1) + " could not be read");
                    }
                    return records.size() + " records, " + transfer("STOR " + put.group(2), ascii(records, data));
            }
        }

        /** A data transfer: the file is whole on the server only when its reply after the data says so. */
        private String transfer(String command, byte[] sent) throws IOException {
            // plain FTP, as above
            // nosemgrep: java.lang.security.audit.crypto.unencrypted-socket.unencrypted-socket
            try (Socket data = new Socket()) {
                data.connect(new InetSocketAddress(control.getInetAddress(), dataPort()), timeout);
                data.setSoTimeout(timeout);
                expect(send(command), 1, command.split(" ")[0]);
                if (sent == null) {
                    data.getInputStream().readAllBytes(); // a listing: OUTPUT is not modelled
                } else {
                    OutputStream out = data.getOutputStream();
                    out.write(sent);
                    out.flush();
                }
            }
            return expect(reply(), 2, command.split(" ")[0]);
        }

        private int dataPort() throws IOException {
            Matcher m = EPSV.matcher(send("EPSV"));
            if (m.find()) {
                return Integer.parseInt(m.group(1));
            }
            String answer = send("PASV");
            m = PASV.matcher(answer);
            if (!answer.startsWith("2") || !m.find()) {
                throw new Failed("the server opened no data port: " + answer);
            }
            return Integer.parseInt(m.group(1)) * 256 + Integer.parseInt(m.group(2));
        }

        String send(String line) throws IOException {
            control.getOutputStream().write((line + "\r\n").getBytes(StandardCharsets.UTF_8));
            control.getOutputStream().flush();
            return reply();
        }

        /** One reply, its last line: a multi-line one runs from {@code nnn-} to {@code nnn } (RFC 959, 4.2). */
        String reply() throws IOException {
            String line = in.readLine();
            if (line == null || !line.matches("[1-5]\\d\\d.*")) {
                throw new IOException(line == null ? "the server closed the connection" : "a reply that is not FTP's");
            }
            if (line.length() > 3 && line.charAt(3) == '-') {
                String last = line.substring(0, 3) + " ";
                while (!line.startsWith(last)) {
                    line = in.readLine();
                    if (line == null) {
                        throw new IOException("the server closed the connection");
                    }
                }
            }
            return line;
        }

        String expect(String reply, int kind, String what) throws IOException {
            if (reply.charAt(0) != (char) ('0' + kind)) {
                if (what.equals("connect") || what.equals("logon")) {
                    throw new IOException(what + " refused by " + host + ": " + reply);
                }
                throw new Failed(reply);
            }
            return reply;
        }

        @Override
        public void close() throws IOException {
            control.close();
        }
    }
}
