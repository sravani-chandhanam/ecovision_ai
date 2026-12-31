"""Standalone role-based account portal for the FruiSense project demo."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import getpass
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import sys
from typing import Any, Iterator

from flask import Flask, current_app, jsonify, request, session
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash

from mysql_compat import DB_ERRORS, INTEGRITY_ERRORS, connect_mysql, is_mysql_enabled


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BACKEND_DIR / "fruisense_accounts.db"
ROLES = {"farmer", "retailer", "wholesaler"}
REGISTRATION_ROLES = {"farmer", "wholesaler"}
ADMIN_ROLE = "administrator"
VALID_STATUSES = {"pending", "active", "suspended"}
ACTIVITY_TYPES: dict[str, set[str]] = {
    "farmer": {"Harvest intake", "Field inspection", "Storage check", "Dispatch"},
    "retailer": {"Stock intake", "Shelf inspection", "Priority sale", "Donation", "Waste record"},
    "wholesaler": {"Consignment intake", "Grade check", "Storage check", "Shipment dispatch"},
}
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _connect(database_path: str | Path):
    if is_mysql_enabled():
        return connect_mysql()
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _database(database_path: str | Path) -> Iterator[sqlite3.Connection]:
    connection = _connect(database_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(database_path: str | Path) -> None:
    if is_mysql_enabled():
        # Verify MySQL connectivity; schema is created via MySQL Workbench / SQL script.
        connection = connect_mysql()
        connection.close()
        return
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _database(path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS portal_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('farmer', 'retailer', 'wholesaler', 'administrator')),
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending', 'active', 'suspended')),
                created_at TEXT NOT NULL,
                last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS portal_login_attempts (
                email TEXT PRIMARY KEY COLLATE NOCASE,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT
            );

            CREATE TABLE IF NOT EXISTS portal_activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES portal_users(id) ON DELETE CASCADE,
                activity_type TEXT NOT NULL,
                fruit_type TEXT NOT NULL DEFAULT '',
                quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS portal_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_user_id INTEGER REFERENCES portal_users(id) ON DELETE SET NULL,
                target_user_id INTEGER REFERENCES portal_users(id) ON DELETE SET NULL,
                event_type TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_portal_activity_user_date
                ON portal_activity(user_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_portal_audit_date
                ON portal_audit(created_at DESC);
            """
        )


def _audit(
    connection: sqlite3.Connection,
    event_type: str,
    actor_user_id: int | None = None,
    target_user_id: int | None = None,
    details: str = "",
) -> None:
    connection.execute(
        """
        INSERT INTO portal_audit (actor_user_id, target_user_id, event_type, details, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (actor_user_id, target_user_id, event_type, details[:500], _utc_now().isoformat()),
    )


def create_administrator(
    database_path: str | Path,
    email: str,
    display_name: str,
    password: str,
) -> int:
    normalized_email = email.strip().lower()
    if "@" not in normalized_email or len(normalized_email) > 254:
        raise ValueError("Provide a valid email address.")
    if not display_name.strip() or len(display_name.strip()) > 100:
        raise ValueError("Administrator name must be between 1 and 100 characters.")
    if len(password) < 12:
        raise ValueError("Administrator password must contain at least 12 characters.")

    initialize_database(database_path)
    with _database(database_path) as connection:
        existing = connection.execute(
            "SELECT id FROM portal_users WHERE email = ? COLLATE NOCASE",
            (normalized_email,),
        ).fetchone()
        if existing:
            raise ValueError("An account already uses this email; no account was changed.")
        cursor = connection.execute(
            """
            INSERT INTO portal_users
                (email, display_name, password_hash, role, status, created_at)
            VALUES (?, ?, ?, ?, 'active', ?)
            """,
            (
                normalized_email,
                display_name.strip(),
                generate_password_hash(password, method="scrypt"),
                ADMIN_ROLE,
                _utc_now().isoformat(),
            ),
        )
        administrator_id = int(cursor.lastrowid)
        _audit(
            connection,
            "administrator_created",
            actor_user_id=administrator_id,
            target_user_id=administrator_id,
        )
        return administrator_id


def create_app(
    database_path: str | Path | None = None,
    *,
    secret_key: str | None = None,
    frontend_origin: str | None = None,
    secure_cookie: bool | None = None,
    testing: bool = False,
    flask_app: Flask | None = None,
) -> Flask:
    app = flask_app or Flask(__name__)
    app.config["DATABASE_PATH"] = str(database_path or os.environ.get("FRUITSENSE_AUTH_DB", DEFAULT_DB_PATH))
    app.config["SECRET_KEY"] = secret_key or os.environ.get("FRUITSENSE_AUTH_SECRET")
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = secrets.token_urlsafe(48)
        app.logger.warning(
            "FRUITSENSE_AUTH_SECRET is unset. Login sessions will be invalidated when this process restarts."
        )
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = (
        secure_cookie
        if secure_cookie is not None
        else os.environ.get("FRUITSENSE_COOKIE_SECURE", "").lower() == "true"
    )
    app.config["SESSION_COOKIE_NAME"] = "fruisense_portal"
    app.config["TESTING"] = testing

    configured_origins = frontend_origin or os.environ.get(
        "FRUITSENSE_FRONTEND_ORIGIN",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    allowed_origins = [origin.strip() for origin in configured_origins.split(",") if origin.strip()]
    if flask_app is None:
        CORS(app, resources={r"/api/*": {"origins": allowed_origins}}, supports_credentials=True)
    initialize_database(app.config["DATABASE_PATH"])

    def json_body() -> dict[str, Any] | None:
        payload = request.get_json(silent=True)
        return payload if isinstance(payload, dict) else None

    def csrf_valid() -> bool:
        supplied = request.headers.get("X-CSRF-Token", "")
        expected = session.get("csrf_token", "")
        return bool(supplied and expected and hmac.compare_digest(supplied, expected))

    def current_user() -> dict[str, Any] | None:
        user_id = session.get("user_id")
        if not isinstance(user_id, int):
            return None
        with _database(app.config["DATABASE_PATH"]) as connection:
            row = connection.execute(
                """
                SELECT id, email, display_name, role, status, created_at, last_login_at
                FROM portal_users WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
        if row is None or row["status"] != "active":
            session.clear()
            return None
        return dict(row)

    def require_csrf():
        if not csrf_valid():
            return jsonify(error="Security token expired; refresh the page and retry."), 403
        return None

    def require_user():
        user = current_user()
        if user is None:
            return None, (jsonify(error="Sign in with an active account to continue."), 401)
        return user, None

    def require_admin():
        user, failure = require_user()
        if failure:
            return None, failure
        if user["role"] != ADMIN_ROLE:
            return None, (jsonify(error="Administrator access is required."), 403)
        return user, None

    @app.after_request
    def prevent_sensitive_caching(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
            response.headers["Vary"] = "Origin"
        return response

    @app.get("/api/csrf")
    def csrf_token():
        token = session.get("csrf_token")
        if not token:
            token = secrets.token_urlsafe(32)
            session["csrf_token"] = token
        return jsonify(csrf_token=token)

    @app.post("/api/register")
    def register():
        failure = require_csrf()
        if failure:
            return failure
        payload = json_body()
        if payload is None:
            return jsonify(error="Registration details must be sent as a JSON object."), 400
        email = payload.get("email")
        name = payload.get("display_name")
        password = payload.get("password")
        role = payload.get("role")
        if not isinstance(email, str) or not isinstance(name, str) or not isinstance(password, str):
            return jsonify(error="Name, email, password, and role are required."), 400
        normalized_email = email.strip().lower()
        display_name = name.strip()
        if "@" not in normalized_email or len(normalized_email) > 254:
            return jsonify(error="Enter a valid email address."), 400
        if not display_name or len(display_name) > 100:
            return jsonify(error="Name must be between 1 and 100 characters."), 400
        if not isinstance(role, str) or role not in REGISTRATION_ROLES:
            return jsonify(error="Select Farmer, Retailer, or Wholesaler."), 400
        if len(password) < 10 or len(password) > 256:
            return jsonify(error="Password must be between 10 and 256 characters."), 400

        try:
            with _database(app.config["DATABASE_PATH"]) as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO portal_users
                        (email, display_name, password_hash, role, status, created_at)
                    VALUES (?, ?, ?, ?, 'active', ?)
                    """,
                    (
                        normalized_email,
                        display_name,
                        generate_password_hash(password, method="scrypt"),
                        role,
                        _utc_now().isoformat(),
                    ),
                )
                user_id = int(cursor.lastrowid)
                _audit(connection, "registration_submitted", target_user_id=user_id, details=role)
        except (sqlite3.IntegrityError, *INTEGRITY_ERRORS):
            return jsonify(error="An account with this email already exists."), 409
        return jsonify(
            message="Your account is ready. Sign in to open your role-specific dashboard.",
            status="active",
        ), 201

    @app.post("/api/login")
    def login():
        failure = require_csrf()
        if failure:
            return failure
        payload = json_body()
        if payload is None:
            return jsonify(error="Sign-in details must be sent as a JSON object."), 400
        email = payload.get("email")
        password = payload.get("password")
        if not isinstance(email, str) or not isinstance(password, str):
            return jsonify(error="Enter your email and password."), 400
        normalized_email = email.strip().lower()
        now = _utc_now()

        with _database(app.config["DATABASE_PATH"]) as connection:
            attempt = connection.execute(
                "SELECT failed_attempts, locked_until FROM portal_login_attempts WHERE email = ?",
                (normalized_email,),
            ).fetchone()
            if attempt and attempt["locked_until"]:
                locked_until = datetime.fromisoformat(attempt["locked_until"])
                if locked_until > now:
                    return jsonify(error="Too many sign-in attempts. Try again in 15 minutes."), 429
            user = connection.execute(
                "SELECT * FROM portal_users WHERE email = ? COLLATE NOCASE",
                (normalized_email,),
            ).fetchone()
            password_ok = bool(user and check_password_hash(user["password_hash"], password))
            if not password_ok:
                failures = int(attempt["failed_attempts"]) + 1 if attempt else 1
                locked_until = (
                    (now + timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
                    if failures >= MAX_LOGIN_ATTEMPTS
                    else None
                )
                connection.execute(
                    """
                    INSERT INTO portal_login_attempts (email, failed_attempts, locked_until)
                    VALUES (?, ?, ?)
                    ON CONFLICT(email) DO UPDATE SET
                        failed_attempts = excluded.failed_attempts,
                        locked_until = excluded.locked_until
                    """,
                    (normalized_email, failures, locked_until),
                )
                _audit(connection, "login_failed", details=normalized_email[:254])
                return jsonify(error="Email or password is incorrect."), 401
            if user["status"] != "active":
                _audit(connection, "login_blocked_inactive", target_user_id=user["id"])
                return jsonify(error="This account is pending approval or has been suspended."), 403

            connection.execute("DELETE FROM portal_login_attempts WHERE email = ?", (normalized_email,))
            connection.execute(
                "UPDATE portal_users SET last_login_at = ? WHERE id = ?",
                (now.isoformat(), user["id"]),
            )
            _audit(connection, "login_success", actor_user_id=user["id"])
            user_payload = {
                "id": user["id"],
                "email": user["email"],
                "display_name": user["display_name"],
                "role": user["role"],
                "status": user["status"],
                "created_at": user["created_at"],
                "last_login_at": now.isoformat(),
            }

        session.clear()
        session["user_id"] = int(user_payload["id"])
        session["csrf_token"] = secrets.token_urlsafe(32)
        return jsonify(
            user=user_payload,
            dashboard=user_payload["role"],
            csrf_token=session["csrf_token"],
        )

    @app.post("/api/logout")
    def logout():
        failure = require_csrf()
        if failure:
            return failure
        user = current_user()
        if user:
            with _database(app.config["DATABASE_PATH"]) as connection:
                _audit(connection, "logout", actor_user_id=user["id"])
        session.clear()
        return jsonify(logged_out=True)

    @app.get("/api/me")
    def me():
        user = current_user()
        if user is None:
            return jsonify(user=None)
        return jsonify(user=user, dashboard=user["role"])

    @app.get("/api/dashboard")
    def dashboard():
        user, failure = require_user()
        if failure:
            return failure
        if user["role"] == ADMIN_ROLE:
            return jsonify(error="Administrators must use the administrator dashboard."), 403
        with _database(app.config["DATABASE_PATH"]) as connection:
            totals = connection.execute(
                """
                SELECT COUNT(*) AS activity_count, COALESCE(SUM(quantity), 0) AS units_recorded
                FROM portal_activity WHERE user_id = ?
                """,
                (user["id"],),
            ).fetchone()
            recent = connection.execute(
                """
                SELECT id, activity_type, fruit_type, quantity, notes, created_at
                FROM portal_activity WHERE user_id = ?
                ORDER BY created_at DESC, id DESC LIMIT 20
                """,
                (user["id"],),
            ).fetchall()
        return jsonify(user=user, totals=dict(totals), activities=[dict(row) for row in recent])

    @app.post("/api/activity")
    def create_activity():
        failure = require_csrf()
        if failure:
            return failure
        user, user_failure = require_user()
        if user_failure:
            return user_failure
        if user["role"] == ADMIN_ROLE:
            return jsonify(error="Administrator accounts do not create operational activity records."), 403
        payload = json_body()
        if payload is None:
            return jsonify(error="Activity details must be sent as a JSON object."), 400
        activity_type = payload.get("activity_type")
        fruit_type = payload.get("fruit_type", "")
        quantity_value = payload.get("quantity", 0)
        notes = payload.get("notes", "")
        if (
            not isinstance(activity_type, str)
            or activity_type not in ACTIVITY_TYPES[user["role"]]
        ):
            return jsonify(error="Select an activity appropriate for your account role."), 400
        if not isinstance(fruit_type, str) or len(fruit_type) > 40:
            return jsonify(error="Fruit type must be 40 characters or fewer."), 400
        if not isinstance(notes, str) or len(notes.strip()) > 500:
            return jsonify(error="Notes must be 500 characters or fewer."), 400
        if isinstance(quantity_value, bool):
            return jsonify(error="Quantity must be a whole number between 0 and 1,000,000."), 400
        try:
            quantity = int(quantity_value)
        except (TypeError, ValueError):
            return jsonify(error="Quantity must be a whole number between 0 and 1,000,000."), 400
        if str(quantity_value).strip() != str(quantity) or not 0 <= quantity <= 1_000_000:
            return jsonify(error="Quantity must be a whole number between 0 and 1,000,000."), 400
        now = _utc_now().isoformat()
        with _database(app.config["DATABASE_PATH"]) as connection:
            cursor = connection.execute(
                """
                INSERT INTO portal_activity
                    (user_id, activity_type, fruit_type, quantity, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user["id"], activity_type, fruit_type.strip(), quantity, notes.strip(), now),
            )
            activity_id = int(cursor.lastrowid)
            _audit(
                connection,
                "operational_activity_recorded",
                actor_user_id=user["id"],
                details=activity_type,
            )
        return jsonify(
            activity={
                "id": activity_id,
                "activity_type": activity_type,
                "fruit_type": fruit_type.strip(),
                "quantity": quantity,
                "notes": notes.strip(),
                "created_at": now,
            }
        ), 201

    @app.get("/api/admin/overview")
    def admin_overview():
        admin, failure = require_admin()
        if failure:
            return failure
        with _database(app.config["DATABASE_PATH"]) as connection:
            totals = connection.execute(
                """
                SELECT COUNT(*) AS total_users,
                    COALESCE(SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END), 0) AS active_users,
                    COALESCE(SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END), 0) AS pending_users,
                    COALESCE(SUM(CASE WHEN status = 'suspended' THEN 1 ELSE 0 END), 0) AS suspended_users
                FROM portal_users
                """
            ).fetchone()
            role_counts = connection.execute(
                "SELECT role, COUNT(*) AS count FROM portal_users GROUP BY role ORDER BY role"
            ).fetchall()
            recent_audit = connection.execute(
                """
                SELECT a.id, a.event_type, a.details, a.created_at,
                    actor.email AS actor_email, target.email AS target_email
                FROM portal_audit a
                LEFT JOIN portal_users actor ON actor.id = a.actor_user_id
                LEFT JOIN portal_users target ON target.id = a.target_user_id
                ORDER BY a.created_at DESC, a.id DESC LIMIT 30
                """
            ).fetchall()
        return jsonify(
            administrator=admin,
            totals=dict(totals),
            roles=[dict(row) for row in role_counts],
            audit=[dict(row) for row in recent_audit],
        )

    @app.get("/api/admin/users")
    def admin_users():
        _admin, failure = require_admin()
        if failure:
            return failure
        with _database(app.config["DATABASE_PATH"]) as connection:
            rows = connection.execute(
                """
                SELECT id, email, display_name, role, status, created_at, last_login_at
                FROM portal_users ORDER BY
                    CASE status WHEN 'pending' THEN 0 WHEN 'active' THEN 1 ELSE 2 END,
                    created_at DESC, id DESC
                """
            ).fetchall()
        return jsonify(users=[dict(row) for row in rows])

    @app.patch("/api/admin/users/<int:target_user_id>")
    def admin_update_user(target_user_id: int):
        failure = require_csrf()
        if failure:
            return failure
        admin, admin_failure = require_admin()
        if admin_failure:
            return admin_failure
        payload = json_body()
        if payload is None:
            return jsonify(error="Account changes must be sent as a JSON object."), 400
        status = payload.get("status")
        role = payload.get("role")
        if (
            not isinstance(status, str)
            or status not in VALID_STATUSES
            or not isinstance(role, str)
            or role not in ROLES
        ):
            return jsonify(error="Choose an allowed user role and account status."), 400
        if target_user_id == admin["id"] and (role != ADMIN_ROLE or status != "active"):
            return jsonify(error="You cannot change your own administrator account through this screen."), 400
        with _database(app.config["DATABASE_PATH"]) as connection:
            target = connection.execute(
                "SELECT id, role, status, email FROM portal_users WHERE id = ?",
                (target_user_id,),
            ).fetchone()
            if target is None:
                return jsonify(error="Account not found."), 404
            if target["role"] == ADMIN_ROLE:
                return jsonify(error="Administrator roles can only be provisioned from the server CLI."), 400
            connection.execute(
                "UPDATE portal_users SET role = ?, status = ? WHERE id = ?",
                (role, status, target_user_id),
            )
            _audit(
                connection,
                "account_updated",
                actor_user_id=admin["id"],
                target_user_id=target_user_id,
                details=f"role={role}; status={status}",
            )
        return jsonify(updated=True)

    @app.errorhandler(413)
    def request_too_large(_error):
        return jsonify(error="Request body is too large."), 413

    return app


def get_session_user() -> dict[str, Any] | None:
    user_id = session.get("user_id")
    if not isinstance(user_id, int):
        return None
    with _database(current_app.config["DATABASE_PATH"]) as connection:
        row = connection.execute(
            """
            SELECT id, email, display_name, role, status, created_at, last_login_at
            FROM portal_users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
    if row is None or row["status"] != "active":
        session.clear()
        return None
    return dict(row)


def _run_server() -> None:
    app = create_app()
    app.run(
        host=os.environ.get("FRUITSENSE_AUTH_HOST", "127.0.0.1"),
        port=int(os.environ.get("FRUITSENSE_AUTH_PORT", "5001")),
        debug=False,
    )


def _create_admin_command(email: str) -> None:
    name = input("Administrator display name: ").strip()
    password = getpass.getpass("New administrator password (12+ characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if not hmac.compare_digest(password, confirmation):
        raise ValueError("Passwords do not match.")
    database_path = Path(os.environ.get("FRUITSENSE_AUTH_DB", DEFAULT_DB_PATH))
    user_id = create_administrator(database_path, email, name, password)
    print(f"Administrator account created (user id {user_id}).")
    print("Set FRUITSENSE_AUTH_SECRET before starting the portal server.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the standalone FruiSense account portal.")
    subparsers = parser.add_subparsers(dest="command")
    create_admin_parser = subparsers.add_parser(
        "create-admin",
        help="Create an active administrator account using a hidden password prompt.",
    )
    create_admin_parser.add_argument("email")
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "create-admin":
            _create_admin_command(arguments.email)
        else:
            _run_server()
    except (ValueError, sqlite3.Error, *DB_ERRORS) as exc:
        print(f"Authentication portal error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
