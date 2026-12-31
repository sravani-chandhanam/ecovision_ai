import csv
import html
import json
import os
import time
import uuid
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path

from flask import Flask, request, jsonify, send_file, send_from_directory, session
from flask_cors import CORS
from reportlab.lib import colors
from reportlab.lib.pagesizes import legal, landscape, letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
from werkzeug.utils import secure_filename
from PIL import Image

from ecovision_engine import CLASSES, process_detections, summarize_detections
from auth_portal import create_app as mount_auth_portal, get_session_user
from services.decision_support import (
    FRUIT_RULES,
    MAX_BATCH_IMAGES,
    MAX_IMAGE_BYTES,
    QUALITY_FACTORS,
    VISUAL_RISK_FACTORS,
    assess_batch,
    validate_measurement,
)
from database import (
    add_batch_inspection,
    add_storage_reading,
    batch_insights,
    create_batch,
    delete_prediction,
    get_batch,
    get_prediction,
    init_db,
    insert_prediction,
    list_actual_waste,
    list_batches,
    list_predictions,
    list_storage_readings,
    prediction_analytics,
    record_actual_waste,
    update_batch_assessment,
)

app = Flask(__name__)
frontend_origins = [
    origin.strip()
    for origin in os.environ.get(
        "FRUITSENSE_FRONTEND_ORIGIN",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
CORS(app, resources={r"/*": {"origins": frontend_origins}}, supports_credentials=True)
mount_auth_portal(
    flask_app=app,
    frontend_origin=",".join(frontend_origins),
)
app.config["MAX_CONTENT_LENGTH"] = MAX_BATCH_IMAGES * MAX_IMAGE_BYTES + 1024 * 1024
init_db()

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "best.pt"
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
for d in (UPLOAD_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

# Allowed image extensions
ALLOWED_EXT = {"jpg", "jpeg", "png"}

# Attempt to load YOLO model at startup (if available)
MODEL = None
MODEL_LOADED = False
try:
    from ultralytics import YOLO

    if MODEL_PATH.exists():
        MODEL = YOLO(str(MODEL_PATH))
        MODEL_LOADED = True
except Exception as e:
    MODEL_LOADED = False


@app.route("/health", methods=["GET"])
def health():
    return jsonify(status="ok", model_exists=MODEL_PATH.exists(), model_loaded=MODEL_LOADED)


@app.errorhandler(413)
def request_too_large(error):
    app.logger.info("Rejected an oversized upload request: %s", error)
    return jsonify(error="The upload exceeds the configured request size limit."), 413


def require_workspace_user():
    user = get_session_user()
    if user is None:
        return None, (jsonify(error="Sign in as a farmer or wholesaler to access workspace data."), 401)
    if user["role"] not in {"farmer", "retailer", "wholesaler", "administrator"}:
        return None, (jsonify(error="This account cannot access workspace operations."), 403)
    return user, None


def prediction_scope(user):
    if user and user["role"] == "administrator":
        return None, True, None
    if user:
        return user["id"], False, None
    guest_id = session.get("guest_id")
    if not guest_id:
        guest_id = uuid.uuid4().hex
        session["guest_id"] = guest_id
    return None, False, guest_id


def batch_scope(user):
    if user["role"] == "administrator":
        return None, True
    return user["id"], False


def get_scoped_batch(batch_id, user):
    owner_user_id, all_users = batch_scope(user)
    return get_batch(batch_id, owner_user_id=owner_user_id, all_users=all_users)


def serialize_prediction(row):
    row["uploaded_url"] = f"/uploads/{row['filename']}"
    row["annotated_url"] = f"/outputs/{row['image_path']}" if row.get("image_path", "").startswith("annotated_") else row["uploaded_url"]
    return row


@app.route("/history", methods=["GET"])
@app.route("/api/history", methods=["GET"])
def history():
    user_id, all_users, guest_id = prediction_scope(get_session_user())
    return jsonify(predictions=[
        serialize_prediction(row)
        for row in list_predictions(user_id=user_id, all_users=all_users, guest_id=guest_id)
    ])


@app.route("/history/<int:prediction_id>", methods=["GET"])
@app.route("/api/history/<int:prediction_id>", methods=["GET"])
def history_detail(prediction_id):
    user_id, all_users, guest_id = prediction_scope(get_session_user())
    row = get_prediction(prediction_id, user_id=user_id, all_users=all_users, guest_id=guest_id)
    if not row:
        return jsonify(error="Prediction not found"), 404
    return jsonify(serialize_prediction(row))


@app.route("/history/<int:prediction_id>", methods=["DELETE"])
@app.route("/api/history/<int:prediction_id>", methods=["DELETE"])
def history_delete(prediction_id):
    user_id, all_users, guest_id = prediction_scope(get_session_user())
    if not delete_prediction(
        prediction_id, user_id=user_id, all_users=all_users, guest_id=guest_id
    ):
        return jsonify(error="Prediction not found"), 404
    return jsonify(deleted=True)


@app.route("/analytics", methods=["GET"])
@app.route("/api/analytics", methods=["GET"])
def analytics():
    user_id, all_users, guest_id = prediction_scope(get_session_user())
    return jsonify(
        prediction_analytics(user_id=user_id, all_users=all_users, guest_id=guest_id)
    )


@app.route("/inventory", methods=["GET"])
@app.route("/api/inventory", methods=["GET"])
def inventory():
    user_id, all_users, guest_id = prediction_scope(get_session_user())
    return jsonify(items=[
        serialize_prediction(row)
        for row in list_predictions(user_id=user_id, all_users=all_users, guest_id=guest_id)
    ])


def refresh_batch_assessment(batch_id: int, user):
    batch = get_scoped_batch(batch_id, user)
    if batch is None:
        return None
    update_batch_assessment(batch_id, assess_batch(batch))
    return get_batch(batch_id)


@app.route("/api/batches", methods=["GET", "POST"])
def batches():
    user, failure = require_workspace_user()
    if failure:
        return failure
    owner_user_id, all_users = batch_scope(user)
    if request.method == "GET":
        return jsonify(batches=list_batches(owner_user_id, all_users))

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Batch details must be sent as a JSON object."), 400
    fruit_type = payload.get("fruit_type")
    if not isinstance(fruit_type, str) or fruit_type not in FRUIT_RULES:
        return jsonify(error="Select one of the supported fruit types."), 400
    try:
        raw_quantity = payload.get("quantity")
        quantity = int(raw_quantity)
        received = date.fromisoformat(str(payload.get("date_received", "")))
    except (TypeError, ValueError):
        return jsonify(error="Quantity and date received are required and must be valid."), 400
    if isinstance(raw_quantity, bool) or str(raw_quantity).strip() != str(quantity):
        return jsonify(error="Quantity must be a whole number."), 400
    if quantity < 1 or quantity > 1_000_000:
        return jsonify(error="Quantity must be between 1 and 1,000,000."), 400
    if received > date.today():
        return jsonify(error="Date received cannot be in the future."), 400

    temperature = payload.get("storage_temperature")
    humidity = payload.get("humidity")
    if (temperature is None) != (humidity is None):
        return jsonify(error="Provide both storage temperature and humidity, or neither."), 400
    if temperature is not None:
        try:
            temperature, humidity = validate_measurement(temperature, humidity)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    batch_code = f"FS-{date.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    batch_id = create_batch(
        batch_code,
        fruit_type,
        quantity,
        received.isoformat(),
        temperature,
        humidity,
        owner_user_id=None if all_users else owner_user_id,
    )
    batch = refresh_batch_assessment(batch_id, user)
    return jsonify(batch=batch), 201


@app.route("/api/batches/<int:batch_id>/inspect", methods=["POST"])
def inspect_batch(batch_id: int):
    user, failure = require_workspace_user()
    if failure:
        return failure
    batch = get_scoped_batch(batch_id, user)
    if batch is None:
        return jsonify(error="Batch not found."), 404
    if not MODEL_LOADED:
        return jsonify(error="YOLO model is not loaded on the server."), 503

    files = request.files.getlist("images")
    if not files or len(files) > MAX_BATCH_IMAGES:
        return jsonify(error=f"Choose between 1 and {MAX_BATCH_IMAGES} inspection photos."), 400

    try:
        view_labels = json.loads(request.form.get("views", "[]"))
    except json.JSONDecodeError:
        return jsonify(error="Inspection view labels must be valid JSON."), 400
    allowed_views = {"Front", "Back", "Left", "Right", "Top", "Other"}
    if (
        not isinstance(view_labels, list)
        or len(view_labels) != len(files)
        or any(not isinstance(view, str) or view not in allowed_views for view in view_labels)
    ):
        return jsonify(error="Assign a valid view label to every inspection photo."), 400

    quality_grade = request.form.get("quality_grade") or None
    if quality_grade is not None and quality_grade not in QUALITY_FACTORS:
        return jsonify(error="Select a valid staff-recorded visual quality grade."), 400
    quality_notes = request.form.get("quality_notes", "").strip()
    if len(quality_notes) > 1000:
        return jsonify(error="Visual inspection notes must be 1,000 characters or fewer."), 400
    try:
        submitted_details = json.loads(request.form.get("quality_details", "{}"))
    except json.JSONDecodeError:
        return jsonify(error="Visual checklist values must be valid JSON."), 400
    if not isinstance(submitted_details, dict) or any(
        field not in VISUAL_RISK_FACTORS
        or not isinstance(value, str)
        or value not in VISUAL_RISK_FACTORS[field]
        for field, value in submitted_details.items()
    ):
        return jsonify(error="Visual checklist contains an unsupported field or value."), 400
    quality_details = {
        field: submitted_details.get(field, "not_checked")
        for field in VISUAL_RISK_FACTORS
    }

    views = []
    all_detections = []
    fresh_count = 0
    rotten_count = 0
    inference_started = time.perf_counter()

    for index, file in enumerate(files):
        if not file.filename:
            return jsonify(error=f"Inspection photo {index + 1} has no filename."), 400
        if not allowed_file(file.filename):
            return jsonify(error=f"Unsupported image type for photo {index + 1}."), 400

        filename = secure_filename(file.filename)
        unique = f"{uuid.uuid4().hex}_{filename}"
        upload_path = UPLOAD_DIR / unique
        file.save(upload_path)
        if upload_path.stat().st_size > MAX_IMAGE_BYTES:
            return jsonify(error=f"Each photo must be 10 MB or smaller (photo {index + 1})."), 413
        try:
            with Image.open(upload_path) as source_image:
                if source_image.width * source_image.height > 25_000_000:
                    return jsonify(error=f"Photo {index + 1} has too many pixels to inspect safely."), 400
                source_image.verify()
        except (OSError, ValueError, Image.DecompressionBombError):
            return jsonify(error=f"Photo {index + 1} is not a readable image."), 400

        try:
            results = MODEL.predict(source=str(upload_path), imgsz=640, conf=0.25)
        except Exception as exc:
            return jsonify(error=f"YOLO inference failed for photo {index + 1}: {exc}"), 500
        if not results:
            return jsonify(error=f"YOLO returned no result for photo {index + 1}."), 500

        result = results[0]
        raw_detections = []
        for box in getattr(result, "boxes", []):
            class_id = int(getattr(box, "cls", 0))
            confidence = float(getattr(box, "conf", 0.0))
            coordinates = getattr(box, "xyxy", None)
            box_coordinates = coordinates[0].tolist() if coordinates is not None else None
            label = result.names.get(class_id, str(class_id))
            raw_detections.append(
                {
                    "label": label,
                    "confidence": confidence,
                    "box": box_coordinates,
                }
            )
        enriched = process_detections(raw_detections)
        for detection in enriched:
            detection["view"] = view_labels[index]
            detection["image_index"] = index
            if detection["label"].startswith("Fresh"):
                fresh_count += 1
            elif detection["label"].startswith("Rotten"):
                rotten_count += 1

            insert_prediction(
                filename=unique,
                label=detection["label"],
                condition="Fresh" if detection["label"].startswith("Fresh") else "Rotten",
                confidence=detection["confidence"],
                quality_score=detection["quality_score"],
                quality_level=detection["quality_level"],
                shelf_min=detection["shelf_life_min"],
                shelf_max=detection["shelf_life_max"],
                waste_risk=detection["waste_risk"],
                waste_risk_score=detection["waste_risk_score"],
                recommendation=detection["recommendation"],
                image_path=unique,
                batch_id=batch_id,
                view_label=view_labels[index],
                user_id=batch["owner_user_id"],
            )
        all_detections.extend(enriched)

        annotated_url = None
        try:
            annotated = result.plot()
            if annotated is not None and hasattr(annotated, "shape"):
                annotated_name = f"annotated_{unique}.png"
                # Ultralytics plot() returns a BGR numpy array; convert to RGB for PIL.
                rgb_annotated = annotated[..., ::-1] if annotated.ndim == 3 and annotated.shape[2] == 3 else annotated
                Image.fromarray(rgb_annotated).save(OUTPUT_DIR / annotated_name)
                annotated_url = f"/outputs/{annotated_name}"
        except (OSError, ValueError, TypeError) as exc:
            app.logger.warning(
                "Could not save annotated view for batch %s: %s",
                batch["batch_code"],
                exc,
            )

        views.append(
            {
                "filename": unique,
                "view": view_labels[index],
                "uploaded_url": f"/uploads/{unique}",
                "annotated_url": annotated_url,
                "detection_count": len(enriched),
            }
        )

    inference_ms = (time.perf_counter() - inference_started) * 1000
    add_batch_inspection(
        batch_id,
        views,
        all_detections,
        quality_grade,
        quality_notes,
        quality_details,
        fresh_count,
        rotten_count,
        inference_ms,
    )
    updated_batch = refresh_batch_assessment(batch_id, user)
    return jsonify(
        batch=updated_batch,
        inspection={
            "views": views,
            "detections": all_detections,
            "fresh_observations": fresh_count,
            "rotten_observations": rotten_count,
            "inference_ms": round(inference_ms, 1),
            "quality_grade_source": "staff visual assessment" if quality_grade else None,
            "duplicate_fruit_caveat": (
                "Counts are detections across views and may include the same fruit more than once."
            ),
        },
    ), 201


@app.route("/api/batches/<int:batch_id>/readings", methods=["GET", "POST"])
def batch_readings(batch_id: int):
    user, failure = require_workspace_user()
    if failure:
        return failure
    if get_scoped_batch(batch_id, user) is None:
        return jsonify(error="Batch not found."), 404
    if request.method == "GET":
        return jsonify(readings=list_storage_readings(batch_id))

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Storage readings must be sent as a JSON object."), 400
    source = payload.get("source", "manual")
    if source != "manual":
        return jsonify(error="Automated sensor readings are not enabled; enter a manual reading."), 400
    try:
        temperature, humidity = validate_measurement(
            payload.get("temperature"), payload.get("humidity")
        )
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    add_storage_reading(batch_id, temperature, humidity, source)
    return jsonify(batch=refresh_batch_assessment(batch_id, user)), 201


@app.route("/api/batches/<int:batch_id>/waste", methods=["POST"])
def record_batch_waste(batch_id: int):
    user, failure = require_workspace_user()
    if failure:
        return failure
    if get_scoped_batch(batch_id, user) is None:
        return jsonify(error="Batch not found."), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Waste events must be sent as a JSON object."), 400
    try:
        raw_quantity = payload.get("quantity")
        quantity = int(raw_quantity)
    except (TypeError, ValueError):
        return jsonify(error="Waste quantity must be a positive whole number."), 400
    raw_reason = payload.get("reason", "")
    reason = raw_reason.strip() if isinstance(raw_reason, str) else ""
    if isinstance(raw_quantity, bool) or str(raw_quantity).strip() != str(quantity):
        return jsonify(error="Waste quantity must be a whole number."), 400
    if quantity < 1 or not reason or len(reason) > 500:
        return jsonify(error="Provide a positive quantity and a reason of 1–500 characters."), 400
    if not record_actual_waste(batch_id, quantity, reason):
        return jsonify(error="Waste quantity exceeds available batch stock."), 400
    return jsonify(batch=refresh_batch_assessment(batch_id, user)), 201


@app.route("/api/batches/<int:batch_id>/qr", methods=["GET"])
def batch_qr(batch_id: int):
    user, failure = require_workspace_user()
    if failure:
        return failure
    batch = get_scoped_batch(batch_id, user)
    if batch is None:
        return jsonify(error="Batch not found."), 404
    try:
        import qrcode
    except ImportError:
        return jsonify(error="QR generation is unavailable; install the declared qrcode dependency."), 503
    app_url = os.environ.get("FRUITSENSE_APP_URL", "http://localhost:5173").rstrip("/")
    qr_content = f"{app_url}/inventory?batch={batch['batch_code']}"
    image = qrcode.make(qr_content)
    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return send_file(output, mimetype="image/png", download_name=f"{batch['batch_code']}.png")


@app.route("/api/insights/summary", methods=["GET"])
def insights_summary():
    user, failure = require_workspace_user()
    if failure:
        return failure
    owner_user_id, all_users = batch_scope(user)
    return jsonify(batch_insights(owner_user_id, all_users))


def report_data(
    report_type,
    owner_user_id,
    all_users,
    prediction_user_id,
    all_predictions,
    guest_id,
):
    if report_type == "batches":
        headers = [
            "batch_code", "fruit_type", "quantity_on_hand", "date_received",
            "condition_observations", "visual_grade_staff_recorded",
            "storage_temperature_c", "humidity_percent",
            "estimated_shelf_min_days", "estimated_shelf_max_days",
            "risk_level_estimate", "risk_score_estimate", "priority_score",
            "recommended_action", "estimate_basis",
        ]
        rows = [
            [
                batch["batch_code"], batch["fruit_type"], batch["quantity"],
                batch["date_received"], batch["last_condition"],
                batch["quality_grade"], batch["storage_temperature"],
                batch["humidity"], batch["estimated_shelf_min"],
                batch["estimated_shelf_max"], batch["risk_level"],
                batch["risk_score"], batch["priority_score"],
                batch["recommended_action"], batch["estimate_basis"],
            ]
            for batch in list_batches(owner_user_id, all_users)
        ]
    elif report_type == "waste":
        headers = ["recorded_at", "batch_code", "fruit_type", "quantity_discarded", "reason"]
        rows = [
            [
                event["recorded_at"], event["batch_code"], event["fruit_type"],
                event["quantity"], event["reason"],
            ]
            for event in list_actual_waste(
                limit=None, owner_user_id=owner_user_id, all_users=all_users
            )
        ]
    elif report_type == "analyses":
        headers = [
            "timestamp", "batch_id", "view", "label", "condition",
            "confidence", "filename",
        ]
        rows = [
            [
                row["timestamp"], row.get("batch_id"), row.get("view_label"),
                row["label"], row["condition"], row["confidence"], row["filename"],
            ]
            for row in list_predictions(
                limit=None,
                user_id=prediction_user_id,
                all_users=all_predictions,
                guest_id=guest_id,
            )
        ]
    else:
        return None
    return headers, rows


def current_report_data(report_type, user):
    owner_user_id, all_users = batch_scope(user)
    prediction_user_id, all_predictions, guest_id = prediction_scope(user)
    return report_data(
        report_type,
        owner_user_id,
        all_users,
        prediction_user_id,
        all_predictions,
        guest_id,
    )


@app.route("/api/reports.csv", methods=["GET"])
def reports_csv():
    user, failure = require_workspace_user()
    if failure:
        return failure
    report_type = request.args.get("type", "batches")
    data = current_report_data(report_type, user)
    if data is None:
        return jsonify(error="Report type must be batches, waste, or analyses."), 400
    headers, rows = data
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return send_file(
        BytesIO(output.getvalue().encode("utf-8-sig")),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"fruisense-{report_type}-report.csv",
    )


@app.route("/api/reports.pdf", methods=["GET"])
def reports_pdf():
    user, failure = require_workspace_user()
    if failure:
        return failure
    report_type = request.args.get("type", "batches")
    data = current_report_data(report_type, user)
    if data is None:
        return jsonify(error="Report type must be batches, waste, or analyses."), 400
    headers, rows = data

    output = BytesIO()
    page_size = landscape(legal)
    document = SimpleDocTemplate(
        output,
        pagesize=page_size,
        leftMargin=0.35 * inch,
        rightMargin=0.35 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.4 * inch,
        title=f"EcoVision {report_type.title()} Report",
    )
    styles = getSampleStyleSheet()
    cell_style = ParagraphStyle(
        "ReportCell",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7,
        leading=8,
        spaceAfter=0,
    )
    header_style = ParagraphStyle(
        "ReportHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )
    title = Paragraph(f"EcoVision {report_type.title()} Report", styles["Title"])
    table_rows = [
        [Paragraph(html.escape(header.replace("_", " ").title()), header_style) for header in headers]
    ]
    table_rows.extend([
        [Paragraph(html.escape("" if value is None else str(value)), cell_style) for value in row]
        for row in rows
    ])
    if not rows:
        table_rows.append([Paragraph("No records found.", cell_style)] + [""] * (len(headers) - 1))

    content_width = page_size[0] - document.leftMargin - document.rightMargin
    column_width = content_width / len(headers)
    table = LongTable(
        table_rows,
        colWidths=[column_width] * len(headers),
        repeatRows=1,
        hAlign="LEFT",
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#006b58")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5d1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f7f5")]),
    ]))
    document.build([title, Spacer(1, 0.15 * inch), table])
    output.seek(0)
    return send_file(
        output,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"fruisense-{report_type}-report.pdf",
    )


@app.route("/api/history/<int:prediction_id>/report.pdf", methods=["GET"])
def prediction_pdf_report(prediction_id):
    user_id, all_users, guest_id = prediction_scope(get_session_user())
    prediction = get_prediction(
        prediction_id,
        user_id=user_id,
        all_users=all_users,
        guest_id=guest_id,
    )
    if prediction is None:
        return jsonify(error="Prediction not found"), 404

    label = prediction.get("label") or "Unknown"
    detected_fruit = label.replace("Fresh", "", 1).replace("Rotten", "", 1).strip()
    confirmed_fruit = request.args.get("confirmed_fruit", "").strip()
    confirmed_condition = request.args.get("confirmed_condition", "").strip()
    fruit_matches = bool(
        confirmed_fruit
        and detected_fruit.casefold() == confirmed_fruit.casefold()
    )
    condition = prediction.get("condition") or "Unknown"
    condition_matches = confirmed_condition == condition and condition in {"Fresh", "Rotten"}
    confidence = float(prediction.get("confidence") or 0)
    guidance_ready = fruit_matches and condition_matches and confidence >= 0.6
    if not confirmed_fruit:
        action = "Withheld: the fruit identity was not confirmed by the user."
    elif not fruit_matches:
        action = (
            f"Withheld: the model label indicates {detected_fruit}, but the user "
            f"confirmed {confirmed_fruit}. Verify the fruit and result manually."
        )
    elif not condition_matches:
        action = (
            f"Withheld: the model condition is {condition}, but the user confirmed "
            f"{confirmed_condition or 'no condition'}. Verify manually."
        )
    elif confidence < 0.6:
        action = "Withheld: model confidence is below the 60% demonstration threshold. Verify manually."
    elif condition == "Fresh":
        action = (
            "Use first-in, first-out stock rotation and have staff inspect the fruit. "
            "Follow local handling requirements; this model output is not a food-safety clearance."
        )
    else:
        action = (
            "If staff confirm spoilage, remove the fruit from sale and consumption, "
            "record waste only when it is actually discarded, and compost only where "
            "local rules allow. The model does not establish food safety."
        )

    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f"EcoVision Scan {prediction_id} Report",
    )
    styles = getSampleStyleSheet()
    body_style = ParagraphStyle(
        "ScanReportBody",
        parent=styles["BodyText"],
        leading=14,
        spaceAfter=8,
    )
    details = [
        ("Saved at", prediction.get("timestamp") or "Not recorded"),
        ("Model class (not ground truth)", label),
        ("User-confirmed fruit", confirmed_fruit or "Not confirmed"),
        ("Identity check", "Match" if fruit_matches else "Mismatch or unconfirmed"),
        ("Model confidence", f"{confidence * 100:.1f}%"),
        ("Model condition candidate", condition),
        ("User-confirmed condition", confirmed_condition or "Not confirmed"),
        ("Condition check", "Match" if condition_matches else "Mismatch or unconfirmed"),
        (
            "Rule-based quality index",
            f"{float(prediction.get('quality_score') or 0):.1f} / 100"
            if guidance_ready else "Withheld until identity and confidence checks pass",
        ),
        (
            "Planning shelf-life estimate",
            f"{prediction.get('shelf_min', 0)}-{prediction.get('shelf_max', 0)} days"
            if guidance_ready else "Withheld until identity and confidence checks pass",
        ),
        (
            "Estimated waste-risk category and index (0-1)",
            f"{prediction.get('waste_risk') or 'Not available'} / "
            f"{float(prediction.get('waste_risk_score') or 0):.3f}"
            if guidance_ready else "Withheld until identity and confidence checks pass",
        ),
        ("Suggested sustainable action", action),
    ]
    table_rows = [
        [
            Paragraph(html.escape(str(key)), body_style),
            Paragraph(html.escape(str(value)), body_style),
        ]
        for key, value in details
    ]
    table = LongTable(table_rows, colWidths=[2.0 * inch, 4.9 * inch], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5d1")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f7f5")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    notes = Paragraph(
        "Decision-support values are unvalidated planning estimates, not measured "
        "quality, observed shelf life, actual waste, or food-safety advice. Verify "
        "the fruit and condition before taking action. The detector has no Mango class.",
        body_style,
    )
    document.build([
        Paragraph("EcoVision Individual Scan Report", styles["Title"]),
        Paragraph("Model output and human verification", styles["Heading2"]),
        table,
        Spacer(1, 0.15 * inch),
        notes,
    ])
    output.seek(0)
    return send_file(
        output,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"ecovision-scan-{prediction_id}.pdf",
    )


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


@app.route("/uploads/<path:filename>", methods=["GET"])
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/outputs/<path:filename>", methods=["GET"])
def output_file(filename):
    return send_from_directory(OUTPUT_DIR, filename)


@app.route("/predict", methods=["POST"])
@app.route("/api/predict", methods=["POST"])
def predict():
    if "file" not in request.files:
        return jsonify(error="No file part"), 400
    f = request.files["file"]
    if f.filename == "":
        return jsonify(error="No selected file"), 400
    if not allowed_file(f.filename):
        return jsonify(error="Unsupported file type"), 400
    if not MODEL_LOADED:
        return jsonify(error="Model not loaded on server"), 503

    # Save upload
    filename = secure_filename(f.filename)
    unique = f"{uuid.uuid4().hex}_{filename}"
    upload_path = UPLOAD_DIR / unique
    f.save(upload_path)

    # Run inference
    try:
        results = MODEL.predict(source=str(upload_path), imgsz=640, conf=0.25)
    except Exception as e:
        return jsonify(error=f"Model inference failed: {e}"), 500

    # Process first image results
    detections = []
    try:
        res = results[0]
        # res.boxes holds detections
        for box in getattr(res, "boxes", []):
            # box may contain .cls, .conf, .xyxy
            cls = int(getattr(box, "cls", 0))
            conf = float(getattr(box, "conf", 0.0))
            xyxy = getattr(box, "xyxy", None)
            label = res.names.get(cls, str(cls)) if hasattr(res, "names") else str(cls)
            if label.isdigit() and 0 <= cls < len(CLASSES):
                label = CLASSES[cls]
            detections.append({"label": label, "confidence": conf, "box": xyxy.tolist() if xyxy is not None else None})
    except Exception:
        # fallback: if results.boxes is not iterable in this environment
        detections = []

    enriched = process_detections(detections)

    # Save annotated image
    try:
        annotated = results[0].plot()
        if annotated is not None:
            if hasattr(annotated, "shape"):
                # Ultralytics plot() returns a BGR numpy array; convert to RGB for PIL.
                rgb_annotated = annotated[..., ::-1] if annotated.ndim == 3 and annotated.shape[2] == 3 else annotated
                img = Image.fromarray(rgb_annotated)
                out_name = f"annotated_{unique}.png"
                out_path = OUTPUT_DIR / out_name
                img.save(out_path)
            else:
                out_name = None
        else:
            out_name = None
    except Exception:
        out_name = None

    # Persist each detection (one DB row per detection)
    inserted_ids = []
    user = get_session_user()
    guest_id = None if user else prediction_scope(None)[2]
    for det in enriched:
        pid = insert_prediction(
            filename=unique,
            label=det.get("label"),
            condition=("Fresh" if det.get("label", "").startswith("Fresh") else "Rotten"),
            confidence=det.get("confidence", 0.0),
            quality_score=det.get("quality_score", 0.0),
            quality_level=det.get("quality_level", ""),
            shelf_min=det.get("shelf_life_min", 0),
            shelf_max=det.get("shelf_life_max", 0),
            waste_risk=det.get("waste_risk", ""),
            waste_risk_score=det.get("waste_risk_score", 0.0),
            recommendation=det.get("recommendation", ""),
            image_path=str(out_name) if out_name else str(unique),
            user_id=user["id"] if user else None,
            guest_id=guest_id,
        )
        inserted_ids.append(pid)

    response = {
        "filename": unique,
        "uploaded_url": f"/uploads/{unique}",
        "annotated_url": f"/outputs/{out_name}" if out_name else None,
        "detections": enriched,
        "summary": summarize_detections(enriched),
        "db_ids": inserted_ids,
    }
    return jsonify(response)


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
