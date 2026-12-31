import io
import json
from datetime import date

import pytest
from PIL import Image

import database
import app as backend_app
from auth_portal import initialize_database as initialize_auth_database
from database import get_connection
from services.decision_support import assess_batch


class FakeCoordinates(list):
    def tolist(self):
        return list(self)


class FakeXYXY(list):
    def tolist(self):
        return [coordinate.tolist() for coordinate in self]


class FakeBox:
    cls = 0
    conf = 0.95
    xyxy = FakeXYXY([FakeCoordinates([10.0, 12.0, 80.0, 90.0])])


class FakeResult:
    names = {0: "FreshApple"}
    boxes = [FakeBox()]

    def plot(self):
        return None


class EmptyResult(FakeResult):
    boxes = []


class FakeModel:
    def predict(self, **kwargs):
        assert kwargs["imgsz"] == 640
        return [FakeResult()]


class NoDetectionModel:
    def predict(self, **kwargs):
        assert kwargs["imgsz"] == 640
        return [EmptyResult()]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(backend_app, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(backend_app, "OUTPUT_DIR", tmp_path / "outputs")
    backend_app.UPLOAD_DIR.mkdir()
    backend_app.OUTPUT_DIR.mkdir()
    database.init_db()
    auth_database = tmp_path / "accounts.db"
    monkeypatch.setitem(backend_app.app.config, "DATABASE_PATH", str(auth_database))
    initialize_auth_database(auth_database)
    monkeypatch.setattr(backend_app, "MODEL", FakeModel())
    monkeypatch.setattr(backend_app, "MODEL_LOADED", True)
    test_client = backend_app.app.test_client()
    csrf_token = test_client.get("/api/csrf").get_json()["csrf_token"]
    registered = test_client.post(
        "/api/register",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "display_name": "Test Farmer",
            "email": "farmer@example.com",
            "password": "secure-test-password",
            "role": "farmer",
        },
    )
    assert registered.status_code == 201
    test_client.post(
        "/api/login",
        headers={"X-CSRF-Token": csrf_token},
        json={"email": "farmer@example.com", "password": "secure-test-password"},
    )
    return test_client


def image_bytes():
    image = Image.new("RGB", (64, 64), color="green")
    content = io.BytesIO()
    image.save(content, format="JPEG")
    content.seek(0)
    return content


def create_apple_batch(client):
    response = client.post(
        "/api/batches",
        json={
            "fruit_type": "Apple",
            "quantity": 30,
            "date_received": date.today().isoformat(),
            "storage_temperature": 3,
            "humidity": 90,
        },
    )
    assert response.status_code == 201
    return response.get_json()["batch"]


def test_batch_multi_view_inspection_persists_model_observations(client):
    batch = create_apple_batch(client)
    response = client.post(
        f"/api/batches/{batch['id']}/inspect",
        data={
            "views": json.dumps(["Front", "Back"]),
            "quality_grade": "Good",
            "quality_notes": "No visible bruising.",
            "quality_details": json.dumps(
                {
                    "appearance": "normal",
                    "bruising": "none",
                    "surface": "intact",
                    "mold": "not_observed",
                }
            ),
            "images": [
                (image_bytes(), "front.jpg"),
                (image_bytes(), "back.jpg"),
            ],
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["inspection"]["fresh_observations"] == 2
    assert payload["inspection"]["duplicate_fruit_caveat"]
    assert payload["batch"]["quality_grade"] == "Good"
    assert payload["batch"]["image_count"] == 2
    assert payload["batch"]["quality_details"]["mold"] == "not_observed"
    assert payload["batch"]["risk_level"] in {"Low", "Medium", "High", "Critical"}

    connection = get_connection()
    rows = connection.execute(
        "SELECT label, batch_id, view_label FROM predictions WHERE batch_id = ? ORDER BY id",
        (batch["id"],),
    ).fetchall()
    connection.close()
    assert [(row["label"], row["view_label"]) for row in rows] == [
        ("FreshApple", "Front"),
        ("FreshApple", "Back"),
    ]


def test_storage_reading_and_actual_waste_are_separate_records(client):
    batch = create_apple_batch(client)
    reading = client.post(
        f"/api/batches/{batch['id']}/readings",
        json={"temperature": 8, "humidity": 70, "source": "manual"},
    )
    assert reading.status_code == 201
    assert reading.get_json()["batch"]["storage_temperature"] == 8
    history = client.get(f"/api/batches/{batch['id']}/readings").get_json()["readings"]
    assert history[0]["source"] == "manual"

    rejected = client.post(
        f"/api/batches/{batch['id']}/waste",
        json={"quantity": 31, "reason": "Over stock"},
    )
    assert rejected.status_code == 400

    recorded = client.post(
        f"/api/batches/{batch['id']}/waste",
        json={"quantity": 4, "reason": "Observed spoilage"},
    )
    assert recorded.status_code == 201
    refreshed = client.get("/api/batches").get_json()["batches"][0]
    assert refreshed["quantity"] == 26

    summary = client.get("/api/insights/summary").get_json()
    assert summary["actual_waste_units"] == 4
    assert summary["actual_waste_is_recorded_separately"] is True


def test_batch_validation_and_csv_exports(client):
    invalid = client.post(
        "/api/batches",
        json={"fruit_type": "Apple", "quantity": -1, "date_received": "2026-01-01"},
    )
    assert invalid.status_code == 400

    batch = create_apple_batch(client)
    qr = client.get(f"/api/batches/{batch['id']}/qr")
    assert qr.status_code == 200
    assert qr.mimetype == "image/png"

    report = client.get("/api/reports.csv?type=batches")
    assert report.status_code == 200
    assert b"batch_code" in report.data
    assert batch["batch_code"].encode() in report.data

    invalid_report = client.get("/api/reports.csv?type=unrecognized")
    assert invalid_report.status_code == 400


def test_pdf_reports_are_downloadable_for_each_report_type(client):
    for report_type in ("batches", "analyses", "waste"):
        response = client.get(f"/api/reports.pdf?type={report_type}")
        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        assert response.data.startswith(b"%PDF-")
        assert f"fruisense-{report_type}-report.pdf" in response.headers["Content-Disposition"]

    invalid_report = client.get("/api/reports.pdf?type=unrecognized")
    assert invalid_report.status_code == 400


def test_staff_recorded_mold_observation_raises_priority(client):
    batch = create_apple_batch(client)
    response = client.post(
        f"/api/batches/{batch['id']}/inspect",
        data={
            "views": json.dumps(["Front"]),
            "quality_grade": "Good",
            "quality_details": json.dumps({"mold": "observed"}),
            "images": [(image_bytes(), "front.jpg")],
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    refreshed = response.get_json()["batch"]
    assert refreshed["risk_score"] >= 75
    assert refreshed["risk_level"] == "Critical"
    assert "Separate" in refreshed["recommended_action"]


def test_sensor_values_are_not_mislabeled_as_live_readings(client):
    batch = create_apple_batch(client)
    response = client.post(
        f"/api/batches/{batch['id']}/readings",
        json={"temperature": 4, "humidity": 80, "source": "sensor"},
    )
    assert response.status_code == 400


def test_guest_cannot_access_batches_and_other_accounts_cannot_read_them(client):
    batch = create_apple_batch(client)
    guest = backend_app.app.test_client()
    assert guest.get("/api/batches").status_code == 401

    csrf_token = client.get("/api/csrf").get_json()["csrf_token"]
    client.post("/api/logout", headers={"X-CSRF-Token": csrf_token}, json={})
    csrf_token = client.get("/api/csrf").get_json()["csrf_token"]
    client.post(
        "/api/register",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "display_name": "Second Farmer",
            "email": "second@example.com",
            "password": "secure-test-password",
            "role": "farmer",
        },
    )
    client.post(
        "/api/login",
        headers={"X-CSRF-Token": csrf_token},
        json={"email": "second@example.com", "password": "secure-test-password"},
    )

    assert client.get("/api/batches").get_json()["batches"] == []
    assert client.get(f"/api/batches/{batch['id']}/readings").status_code == 404


def test_authenticated_analysis_is_saved_only_to_the_farmer_history(client):
    response = client.post(
        "/api/predict",
        data={"file": (image_bytes(), "apple.jpg")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    assert response.get_json()["detections"][0]["label"] == "FreshApple"

    farmer_history = client.get("/api/history").get_json()["predictions"]
    assert len(farmer_history) == 1
    assert farmer_history[0]["user_id"] is not None

    guest = backend_app.app.test_client()
    assert guest.get("/api/history").get_json()["predictions"] == []


def test_any_rotten_observation_places_batch_in_high_risk():
    assessment = assess_batch(
        {
            "fruit_type": "Apple",
            "quantity": 100,
            "date_received": date.today().isoformat(),
            "quality_grade": "Excellent",
            "quality_details": {},
            "storage_temperature": 3,
            "humidity": 90,
            "fresh_count": 9,
            "rotten_count": 1,
        }
    )
    assert assessment["risk_score"] >= 60
    assert assessment["risk_level"] == "High"


def test_images_without_fruit_detections_do_not_get_fake_estimates(client, monkeypatch):
    batch = create_apple_batch(client)
    monkeypatch.setattr(backend_app, "MODEL", NoDetectionModel())
    response = client.post(
        f"/api/batches/{batch['id']}/inspect",
        data={
            "views": json.dumps(["Front"]),
            "images": [(image_bytes(), "empty.jpg")],
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    updated = response.get_json()["batch"]
    assert updated["last_condition"] == "No fruit detection"
    assert updated["risk_level"] == "Unassessed"
    assert updated["estimated_shelf_min"] is None
