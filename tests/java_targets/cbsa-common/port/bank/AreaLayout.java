package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.cobolrt.Storage;

import java.nio.charset.Charset;
import java.util.function.BiFunction;
import java.util.function.Supplier;

import org.springframework.beans.BeanUtils;

/** A COMMAREA class as the CICS commands need it: between an object and an area, by the class's own fromRecord and toRecord. */
public record AreaLayout<D>(Class<D> type, int width, BiFunction<byte[], Charset, D> from,
        BiFunction<D, Charset, byte[]> to) {

    /** How wide a pointer is in the programs' areas: they are compiled for 64 bits here, for 31 on z/OS (4 bytes). */
    static final int POINTER_BYTES = 8;

    public static <D> AreaLayout<D> of(Class<D> type, Supplier<D> create, BiFunction<byte[], Charset, D> from,
            BiFunction<D, Charset, byte[]> to) {
        return new AreaLayout<>(type, to.apply(create.get(), BankTask.CHARSET).length, from, to);
    }

    public D read(Storage area) {
        return from.apply(area.bytes, BankTask.CHARSET);
    }

    void fill(D object, Storage area) {
        BeanUtils.copyProperties(read(area), object);
    }

    /** Writes the object; the area may be shorter as long as only spaces are left over. */
    void write(D object, Storage area) {
        byte[] bytes = to.apply(object, BankTask.CHARSET);
        byte space = " ".getBytes(BankTask.CHARSET)[0];
        for (int i = area.bytes.length; i < bytes.length; i++) {
            if (bytes[i] != space) {
                throw new IndexOutOfBoundsException("byte " + i + " is past the area's " + area.bytes.length);
            }
        }
        System.arraycopy(bytes, 0, area.bytes, 0, Math.min(bytes.length, area.bytes.length));
    }

    Storage bytes(D object) {
        return Storage.of(to.apply(object, BankTask.CHARSET));
    }
}
