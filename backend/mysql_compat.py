"""Lightweight PyMySQL compatibility layer for EcoVision AI.

When MYSQL_DATABASE is set in the environment, database.py and auth_portal.py
use MySQL instead of SQLite. When unset, existing SQLite databases are used
unchanged.
"""

from __future__ import annotations

from datetime import date, datetime
import os
import re
from typing import Any, Iterable

try:
    import pymysql
    from pymysql.cursors import DictCursor
    from pymysql.err import Error as MySQLError
    from pymysql.err import IntegrityError as MySQLIntegrityError
except ImportError:  # pragma: no cover - optional dependency
    pymysql = None
    DictCursor = None
    MySQLError = ()
    MySQLIntegrityError = ()


INTEGRITY_ERRORS: tuple[type[BaseException], ...] = (
    (MySQLIntegrityError,) if isinstance(MySQLIntegrityError, type) else ()
)
DB_ERRORS: tuple[type[BaseException], ...] = (
    (MySQLError,) if isinstance(MySQLError, type) else ()
)


def is_mysql_enabled() -> bool:
    return bool(os.environ.get("MYSQL_DATABASE", "").strip())


def _normalize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    return value


def _normalize_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: _normalize_value(val) for key, val in row.items()}


def translate_sqlite_to_mysql(sql: str) -> str:
    """Convert SQLite-specific syntax used in this project to MySQL syntax."""
    # Escape literal % signs (e.g. LIKE 'Rotten%') before turning ? into %s
    out_chars: list[str] = []
    in_single = False
    i = 0
    length = len(sql)
    while i < length:
        ch = sql[i]
        if ch == "'":
            out_chars.append(ch)
            if in_single and i + 1 < length and sql[i + 1] == "'":
                out_chars.append("'")
                i += 2
                continue
            in_single = not in_single
        elif not in_single and ch == "?":
            out_chars.append("%s")
        elif in_single and ch == "%":
            out_chars.append("%%")
        else:
            out_chars.append(ch)
        i += 1
    converted = "".join(out_chars)

    # SQLite-specific clauses -> MySQL equivalents
    converted = re.sub(r"\bBEGIN\s+IMMEDIATE\b", "START TRANSACTION", converted, flags=re.IGNORECASE)
    converted = re.sub(r"\bCOLLATE\s+NOCASE\b", "", converted, flags=re.IGNORECASE)
    converted = re.sub(r"\bIS\s+%s\b", "<=> %s", converted, flags=re.IGNORECASE)
    converted = re.sub(
        r"ON\s+CONFLICT\s*\(\s*email\s*\)\s+DO\s+UPDATE\s+SET\s+"
        r"failed_attempts\s*=\s*excluded\.failed_attempts\s*,\s*"
        r"locked_until\s*=\s*excluded\.locked_until",
        "ON DUPLICATE KEY UPDATE failed_attempts = VALUES(failed_attempts), "
        "locked_until = VALUES(locked_until)",
        converted,
        flags=re.IGNORECASE,
    )
    # Escape MySQL reserved keyword `condition` when used as an unquoted identifier
    converted = re.sub(r"(?<!`)\bcondition\b(?!`)", "`condition`", converted)
    return converted


class MySQLCursorWrapper:
    def __init__(self, cursor):
        self._cursor = cursor

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> "MySQLCursorWrapper":
        translated = translate_sqlite_to_mysql(sql)
        if params is None:
            self._cursor.execute(translated)
        else:
            self._cursor.execute(translated, tuple(params))
        return self

    @property
    def lastrowid(self) -> int:
        return int(self._cursor.lastrowid or 0)

    @property
    def rowcount(self) -> int:
        return int(self._cursor.rowcount or 0)

    def fetchone(self) -> dict[str, Any] | None:
        return _normalize_row(self._cursor.fetchone())

    def fetchall(self) -> list[dict[str, Any]]:
        return [_normalize_row(row) for row in self._cursor.fetchall() if row is not None]


class MySQLConnectionWrapper:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self) -> MySQLCursorWrapper:
        return MySQLCursorWrapper(self._conn.cursor())

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> MySQLCursorWrapper:
        return self.cursor().execute(sql, params)

    def executescript(self, script: str) -> None:
        for statement in script.split(";"):
            stmt = statement.strip()
            if stmt:
                self.execute(stmt)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def connect_mysql() -> MySQLConnectionWrapper:
    if pymysql is None:
        raise RuntimeError(
            "PyMySQL is not installed. Run: .\\backend\\venv\\Scripts\\python.exe -m pip install pymysql"
        )
    conn = pymysql.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ.get("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=os.environ["MYSQL_DATABASE"].strip(),
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
        connect_timeout=10,
    )
    return MySQLConnectionWrapper(conn)
