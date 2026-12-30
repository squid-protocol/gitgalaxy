package __PACKAGE__.cobolrt.job;

import java.io.IOException;
import java.nio.charset.Charset;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** #12139: the record handling of IEBPTPCH and IEBCOMPR, as the generated job runs them (ASSUMED, register X97). */
public final class IebUtil {

    private IebUtil() {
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
