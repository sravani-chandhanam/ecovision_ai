"""One-time, idempotent migration script: SQLite -> MySQL (ecovision_ai).

Usage (PowerShell, from project root):
    .\\backend\\venv\\Scripts\\python.exe backend\\migrate_sqlite_to_mysql.py

Uses environment variables if set (MYSQL_HOST, MYSQL_PORT, MYSQL_USER,
MYSQL_PASSWORD, MYSQL_DATABASE), and securely prompts for the MySQL password
if MYSQL_PASSWORD is not provided.
"""

from __future__ import annotations

import getpass
import json
import os
from pathlib import Path
import sqlite3
import sys

import pymysql

BACKEND_DIR = Path(__file__).resolve().parent
ACCOUNTS_DB = BACKEND_DIR / "fruisense_accounts.db"
MAIN_DB = BACKEND_DIR / "ecovision.db"

JSON_DEFAULTS = {
    "quality_details_json": "{}",
    "risk_factors_json": "[]",
    "views_json": "[]",
    "detections_json": "[]",
}

# Strict parent-before-child table copy order
MIGRATION_PLAN: list[tuple[Path, str]] = [
    (ACCOUNTS_DB, "portal_users"),
    (ACCOUNTS_DB, "portal_login_attempts"),
    (ACCOUNTS_DB, "portal_activity"),
    (ACCOUNTS_DB, "portal_audit"),
    (MAIN_DB, "inventory"),
    (MAIN_DB, "inventory_batches"),
    (MAIN_DB, "batch_inspections"),
    (MAIN_DB, "predictions"),
    (MAIN_DB, "storage_readings"),
    (MAIN_DB, "actual_waste_events"),
]


def _normalize_json_cell(column: str, value):
    default = JSON_DEFAULTS.get(column)
    if default is None:
        return value
    if value is None or str(value).strip() == "":
        return default
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    try:
        json.loads(value)
        return value
    except (TypeError, ValueError):
        return default


def _get_mysql_columns(mysql_cur, table: str) -> set[str]:
    mysql_cur.execute(f"SHOW COLUMNS FROM `{table}`")
    return {row[0] for row in mysql_cur.fetchall()}


def migrate() -> int:
    host = os.environ.get("MYSQL_HOST", "127.0.0.1")
    port = int(os.environ.get("MYSQL_PORT", "3306"))
    user = os.environ.get("MYSQL_USER", "root")
    database = os.environ.get("MYSQL_DATABASE", "ecovision_ai")
    password = os.environ.get("MYSQL_PASSWORD")
    if password is None:
        password = getpass.getpass(f"MySQL password for {user}@{host}:{port}/{database}: ")

    print(f"Connecting to MySQL {user}@{host}:{port}/{database} ...")
    mysql_conn = pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=10,
    )

    try:
        with mysql_conn.cursor() as mcur:
            mcur.execute("SET FOREIGN_KEY_CHECKS = 0")
            try:
                for db_path, table in MIGRATION_PLAN:
                    if not db_path.exists():
                        print(f"[SKIP] {table}: {db_path.name} not found")
                        continue

                    sconn = sqlite3.connect(db_path)
                    sconn.row_factory = sqlite3.Row
                    try:
                        exists = sconn.execute(
                            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                            (table,),
                        ).fetchone()
                        if not exists:
                            print(f"[SKIP] {table}: not present in {db_path.name}")
                            continue

                        rows = sconn.execute(f'SELECT * FROM "{table}"').fetchall()
                        if not rows:
                            print(f"[OK]   {table}: 0 rows in SQLite")
                            continue

                        sqlite_cols = list(rows[0].keys())
                        mysql_cols = _get_mysql_columns(mcur, table)
                        common_cols = [col for col in sqlite_cols if col in mysql_cols]

                        col_sql = ", ".join(f"`{col}`" for col in common_cols)
                        placeholders = ", ".join("%s" for _ in common_cols)
                        insert_sql = f"INSERT IGNORE INTO `{table}` ({col_sql}) VALUES ({placeholders})"

                        batch_values = [
                            tuple(_normalize_json_cell(col, row[col]) for col in common_cols)
                            for row in rows
                        ]
                        mcur.executemany(insert_sql, batch_values)
                        mysql_conn.commit()

                        mcur.execute(f"SELECT COUNT(*) FROM `{table}`")
                        mysql_total = mcur.fetchone()[0]
                        print(
                            f"[OK]   {table}: SQLite={len(rows)} rows -> MySQL total={mysql_total} rows"
                        )
                    finally:
                        sconn.close()
            finally:
                mcur.execute("SET FOREIGN_KEY_CHECKS = 1")
                mysql_conn.commit()
    except Exception as exc:
        mysql_conn.rollback()
        print(f"Migration failed: {exc}", file=sys.stderr)
        return 1
    finally:
        mysql_conn.close()

    print("\nMigration completed successfully!")
    return 0


if __name__ == "__main__":
    raise SystemExit(migrate())
