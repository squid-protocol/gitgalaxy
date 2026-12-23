package __PACKAGE__.cobolrt.job;

import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.CharsetEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * The batch step {@code %TXT2PDF BROWSE Y IN DD:name OUT 'data.set'}: the text records of IN written as a PDF. A
 * clean-room replacement for the TXT2PDF exec, written from its user manual and the PDF standard (ISO 32000-1) only;
 * the exec's source was not read. The PDF shows the same text but is not byte for byte what the exec writes.
 *
 * <p>From the manual (its defaults, since only IN, OUT and BROWSE are accepted here): Courier 9 point, 8 lines an inch,
 * 8.5 by 11 inch portrait paper, half-inch margins, black on white, no compression, no carriage control (column 1 is
 * text), no document information, and an empty input is an error. That makes {@value #LINES} lines a page.
 *
 * <p>Our choice, where the manual says nothing: a record with text past column {@value #COLUMNS}, the last that fits
 * between the margins, is refused; trailing blanks are not drawn; the first baseline is one line below the top
 * margin, so the last is on the bottom margin; the font encoding is WinAnsiEncoding, and any character outside it,
 * control characters and form feeds included, is refused; the file is PDF 1.4 and carries no date or ID, so the same
 * input gives the same bytes.
 */
public final class Txt2pdf {
    // The manual's defaults, in points (1/72 inch).
    private static final int PAGE_WIDTH = 612;
    private static final int PAGE_HEIGHT = 792;
    private static final int MARGIN = 36;
    private static final int FONT_SIZE = 9;
    private static final int LINE_STEP = 72 / 8;
    private static final int LINES = (PAGE_HEIGHT - 2 * MARGIN) / LINE_STEP;
    /** Every Courier character is 600/1000 of the font size wide. */
    private static final int COLUMNS = (PAGE_WIDTH - 2 * MARGIN) * 1000 / (FONT_SIZE * 600);

    /** WinAnsiEncoding is this code page for every character it defines. */
    private static final Charset WIN_ANSI = Charset.forName("windows-1252");
    /** Objects 1 to 3 are the catalog, the page tree and the font; each page then takes two, itself and its text. */
    private static final int FIRST_PAGE = 4;

    private Txt2pdf() {
    }

    /** A command or an input this class does not cover. */
    public static final class Refused extends UnsupportedOperationException {
        private static final long serialVersionUID = 1L;

        public Refused(String message) {
            super(message);
        }
    }

    /**
     * The operands of one command. {@code in} and {@code out} are file specifications as written: {@code DD:name}, or a
     * data set name, which TSO prefixes unless it is in single quotes. The caller resolves them.
     *
     * <p>{@code browse}: the manual says BROWSE shows the program's messages (not the PDF) in an ISPF Browse session,
     * and that outside ISPF they are just typed out. A batch job has no ISPF session, so it is checked and has no
     * effect.
     * This class writes no messages: the manual does not give their text.
     */
    public record Options(String in, String out, boolean browse) {
    }

    /**
     * Read the command, one line with any continuation already joined: keywords in any case, each followed by its
     * argument, which is in double quotes when it holds blanks. IN and OUT are required.
     */
    // [rule RT-PDF-COMMAND]
    public static Options parse(String command) {
        List<String> words = words(command);
        if (words.isEmpty() || !words.get(0).toUpperCase(Locale.ROOT).matches("%?TXT2PDF")) {
            throw new Refused("a command that is not TXT2PDF");
        }
        String in = null;
        String out = null;
        String browse = null;
        for (int i = 1; i < words.size(); i += 2) {
            String keyword = words.get(i).toUpperCase(Locale.ROOT);
            String seen = switch (keyword) {
                case "IN" -> in;
                case "OUT" -> out;
                case "BROWSE" -> browse;
                default -> throw new Refused("the TXT2PDF keyword " + keyword);
            };
            if (seen != null) {
                throw new Refused("TXT2PDF with " + keyword + " twice");
            }
            if (i + 1 == words.size() || words.get(i + 1).isEmpty()) {
                throw new Refused("TXT2PDF " + keyword + " without its argument");
            }
            String value = words.get(i + 1);
            switch (keyword) {
                case "IN" -> in = value;
                case "OUT" -> out = value;
                default -> browse = value.toUpperCase(Locale.ROOT);
            }
        }
        if (in == null || out == null) {
            throw new Refused("TXT2PDF without " + (in == null ? "IN" : "OUT"));
        }
        if (browse != null && !browse.matches("Y|YES|N|NO")) {
            throw new Refused("TXT2PDF BROWSE " + browse);
        }
        return new Options(in, out, browse != null && browse.startsWith("Y"));
    }

    /** The command's words, split at blanks; one that starts with a double quote runs to the next double quote. */
    private static List<String> words(String command) {
        List<String> out = new ArrayList<>();
        int at = 0;
        while (at < command.length()) {
            if (command.charAt(at) == ' ') {
                at++;
                continue;
            }
            boolean quoted = command.charAt(at) == '"';
            int from = quoted ? at + 1 : at;
            int to = command.indexOf(quoted ? '"' : ' ', from);
            if (quoted && (to < 0 || to + 1 < command.length() && command.charAt(to + 1) != ' ')) {
                throw new Refused("a TXT2PDF argument whose double quotes do not pair");
            }
            to = to < 0 ? command.length() : to;
            out.add(command.substring(from, to));
            at = to + 1;
        }
        return out;
    }

    /** The PDF of the records, one line each, {@code charset} being the code page they are in. */
    // [rule RT-PDF-WRITE]
    public static byte[] pdf(List<byte[]> records, Charset charset) {
        if (records.isEmpty()) {
            throw new Refused("an empty TXT2PDF input (IFEMPTY is ERROR by default)");
        }
        int pages = (records.size() + LINES - 1) / LINES;
        StringBuilder kids = new StringBuilder();
        for (int p = 0; p < pages; p++) {
            kids.append(FIRST_PAGE + 2 * p).append(" 0 R\n");
        }
        // Everything written is ASCII, so an offset in the text is an offset in the file.
        StringBuilder out = new StringBuilder("%PDF-1.4\n");
        List<Integer> offsets = new ArrayList<>();
        object(out, offsets, "<< /Type /Catalog /Pages 2 0 R >>");
        object(out, offsets, "<< /Type /Pages /Count " + pages + " /MediaBox [0 0 " + PAGE_WIDTH + " " + PAGE_HEIGHT
                + "]\n/Resources << /Font << /F1 3 0 R >> >>\n/Kids [\n" + kids + "] >>");
        object(out, offsets, "<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>");
        for (int p = 0; p < pages; p++) {
            String text = page(records, p * LINES, charset);
            object(out, offsets, "<< /Type /Page /Parent 2 0 R /Contents " + (FIRST_PAGE + 2 * p + 1) + " 0 R >>");
            object(out, offsets, "<< /Length " + text.length() + " >>\nstream\n" + text + "\nendstream");
        }
        int xref = out.length();
        int size = offsets.size() + 1;
        out.append("xref\n0 ").append(size).append("\n0000000000 65535 f \n");
        for (int offset : offsets) {
            out.append(String.format(Locale.ROOT, "%010d 00000 n \n", offset));
        }
        out.append("trailer\n<< /Size ").append(size).append(" /Root 1 0 R >>\nstartxref\n").append(xref)
                .append("\n%%EOF\n");
        return out.toString().getBytes(StandardCharsets.US_ASCII);
    }

    /** Write the next numbered object and note where it starts. */
    private static void object(StringBuilder out, List<Integer> offsets, String body) {
        offsets.add(out.length());
        out.append(offsets.size()).append(" 0 obj\n").append(body).append("\nendobj\n");
    }

    /** The drawing operators of the page whose first record is {@code first}: {@code '} goes down a line and shows. */
    private static String page(List<byte[]> records, int first, Charset charset) {
        StringBuilder out = new StringBuilder("BT\n/F1 " + FONT_SIZE + " Tf\n" + LINE_STEP + " TL\n" + MARGIN + " "
                + (PAGE_HEIGHT - MARGIN) + " Td\n");
        for (int r = first; r < Math.min(first + LINES, records.size()); r++) {
            String line = line(records.get(r), r + 1, charset);
            out.append(line.isEmpty() ? "T*\n" : "(" + line + ") '\n");
        }
        return out.append("ET").toString();
    }

    /** One record as the inside of a PDF string. */
    private static String line(byte[] record, int number, Charset charset) {
        String text;
        try {
            text = charset.newDecoder().decode(ByteBuffer.wrap(record)).toString();
        } catch (CharacterCodingException e) {
            throw new Refused("record " + number + ": bytes that are not " + charset.name());
        }
        int end = text.length();
        while (end > 0 && text.charAt(end - 1) == ' ') {
            end--;
        }
        CharsetEncoder encoder = WIN_ANSI.newEncoder();
        StringBuilder out = new StringBuilder();
        int column = 0;
        for (int i = 0; i < end; column++) {
            int c = text.codePointAt(i);
            String shown = Character.toString(c);
            i += shown.length();
            if (Character.isISOControl(c) || !encoder.canEncode(shown)) {
                throw new Refused(String.format(Locale.ROOT,
                        "record %d column %d: the character U+%04X, which the PDF font encoding does not have",
                        number, column + 1, c));
            }
            if (column == COLUMNS) {
                throw new Refused(
                        "record " + number + ": text past column " + COLUMNS + ", the last that fits the page");
            }
            int b = WIN_ANSI.encode(CharBuffer.wrap(shown)).get() & 0xFF;
            if (b > '~') {
                out.append('\\').append(Integer.toOctalString(b)); // 200 to 377, always three digits
            } else {
                out.append(b == '(' || b == ')' || b == '\\' ? "\\" : "").append((char) b);
            }
        }
        return out.toString();
    }
}
