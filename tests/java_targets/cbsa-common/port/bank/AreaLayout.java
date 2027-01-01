package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;
import com.gitgalaxy.modernized.cobolrt.cics.DetCics;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.function.Supplier;

import org.springframework.beans.BeanWrapper;
import org.springframework.beans.PropertyAccessorFactory;

/**
 * Where each property of an object sits in a fixed-width area. An entry is {@code property:kind width}, the kind being
 * nothing for text, {@code #} for digits, {@code s} for digits with a sign on the last one, {@code +} for a sign in
 * front of the digits, {@code p} for packed decimal and {@code @} for a pointer; {@code .2} means two decimals.
 */
public final class AreaLayout<D> {

    private record Item(String property, char kind, int at, int digits, int scale) {
        int width() {
            return switch (kind) {
                case '+' -> digits + 1;
                case 'p' -> digits / 2 + 1;
                default -> digits;
            };
        }

        Field field(Storage area) {
            return switch (kind) {
                case '#' -> Field.zoned(area, at, digits, scale, false, false, false);
                case 's' -> Field.zoned(area, at, digits, scale, true, false, false);
                case '+' -> Field.zoned(area, at, digits, scale, true, true, true);
                case 'p' -> Field.packed(area, at, digits, scale, true);
                default -> Field.alphanumeric(area, at, digits, false);
            };
        }

        /** The field's value; null for a number field that holds something else, such as spaces, or a field past the end. */
        Object value(Storage area) {
            if (at + width() > area.bytes.length) {
                return null;
            }
            return switch (kind) {
                case ' ' -> new String(area.bytes, at, digits, BankTask.CHARSET);
                case '@' -> DetCics.pointerOut(area, at, digits);
                default -> Cobol.isNumeric(field(area), BankTask.CHARSET)
                        ? Cobol.num(field(area), BankTask.CHARSET) : null;
            };
        }

        void put(Storage area, Object value) {
            switch (kind) {
                case ' ' -> Cobol.move(value == null ? "" : (String) value, field(area), BankTask.CHARSET);
                case '@' -> DetCics.pointerIn((String) value, area, at, digits);
                default -> Cobol.move(value == null ? BigDecimal.ZERO : new BigDecimal(value.toString()), field(area),
                        BankTask.CHARSET);
            }
        }
    }

    private final Class<D> type;
    private final Supplier<D> create;
    private final List<Item> items = new ArrayList<>();
    private final int width;

    private AreaLayout(Class<D> type, Supplier<D> create, String... entries) {
        this.type = type;
        this.create = create;
        int at = 0;
        for (String entry : entries) {
            Item item = item(entry, at);
            items.add(item);
            at += item.width();
        }
        this.width = at;
    }

    public static <D> AreaLayout<D> of(Class<D> type, Supplier<D> create, String... entries) {
        return new AreaLayout<>(type, create, entries);
    }

    private static Item item(String entry, int at) {
        String[] parts = entry.split(":");
        char first = parts[1].charAt(0);
        boolean text = Character.isDigit(first);
        String[] size = (text ? parts[1] : parts[1].substring(1)).split("\\.");
        return new Item(parts[0], text ? ' ' : first, at, Integer.parseInt(size[0]),
                size.length > 1 ? Integer.parseInt(size[1]) : 0);
    }

    public Class<D> type() {
        return type;
    }

    public int width() {
        return width;
    }

    /** The object an area holds. */
    public D read(Storage area) {
        D object = create.get();
        fill(object, area);
        return object;
    }

    void fill(D object, Storage area) {
        BeanWrapper bean = PropertyAccessorFactory.forBeanPropertyAccess(object);
        for (Item item : items) {
            bean.setPropertyValue(item.property(), item.value(area));
        }
    }

    /** Writes every property of {@code object}. */
    public void write(D object, Storage area) {
        BeanWrapper bean = PropertyAccessorFactory.forBeanPropertyAccess(object);
        for (Item item : items) {
            item.put(area, bean.getPropertyValue(item.property()));
        }
    }

    /** Writes the properties that differ from what the area holds; the bytes of the others stay as they came. */
    void update(D object, Storage area) {
        BeanWrapper now = PropertyAccessorFactory.forBeanPropertyAccess(object);
        BeanWrapper before = PropertyAccessorFactory.forBeanPropertyAccess(read(area));
        for (Item item : items) {
            Object value = now.getPropertyValue(item.property());
            if (!Objects.equals(value, before.getPropertyValue(item.property()))) {
                item.put(area, value);
            }
        }
    }

    public Storage bytes(D object) {
        Storage area = new Storage(width);
        write(object, area);
        return area;
    }

    /** The area as one line of text, as the programs log it. */
    public String text(D object) {
        return new String(bytes(object).bytes, BankTask.CHARSET);
    }
}
