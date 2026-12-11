"""Run an isolated SQL Server connector smoke test.

The script uses a randomly named regular table and drops it in ``finally``. The
connection string is read from the process environment and is never printed.
It is intentionally opt-in because this repository does not ship a SQL Server
instance or credentials.

Usage::

    DRILLING_SQLSERVER_TEST_CONNECTION='Driver=...;Server=...;...' \
      python tools/verification/verify_sql_server_connector.py
"""
from __future__ import annotations

import os
import re
import sys
import uuid
from pathlib import Path

ALGORITHM_ROOT = Path(__file__).resolve().parents[2]
if str(ALGORITHM_ROOT) not in sys.path:
    sys.path.insert(0, str(ALGORITHM_ROOT))

from app.adapters.connector_pull import read_connector
from app.adapters.connector_push import write_connector


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", value):
        raise ValueError("generated SQL identifier is invalid")
    return value


def main() -> int:
    connection_string = os.environ.get("DRILLING_SQLSERVER_TEST_CONNECTION", "").strip()
    if not connection_string:
        raise SystemExit(
            "Set DRILLING_SQLSERVER_TEST_CONNECTION to a complete ODBC connection string "
            "for an isolated validation run."
        )

    import pyodbc

    table = _identifier("drilling_connector_verify_" + uuid.uuid4().hex[:16])
    config = {
        "table": table,
        "createTable": True,
        "batchSize": 2,
        "lengthUnit": "m",
        "angleUnit": "deg",
    }
    payload = {
        "type": "SQL_SERVER",
        "credential": connection_string,
        "config": config,
    }
    rows = [
        {"md": 100.0, "inclination": 1.0, "azimuth": 10.0},
        {"md": 110.0, "inclination": 2.0, "azimuth": 12.0},
        {"md": 120.0, "inclination": 3.0, "azimuth": 15.0},
    ]
    try:
        first = write_connector({**payload, "stations": rows})
        if first.get("inserted") != len(rows) or first.get("delivery") != "COMMITTED":
            raise AssertionError(f"initial write was not committed: {first.get('delivery')}")

        duplicate = write_connector({**payload, "stations": rows})
        if duplicate.get("duplicates") != len(rows) or duplicate.get("inserted") != 0:
            raise AssertionError("replaying the same measurements was not idempotent")

        cursor = {}
        read_back = []
        while True:
            batch = read_connector({**payload, "cursor": cursor})
            read_back.extend(batch["records"])
            next_cursor = batch["cursor"]
            if not batch["records"]:
                break
            cursor = next_cursor
        if [row["md"] for row in read_back] != [row["md"] for row in rows]:
            raise AssertionError("incremental SQL Server read returned an unexpected order")

        try:
            write_connector(
                {
                    **payload,
                    "stations": [
                        {"md": 90.0, "inclination": 0.0, "azimuth": 0.0},
                        {"md": 100.0, "inclination": 8.0, "azimuth": 10.0},
                    ],
                }
            )
        except ValueError as error:
            if "回滚" not in str(error):
                raise
        else:
            raise AssertionError("a same-MD conflict did not roll back the batch")

        with pyodbc.connect(connection_string, autocommit=True, timeout=10) as db:
            count = db.execute(f"SELECT COUNT(*) FROM [{table}] WHERE [md]=90").fetchone()[0]
        if count != 0:
            raise AssertionError("the conflicting batch left an earlier row behind")
    finally:
        try:
            with pyodbc.connect(connection_string, autocommit=True, timeout=10) as db:
                db.execute(f"DROP TABLE IF EXISTS [{table}]")
        except Exception:
            # Do not print the exception: ODBC errors can echo the connection
            # string.  The caller can inspect the server-side audit record.
            raise RuntimeError("SQL Server acceptance table cleanup failed: " + table) from None
    print("SQL Server connector validation passed: inserted=3, replay_duplicates=3, replay_inserted=0, received_mds=[100,110,120], rollback_md90_count=0, cleanup=PASS")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        # ODBC exceptions can include credentials. Print only the safe cleanup
        # message or the error class, never the source connection string.
        message=str(error) if isinstance(error,RuntimeError) and str(error).startswith('SQL Server acceptance table cleanup failed: ') else type(error).__name__
        print('SQL Server connector validation FAILED: '+message,file=sys.stderr)
        raise SystemExit(1)
