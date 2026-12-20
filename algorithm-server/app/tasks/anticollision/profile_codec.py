"""Lossless, versioned block encoding shared with the Java history reader."""
import base64
import struct
import zlib

import orjson


def _column_bytes(rows):
    count = len(rows)
    values = {}
    for i, row in enumerate(rows):
        for field, value in row.items():
            idx, column = values.setdefault(field, ([], []))
            idx.append(i)
            column.append(value)
    columns = {field: column if len(idx) == count else {'i': idx, 'v': column}
               for field, (idx, column) in values.items()}
    return orjson.dumps({'format': 'collision-columns-1', 'count': count, 'columns': columns})


def _mysql_compress(raw):
    compressed = struct.pack('<I', len(raw)) + zlib.compress(raw, 1)
    if compressed.endswith(b' '):
        compressed += b'.'  # MySQL COMPRESS sentinel.
    return compressed


def mysql_profile_block(rows):
    # Zlib already compresses repeated field names well. Use the smaller
    # representation per block and keep the same key for existing manifests.
    compressed = min((_mysql_compress(_column_bytes(rows)),
                      _mysql_compress(orjson.dumps(rows))), key=len)
    return base64.b64encode(compressed).decode('ascii')
