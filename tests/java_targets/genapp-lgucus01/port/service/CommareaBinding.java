package com.gitgalaxy.modernized.service;

import com.gitgalaxy.modernized.cics.CicsTask;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.function.BiConsumer;

/**
 * A program's COMMAREA for one task: the bytes it addresses, filled from what the task carries -- the caller's typed
 * DTO, raw bytes, or the area a LINK passed -- and handed back to the caller when the program returns (or abends,
 * when it was LINKed). An exact COMMAREA shorter than the layout is a shorter view; a use past it is not modelled.
 */
final class CommareaBinding {

    /** How a program's typed DTO maps onto its COMMAREA bytes. */
    record Dto<T>(Class<T> type, int length, BiConsumer<T, Storage> in, BiConsumer<T, Storage> out) {
    }

    final Storage s;
    private final int calen;
    private Runnable toCaller = () -> { };
    private byte[] whole;

    private CommareaBinding(Storage s, int calen) {
        this.s = s;
        this.calen = calen;
    }

    static <T> CommareaBinding bind(CicsTask task, byte[] image, Dto<T> dto, Charset cs) {
        Storage s = new Storage(image.length);
        System.arraycopy(image, 0, s.bytes, 0, image.length);
        Object passed = task.hasCommarea() ? task.commarea(Object.class) : null;
        int calen = 0;
        Runnable back = () -> { };
        if (dto.type().isInstance(passed)) {
            T d = dto.type().cast(passed);
            dto.in().accept(d, s);
            back = () -> dto.out().accept(d, s);
            calen = DetCics.eibCalen(task, dto.length());
        }
        s.beyond = null;
        if (passed instanceof byte[] raw0) {
            byte[] raw = DetCics.commareaIn(raw0, cs);
            DetCics.loadCommarea(s, raw);
            calen = DetCics.eibCalen(task, raw.length);
        }
        CommareaBinding ca = new CommareaBinding(s, calen);
        ca.toCaller = back;
        byte[] area = task.linkArea();
        if (area != null) {
            DetCics.loadCommarea(s, area);
            int keep = s.bytes.length;
            Runnable typed = ca.toCaller;
            ca.toCaller = () -> {
                System.arraycopy(s.bytes, 0, area, 0, Math.min(area.length, keep));
                if (s.beyond != null) {
                    System.arraycopy(s.beyond, 0, area, keep, area.length - keep);
                }
                typed.run();
            };
        }
        if (task.exactCommarea() && calen < s.bytes.length) {
            byte[] full = s.bytes;
            ca.whole = full;
            s.bytes = Arrays.copyOf(full, calen);
            Runnable typed = ca.toCaller;
            ca.toCaller = () -> {
                DetCics.restoreCommarea(s, full);
                typed.run();
            };
        }
        return ca;
    }

    /** EIBCALEN. */
    int calen() {
        return calen;
    }

    /** Runs the program over the COMMAREA: a use past an exact COMMAREA's length is not modelled. */
    void run(Runnable program) {
        try {
            program.run();
        } catch (IndexOutOfBoundsException e) {
            if (whole == null) {
                throw e;
            }
            throw new DetCics.PastFrom("COMMAREA past EIBCALEN (" + calen + " bytes): not modelled");
        } finally {
            if (whole != null) {
                DetCics.restoreCommarea(s, whole);
            }
        }
    }

    /** Hands the COMMAREA back to the caller. */
    void toCaller() {
        toCaller.run();
    }
}
