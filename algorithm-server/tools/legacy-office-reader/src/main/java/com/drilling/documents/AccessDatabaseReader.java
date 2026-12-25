package com.drilling.documents;

import com.fasterxml.jackson.core.JsonFactory;
import com.healthmarketscience.jackcess.DatabaseBuilder;
import com.healthmarketscience.jackcess.DateTimeType;
import java.nio.file.Path;
import java.util.HexFormat;

/** Read user table values without Access automation or a database write lock. */
public final class AccessDatabaseReader {
    private AccessDatabaseReader() {}

    public static void main(String[] args) throws Exception {
        if (args.length != 1) throw new IllegalArgumentException("Expected one MDB file");
        int count = 0;
        try (var db = new DatabaseBuilder().setPath(Path.of(args[0])).setReadOnly(true).open();
             var json = new JsonFactory().createGenerator(System.out)) {
            db.setDateTimeType(DateTimeType.LOCAL_DATE_TIME);
            json.writeStartObject();
            for (String name : db.getTableNames()) {
                var table = db.getTable(name);
                json.writeObjectFieldStart(name);
                json.writeArrayFieldStart("columns");
                for (var col : table.getColumns()) json.writeString(col.getName());
                json.writeEndArray();
                json.writeArrayFieldStart("rows");
                for (var row : table) {
                    if (++count > 100_000) throw new IllegalArgumentException("MDB_ROW_LIMIT");
                    json.writeStartArray();
                    for (var col : table.getColumns()) {
                        Object value = row.get(col.getName());
                        if (value == null) json.writeNull();
                        else if (value instanceof byte[] bytes) json.writeString(HexFormat.of().formatHex(bytes));
                        else if (value instanceof CharSequence || value instanceof Number || value instanceof Boolean || value instanceof java.time.temporal.TemporalAccessor || value instanceof java.util.UUID) json.writeString(value.toString());
                        else throw new IllegalArgumentException("Unsupported Access field type: " + col.getType());
                    }
                    json.writeEndArray();
                }
                json.writeEndArray();
                json.writeEndObject();
            }
            json.writeEndObject();
        }
    }
}
