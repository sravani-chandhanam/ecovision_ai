import sqlite3
import json
from pathlib import Path
from typing import Any

from mysql_compat import connect_mysql, is_mysql_enabled

DB_PATH = Path(__file__).resolve().parent / "ecovision.db"


def get_connection():
    if is_mysql_enabled():
        return connect_mysql()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    if is_mysql_enabled():
        # Verify MySQL connectivity; schema is created via MySQL Workbench / SQL script.
        conn = get_connection()
        conn.close()
        return
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        user_id INTEGER,
        filename TEXT,
        label TEXT,
        condition TEXT,
        confidence REAL,
        quality_score REAL,
        quality_level TEXT,
        shelf_life_min INTEGER,
        shelf_life_max INTEGER,
        waste_risk TEXT,
        waste_risk_score REAL,
        recommendation TEXT,
        image_path TEXT
    );
    """
    )
    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_name TEXT,
        quantity INTEGER DEFAULT 0,
        last_seen DATETIME
    );
    """
    )
    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS inventory_batches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_user_id INTEGER,
        batch_code TEXT NOT NULL UNIQUE,
        fruit_type TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK(quantity >= 0),
        date_received TEXT NOT NULL,
        quality_grade TEXT,
        quality_notes TEXT NOT NULL DEFAULT '',
        quality_details_json TEXT NOT NULL DEFAULT '{}',
        fresh_count INTEGER NOT NULL DEFAULT 0,
        rotten_count INTEGER NOT NULL DEFAULT 0,
        image_count INTEGER NOT NULL DEFAULT 0,
        last_condition TEXT NOT NULL DEFAULT 'Not inspected',
        storage_temperature REAL,
        humidity REAL,
        estimated_shelf_min INTEGER,
        estimated_shelf_max INTEGER,
        risk_score REAL,
        risk_level TEXT NOT NULL DEFAULT 'Unassessed',
        priority_score REAL,
        risk_factors_json TEXT NOT NULL DEFAULT '[]',
        recommended_action TEXT NOT NULL DEFAULT 'Capture and review batch inspection images.',
        estimate_basis TEXT NOT NULL DEFAULT 'No model inspection has been recorded.',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """
    )
    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS batch_inspections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_id INTEGER NOT NULL REFERENCES inventory_batches(id) ON DELETE CASCADE,
        views_json TEXT NOT NULL,
        detections_json TEXT NOT NULL,
        quality_grade TEXT,
        quality_notes TEXT NOT NULL DEFAULT '',
        quality_details_json TEXT NOT NULL DEFAULT '{}',
        fresh_count INTEGER NOT NULL DEFAULT 0,
        rotten_count INTEGER NOT NULL DEFAULT 0,
        image_count INTEGER NOT NULL DEFAULT 0,
        inference_ms REAL NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """
    )
    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS storage_readings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_id INTEGER NOT NULL REFERENCES inventory_batches(id) ON DELETE CASCADE,
        temperature REAL NOT NULL,
        humidity REAL NOT NULL,
        source TEXT NOT NULL DEFAULT 'manual' CHECK(source IN ('manual', 'sensor')),
        observed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """
    )
    cur.execute(
        """
    CREATE TABLE IF NOT EXISTS actual_waste_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_id INTEGER NOT NULL REFERENCES inventory_batches(id) ON DELETE CASCADE,
        quantity INTEGER NOT NULL CHECK(quantity > 0),
        reason TEXT NOT NULL,
        recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """
    )

    prediction_columns = {
        row["name"] for row in cur.execute("PRAGMA table_info(predictions)").fetchall()
    }
    if "guest_id" not in prediction_columns:
        cur.execute("ALTER TABLE predictions ADD COLUMN guest_id TEXT")
    if "batch_id" not in prediction_columns:
        cur.execute(
            "ALTER TABLE predictions ADD COLUMN batch_id INTEGER REFERENCES inventory_batches(id)"
        )
    if "view_label" not in prediction_columns:
        cur.execute("ALTER TABLE predictions ADD COLUMN view_label TEXT")

    batch_columns = {
        row["name"] for row in cur.execute("PRAGMA table_info(inventory_batches)").fetchall()
    }
    if "owner_user_id" not in batch_columns:
        cur.execute("ALTER TABLE inventory_batches ADD COLUMN owner_user_id INTEGER")
    if "quality_details_json" not in batch_columns:
        cur.execute(
            "ALTER TABLE inventory_batches ADD COLUMN quality_details_json TEXT NOT NULL DEFAULT '{}'"
        )
    inspection_columns = {
        row["name"] for row in cur.execute("PRAGMA table_info(batch_inspections)").fetchall()
    }
    if "quality_details_json" not in inspection_columns:
        cur.execute(
            "ALTER TABLE batch_inspections ADD COLUMN quality_details_json TEXT NOT NULL DEFAULT '{}'"
        )

    conn.commit()
    conn.close()


def insert_prediction(
    filename: str,
    label: str,
    condition: str,
    confidence: float,
    quality_score: float,
    quality_level: str,
    shelf_min: int,
    shelf_max: int,
    waste_risk: str,
    waste_risk_score: float,
    recommendation: str,
    image_path: str,
    user_id: int | None = None,
    batch_id: int | None = None,
    view_label: str | None = None,
    guest_id: str | None = None,
):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
    INSERT INTO predictions (
        user_id, filename, label, condition, confidence, quality_score,
        quality_level, shelf_life_min, shelf_life_max, waste_risk, waste_risk_score,
        recommendation, image_path, batch_id, view_label, guest_id
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            user_id,
            filename,
            label,
            condition,
            confidence,
            quality_score,
            quality_level,
            shelf_min,
            shelf_max,
            waste_risk,
            waste_risk_score,
            recommendation,
            image_path,
            batch_id,
            view_label,
            guest_id,
        ),
    )
    conn.commit()
    last_id = cur.lastrowid
    conn.close()
    return last_id


def create_batch(
    batch_code: str,
    fruit_type: str,
    quantity: int,
    date_received: str,
    temperature: float | None = None,
    humidity: float | None = None,
    owner_user_id: int | None = None,
) -> int:
    conn = get_connection()
    cursor = conn.execute(
        """
        INSERT INTO inventory_batches (
            batch_code, fruit_type, quantity, date_received, owner_user_id,
            storage_temperature, humidity
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (batch_code, fruit_type, quantity, date_received, owner_user_id, temperature, humidity),
    )
    batch_id = cursor.lastrowid
    if temperature is not None and humidity is not None:
        conn.execute(
            """
            INSERT INTO storage_readings (batch_id, temperature, humidity, source)
            VALUES (?, ?, ?, 'manual')
            """,
            (batch_id, temperature, humidity),
        )
    conn.commit()
    conn.close()
    return batch_id


def get_batch(
    batch_id: int, owner_user_id: int | None = None, all_users: bool = True
) -> dict[str, Any] | None:
    conn = get_connection()
    owner_filter = "" if all_users else " AND b.owner_user_id IS NULL" if owner_user_id is None else " AND b.owner_user_id = ?"
    parameters: tuple[Any, ...] = (batch_id,) if all_users or owner_user_id is None else (batch_id, owner_user_id)
    row = conn.execute(
        f"""
        SELECT b.*,
            (SELECT observed_at FROM storage_readings
             WHERE batch_id = b.id ORDER BY id DESC LIMIT 1) AS reading_at,
            (SELECT id FROM batch_inspections
             WHERE batch_id = b.id ORDER BY id DESC LIMIT 1) AS last_inspection_id,
            (SELECT views_json FROM batch_inspections
             WHERE batch_id = b.id ORDER BY id DESC LIMIT 1) AS last_views_json
        FROM inventory_batches b WHERE b.id = ?{owner_filter}
        """,
        parameters,
    ).fetchone()
    conn.close()
    return _serialize_batch(row) if row else None


def list_batches(owner_user_id: int | None = None, all_users: bool = True) -> list[dict[str, Any]]:
    conn = get_connection()
    owner_filter = "" if all_users else " WHERE b.owner_user_id IS NULL" if owner_user_id is None else " WHERE b.owner_user_id = ?"
    parameters = () if all_users or owner_user_id is None else (owner_user_id,)
    rows = conn.execute(
        f"""
        SELECT b.*,
            (SELECT observed_at FROM storage_readings
             WHERE batch_id = b.id ORDER BY id DESC LIMIT 1) AS reading_at,
            (SELECT id FROM batch_inspections
             WHERE batch_id = b.id ORDER BY id DESC LIMIT 1) AS last_inspection_id,
            (SELECT views_json FROM batch_inspections
             WHERE batch_id = b.id ORDER BY id DESC LIMIT 1) AS last_views_json
        FROM inventory_batches b{owner_filter} ORDER BY
            CASE WHEN b.priority_score IS NULL THEN 1 ELSE 0 END,
            b.priority_score DESC, b.updated_at DESC
        """,
        parameters,
    ).fetchall()
    conn.close()
    return [_serialize_batch(row) for row in rows]


def _serialize_batch(row: sqlite3.Row) -> dict[str, Any]:
    def _parse_json(value: Any, fallback: Any) -> Any:
        if value is None or value == "":
            return fallback
        if isinstance(value, str):
            return json.loads(value)
        return value

    batch = dict(row)
    batch["risk_factors"] = _parse_json(batch.pop("risk_factors_json", "[]"), [])
    batch["last_views"] = _parse_json(batch.pop("last_views_json", "[]"), [])
    batch["quality_details"] = _parse_json(batch.pop("quality_details_json", "{}"), {})
    return batch


def update_batch_assessment(batch_id: int, assessment: dict[str, Any]) -> None:
    conn = get_connection()
    conn.execute(
        """
        UPDATE inventory_batches SET
            last_condition = ?, estimated_shelf_min = ?, estimated_shelf_max = ?,
            risk_score = ?, risk_level = ?, priority_score = ?,
            risk_factors_json = ?, recommended_action = ?, estimate_basis = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            assessment["condition"],
            assessment["shelf_life_min"],
            assessment["shelf_life_max"],
            assessment["risk_score"],
            assessment["risk_level"],
            assessment["priority_score"],
            json.dumps(assessment["risk_factors"]),
            assessment["recommended_action"],
            assessment["estimate_basis"],
            batch_id,
        ),
    )
    conn.commit()
    conn.close()


def add_batch_inspection(
    batch_id: int,
    views: list[dict[str, Any]],
    detections: list[dict[str, Any]],
    quality_grade: str | None,
    quality_notes: str,
    quality_details: dict[str, str],
    fresh_count: int,
    rotten_count: int,
    inference_ms: float,
) -> None:
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO batch_inspections (
            batch_id, views_json, detections_json, quality_grade, quality_notes,
            quality_details_json, fresh_count, rotten_count, image_count, inference_ms
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            batch_id,
            json.dumps(views),
            json.dumps(detections),
            quality_grade,
            quality_notes,
            json.dumps(quality_details),
            fresh_count,
            rotten_count,
            len(views),
            inference_ms,
        ),
    )
    conn.execute(
        """
        UPDATE inventory_batches SET
            quality_grade = COALESCE(?, quality_grade),
            quality_notes = CASE WHEN ? = '' THEN quality_notes ELSE ? END,
            quality_details_json = CASE WHEN ? = '{}' THEN quality_details_json ELSE ? END,
            fresh_count = fresh_count + ?,
            rotten_count = rotten_count + ?,
            image_count = image_count + ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            quality_grade,
            quality_notes,
            quality_notes,
            json.dumps(quality_details),
            json.dumps(quality_details),
            fresh_count,
            rotten_count,
            len(views),
            batch_id,
        ),
    )
    conn.commit()
    conn.close()


def add_storage_reading(
    batch_id: int, temperature: float, humidity: float, source: str
) -> None:
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO storage_readings (batch_id, temperature, humidity, source)
        VALUES (?, ?, ?, ?)
        """,
        (batch_id, temperature, humidity, source),
    )
    conn.execute(
        """
        UPDATE inventory_batches SET storage_temperature = ?, humidity = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (temperature, humidity, batch_id),
    )
    conn.commit()
    conn.close()


def list_storage_readings(batch_id: int, limit: int = 50) -> list[dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT * FROM storage_readings WHERE batch_id = ?
        ORDER BY id DESC LIMIT ?
        """,
        (batch_id, max(1, min(limit, 200))),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def record_actual_waste(batch_id: int, quantity: int, reason: str) -> bool:
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT quantity FROM inventory_batches WHERE id = ?", (batch_id,)
    ).fetchone()
    if row is None or quantity > row["quantity"]:
        conn.rollback()
        conn.close()
        return False
    conn.execute(
        "INSERT INTO actual_waste_events (batch_id, quantity, reason) VALUES (?, ?, ?)",
        (batch_id, quantity, reason),
    )
    conn.execute(
        """
        UPDATE inventory_batches SET quantity = quantity - ?,
            updated_at = CURRENT_TIMESTAMP WHERE id = ?
        """,
        (quantity, batch_id),
    )
    conn.commit()
    conn.close()
    return True


def list_actual_waste(
    limit: int | None = 500,
    owner_user_id: int | None = None,
    all_users: bool = True,
) -> list[dict[str, Any]]:
    conn = get_connection()
    query = """
        SELECT w.*, b.batch_code, b.fruit_type
        FROM actual_waste_events w
        JOIN inventory_batches b ON b.id = w.batch_id
        WHERE (? = 1 OR b.owner_user_id IS ?)
        ORDER BY w.recorded_at DESC, w.id DESC
    """
    scope_value = None if all_users else owner_user_id
    if limit is None:
        rows = conn.execute(query, (int(all_users), scope_value)).fetchall()
    else:
        rows = conn.execute(query + " LIMIT ?", (int(all_users), scope_value, max(1, min(limit, 1000)))).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def batch_insights(owner_user_id: int | None = None, all_users: bool = True) -> dict[str, Any]:
    conn = get_connection()
    owner_filter = "" if all_users else " WHERE owner_user_id IS NULL" if owner_user_id is None else " WHERE owner_user_id = ?"
    owner_parameters = () if all_users or owner_user_id is None else (owner_user_id,)
    batch_totals = conn.execute(
        f"""
        SELECT COUNT(*) AS batch_count, COALESCE(SUM(quantity), 0) AS units_on_hand,
            COALESCE(SUM(CASE WHEN risk_level IN ('High', 'Critical') THEN 1 ELSE 0 END), 0)
                AS attention_batches
        FROM inventory_batches{owner_filter}
        """,
        owner_parameters,
    ).fetchone()
    waste_totals = conn.execute(
        f"""
        SELECT COUNT(*) AS waste_events, COALESCE(SUM(w.quantity), 0) AS actual_waste_units
        FROM actual_waste_events w JOIN inventory_batches b ON b.id = w.batch_id{owner_filter.replace('owner_user_id', 'b.owner_user_id')}
        """,
        owner_parameters,
    ).fetchone()
    prediction_filter = "" if all_users else " WHERE user_id IS NULL" if owner_user_id is None else " WHERE user_id = ?"
    condition = conn.execute(
        f"""
        SELECT condition, COUNT(*) AS count
        FROM predictions{prediction_filter} GROUP BY condition ORDER BY condition
        """,
        owner_parameters,
    ).fetchall()
    fruit_rejections = conn.execute(
        f"""
        SELECT REPLACE(label, 'Rotten', '') AS fruit_type, COUNT(*) AS rejected
        FROM predictions WHERE label LIKE 'Rotten%'{'' if all_users else ' AND user_id IS NULL' if owner_user_id is None else ' AND user_id = ?'}
        GROUP BY REPLACE(label, 'Rotten', '') ORDER BY rejected DESC, fruit_type
        """,
        owner_parameters,
    ).fetchall()
    conn.close()
    return {
        **dict(batch_totals),
        **dict(waste_totals),
        "condition_counts": [dict(row) for row in condition],
        "rejection_counts": [dict(row) for row in fruit_rejections],
        "predictions_are_model_outputs_not_ground_truth": True,
        "actual_waste_is_recorded_separately": True,
    }


def list_predictions(
    limit: int | None = 100,
    user_id: int | None = None,
    all_users: bool = True,
    guest_id: str | None = None,
):
    conn = get_connection()
    if all_users:
        user_filter, parameters = "", ()
    elif user_id is not None:
        user_filter, parameters = " WHERE user_id = ?", (user_id,)
    elif guest_id:
        user_filter, parameters = " WHERE user_id IS NULL AND guest_id = ?", (guest_id,)
    else:
        user_filter, parameters = " WHERE 1 = 0", ()
    if limit is None:
        rows = conn.execute(
            f"SELECT * FROM predictions{user_filter} ORDER BY timestamp DESC, id DESC", parameters
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT * FROM predictions{user_filter} ORDER BY timestamp DESC, id DESC LIMIT ?",
            (*parameters, max(1, min(limit, 500))),
        ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_prediction(
    prediction_id: int,
    user_id: int | None = None,
    all_users: bool = True,
    guest_id: str | None = None,
):
    conn = get_connection()
    if all_users:
        user_filter, parameters = "", (prediction_id,)
    elif user_id is not None:
        user_filter, parameters = " AND user_id = ?", (prediction_id, user_id)
    elif guest_id:
        user_filter, parameters = " AND user_id IS NULL AND guest_id = ?", (prediction_id, guest_id)
    else:
        user_filter, parameters = " AND 1 = 0", (prediction_id,)
    row = conn.execute(f"SELECT * FROM predictions WHERE id = ?{user_filter}", parameters).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_prediction(
    prediction_id: int,
    user_id: int | None = None,
    all_users: bool = True,
    guest_id: str | None = None,
) -> bool:
    conn = get_connection()
    if all_users:
        user_filter, parameters = "", (prediction_id,)
    elif user_id is not None:
        user_filter, parameters = " AND user_id = ?", (prediction_id, user_id)
    elif guest_id:
        user_filter, parameters = " AND user_id IS NULL AND guest_id = ?", (prediction_id, guest_id)
    else:
        user_filter, parameters = " AND 1 = 0", (prediction_id,)
    cursor = conn.execute(f"DELETE FROM predictions WHERE id = ?{user_filter}", parameters)
    conn.commit()
    conn.close()
    return cursor.rowcount > 0


def prediction_analytics(
    user_id: int | None = None,
    all_users: bool = True,
    guest_id: str | None = None,
):
    conn = get_connection()
    if all_users:
        user_filter, parameters = "", ()
    elif user_id is not None:
        user_filter, parameters = " WHERE user_id = ?", (user_id,)
    elif guest_id:
        user_filter, parameters = " WHERE user_id IS NULL AND guest_id = ?", (guest_id,)
    else:
        user_filter, parameters = " WHERE 1 = 0", ()
    totals = conn.execute(
        f"""
        SELECT COUNT(*) AS total, AVG(quality_score) AS average_quality,
               SUM(CASE WHEN condition = 'Fresh' THEN 1 ELSE 0 END) AS fresh,
               SUM(CASE WHEN condition = 'Rotten' THEN 1 ELSE 0 END) AS rotten,
               SUM(CASE WHEN waste_risk IN ('High', 'Very High') THEN 1 ELSE 0 END) AS high_waste
        FROM predictions{user_filter}
        """,
        parameters,
    ).fetchone()
    risk = conn.execute(
        f"SELECT waste_risk AS name, COUNT(*) AS value FROM predictions{user_filter} GROUP BY waste_risk ORDER BY value DESC",
        parameters,
    ).fetchall()
    fruits = conn.execute(
        f"SELECT label AS name, COUNT(*) AS value FROM predictions{user_filter} GROUP BY label ORDER BY value DESC",
        parameters,
    ).fetchall()
    trend = conn.execute(
        f"SELECT date(timestamp) AS name, COUNT(*) AS value, ROUND(AVG(quality_score), 1) AS quality "
        f"FROM predictions{user_filter} GROUP BY date(timestamp) ORDER BY name",
        parameters,
    ).fetchall()
    conn.close()
    return {
        **dict(totals),
        "risk_distribution": [dict(row) for row in risk],
        "fruit_distribution": [dict(row) for row in fruits],
        "trend": [dict(row) for row in trend],
    }


if __name__ == "__main__":
    init_db()
    print(f"Initialized DB at {DB_PATH}")
