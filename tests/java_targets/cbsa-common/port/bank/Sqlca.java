package com.gitgalaxy.modernized.bank;

import com.gitgalaxy.modernized.cobolrt.Cobol;
import com.gitgalaxy.modernized.cobolrt.Field;
import com.gitgalaxy.modernized.cobolrt.Storage;

import java.util.Map;
import java.util.function.Function;

/** Where Db2 leaves the outcome of a program's last statement. */
public final class Sqlca {

    private static final int NULL_WITHOUT_INDICATOR = -305;

    public final Field area = Field.group(new Storage(136), 0, 136);

    public int code() {
        return Cobol.num(Field.binary(area.storage(), 12, 9, 0, true, true), BankTask.CHARSET).intValue();
    }

    /** The row a SELECT INTO read; a null column is an error, since the programs give no indicator variables. */
    public <R> SqlAnswer<R> answer(Map<String, Object> columns, Function<Map<String, Object>, R> row) {
        if (columns == null) {
            return new SqlAnswer<>(code(), null);
        }
        return columns.containsValue(null) ? new SqlAnswer<>(NULL_WITHOUT_INDICATOR, null)
                : new SqlAnswer<>(code(), row.apply(columns));
    }
}
