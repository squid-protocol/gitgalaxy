package com.gitgalaxy.modernized.online;

import com.gitgalaxy.modernized.dto.contract.CarddemoCommarea;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Supplier;

import org.springframework.beans.BeanWrapper;
import org.springframework.beans.PropertyAccessorFactory;

/**
 * Turns the COMMAREA object of one program into fixed-width text and back. Each entry is {@code property:width};
 * {@code #} before the width marks a number, and an entry with no property is room the object has no item for.
 */
public final class SessionLayout<D> {

    private static final String[] SHARED = {"cdemoFromTranid:4", "cdemoFromProgram:8", "cdemoToTranid:4",
        "cdemoToProgram:8", "cdemoUserId:8", "cdemoUserType:1", "cdemoPgmContext:#1", "cdemoCustId:#9",
        "cdemoCustFname:25", "cdemoCustMname:25", "cdemoCustLname:25", "cdemoAcctId:#11", "cdemoAcctStatus:1",
        "cdemoCardNum:#16", "cdemoLastMap:7", "cdemoLastMapset:7"};

    /** The shared session and nothing else, as most programs hand it on. */
    public static final SessionLayout<CarddemoCommarea> PLAIN = of(CarddemoCommarea.class, CarddemoCommarea::new);

    private record Item(String property, int width, boolean number) {
        boolean isUnused() {
            return property.isEmpty();
        }
    }

    private final Class<D> type;
    private final Supplier<D> create;
    private final List<Item> items = new ArrayList<>();
    private final int width;

    private SessionLayout(Class<D> type, Supplier<D> create, String prefix, String... more) {
        this.type = type;
        this.create = create;
        for (String entry : SHARED) {
            items.add(item(prefix + entry));
        }
        for (String entry : more) {
            items.add(item(entry));
        }
        this.width = items.stream().mapToInt(Item::width).sum();
    }

    /** The shared session, then the program's own items. */
    public static <D> SessionLayout<D> of(Class<D> type, Supplier<D> create, String... more) {
        return new SessionLayout<>(type, create, "", more);
    }

    /** The same, for a COMMAREA object that holds the shared session in {@code property}. */
    public static <D> SessionLayout<D> nested(Class<D> type, Supplier<D> create, String property, String... more) {
        return new SessionLayout<>(type, create, property + ".", more);
    }

    private static Item item(String entry) {
        int colon = entry.indexOf(':');
        boolean number = entry.charAt(colon + 1) == '#';
        return new Item(entry.substring(0, colon), Integer.parseInt(entry.substring(colon + (number ? 2 : 1))), number);
    }

    public Class<D> type() {
        return type;
    }

    public int width() {
        return width;
    }

    String text(D dto) {
        BeanWrapper bean = bean(dto);
        StringBuilder text = new StringBuilder(width);
        for (Item item : items) {
            Object value = item.isUnused() ? null : bean.getPropertyValue(item.property());
            text.append(!item.number() ? Text.fit((String) value, item.width())
                    : Text.digits(value == null ? 0 : ((Number) value).longValue(), item.width()));
        }
        return text.toString();
    }

    void fill(D dto, String text) {
        BeanWrapper bean = bean(dto);
        int at = 0;
        for (Item item : items) {
            String value = text.substring(at, at + item.width());
            at += item.width();
            if (!item.isUnused()) {
                bean.setPropertyValue(item.property(), item.number() ? Text.number(value) : value);
            }
        }
    }

    D object(String text) {
        D dto = create.get();
        fill(dto, text);
        return dto;
    }

    private static BeanWrapper bean(Object dto) {
        BeanWrapper bean = PropertyAccessorFactory.forBeanPropertyAccess(dto);
        bean.setAutoGrowNestedPaths(true);
        return bean;
    }
}
