package __PACKAGE__.cobolrt.job;

import java.io.IOException;
import java.nio.charset.Charset;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** #12139: IEBPTPCH, IEBCOMPR and IEBCOPY as the generated job runs them (ASSUMED, registers X97 and X93). */
public final class IebUtil {

    private IebUtil() {
    }

    /** One IEBCOPY `COPY` statement: the DD names and its `SELECT` or `EXCLUDE` members (both empty: every member). */
    public record Copy(String outdd, String indd, List<String> select, List<String> exclude) {
    }

    /** IEBCOPY `COPY` of one library to another, each member a file `LIBRARY(MEMBER)` beside the library's own file.
     *  False when the input library is not there at all: nothing is written. A selected member the library lacks, an
     *  empty library, and a member the output library already holds (z/OS does not replace it; its return code is not
     *  modelled) are refused before anything is written. */
    // [rule RT-IEB-COPY]
    public static boolean copy(Path from, Path to, List<String> select, List<String> exclude) throws IOException {
        List<String> held = members(from);
        if (held.isEmpty() && !Files.exists(from)) {
            return false;
        }
        List<String> chosen = new ArrayList<>(select.isEmpty() ? held : select);
        chosen.removeAll(exclude);
        if (held.isEmpty() || !held.containsAll(chosen)) {
            throw new UnsupportedOperationException(from.getFileName() + " lacks a member to copy (" + chosen
                    + "): IEBCOPY's return code for that is not modelled");
        }
        for (String name : chosen) {
            if (Files.exists(member(to, name))) {
                throw new UnsupportedOperationException(to.getFileName() + " already holds member " + name
                        + ", which is not replaced: IEBCOPY's return code for that is not modelled");
            }
        }
        Files.createDirectories(to.toAbsolutePath().getParent());
        if (!Files.exists(to)) {
            Files.createFile(to);
        }
        for (String name : chosen) {
            Files.copy(member(from, name), member(to, name));
        }
        return true;
    }

    private static Path member(Path library, String name) {
        return library.resolveSibling(library.getFileName() + "(" + name + ")");
    }

    private static List<String> members(Path library) throws IOException {
        Path folder = library.toAbsolutePath().getParent();
        if (!Files.isDirectory(folder)) {
            return List.of();
        }
        String stem = library.getFileName() + "(";
        try (var files = Files.list(folder)) {
            return files.map(f -> f.getFileName().toString()).filter(f -> f.startsWith(stem) && f.endsWith(")"))
                    .map(f -> f.substring(stem.length(), f.length() - 1)).sorted().toList();
        }
    }

    /** A data set's records, each `lrecl` bytes: its lines padded with blanks, or, with no line ending in it, fixed
     *  records. A longer line, or bytes that are not whole records, is refused. */
    public static List<byte[]> records(Path file, int lrecl, Charset charset) throws IOException {
        byte[] held = Files.readAllBytes(file);
        byte newline = "\n".getBytes(charset)[0];
        boolean lines = false;
        for (byte b : held) {
            lines |= b == newline;
        }
        if (!lines && held.length % lrecl != 0) {
            throw new UnsupportedOperationException(file.getFileName() + " is not whole records of " + lrecl + " bytes");
        }
        List<byte[]> out = new ArrayList<>();
        int at = 0;
        while (at < held.length) {
            int end = lines ? at : at + lrecl;
            while (lines && end < held.length && held[end] != newline) {
                end++;
            }
            if (end - at > lrecl) {
                throw new UnsupportedOperationException(file.getFileName() + " has a record longer than " + lrecl);
            }
            byte[] record = new byte[lrecl];
            Arrays.fill(record, " ".getBytes(charset)[0]);
            System.arraycopy(held, at, record, 0, end - at);
            out.add(record);
            at = lines ? end + 1 : end;
        }
        return out;
    }

    /** IEBCOMPR of two sequential data sets: the first record (from 1) that differs, or 0 when they are equal. A record
     *  one data set has and the other does not is a difference. */
    // [rule RT-IEB-COMPARE]
    public static int firstDifference(Path one, Path two, int lrecl, Charset charset) throws IOException {
        List<byte[]> a = records(one, lrecl, charset);
        List<byte[]> b = records(two, lrecl, charset);
        for (int i = 0; i < Math.max(a.size(), b.size()); i++) {
            if (i >= a.size() || i >= b.size() || !Arrays.equals(a.get(i), b.get(i))) {
                return i + 1;
            }
        }
        return 0;
    }

    /** IEBPTPCH `RECORD FIELD=(length)`: the first `length` bytes of each 80-byte record of each member, one line
     *  each. IBM's page headings, member titles and carriage control are not written. */
    // [rule RT-IEB-PRINT]
    public static byte[] print(List<Path> members, int length, Charset charset) throws IOException {
        var out = new java.io.ByteArrayOutputStream();
        for (Path member : members) {
            if (!Files.exists(member)) {
                throw new UnsupportedOperationException(member.getFileName() + " is not a member of the data set");
            }
            for (byte[] record : records(member, 80, charset)) {
                out.write(Arrays.copyOf(record, Math.min(length, 80)));
                out.write("\n".getBytes(charset));
            }
        }
        return out.toByteArray();
    }
}
