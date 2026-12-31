import io

import database
from app import app
from database import init_db, insert_prediction
from ecovision_engine import process_detections


def test_health_endpoint():
    client = app.test_client()
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "ok"


def test_main_app_auth_allows_local_frontend_session_cookies():
    client = app.test_client()
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        response = client.get("/api/csrf", headers={"Origin": origin})
        assert response.headers["Access-Control-Allow-Origin"] == origin
        assert response.headers["Access-Control-Allow-Credentials"] == "true"


def test_prediction_api_allows_credentialed_frontend_requests():
    response = app.test_client().options(
        "/predict",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:5173"
    assert response.headers["Access-Control-Allow-Credentials"] == "true"


def test_predict_rejects_invalid_file_type():
    client = app.test_client()
    response = client.post(
        "/predict",
        data={"file": (io.BytesIO(b"not an image"), "bad.txt")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400


def test_guest_prediction_history_is_isolated_by_browser_session(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "guest-test.db")
    init_db()
    first_guest = app.test_client()
    second_guest = app.test_client()

    assert first_guest.get("/api/history").status_code == 200
    assert second_guest.get("/api/history").status_code == 200
    with first_guest.session_transaction() as browser_session:
        first_guest_id = browser_session["guest_id"]
    with second_guest.session_transaction() as browser_session:
        second_guest_id = browser_session["guest_id"]
    assert first_guest_id != second_guest_id

    insert_prediction(
        filename="guest.jpg",
        label="FreshApple",
        condition="Fresh",
        confidence=0.9,
        quality_score=90,
        quality_level="Excellent",
        shelf_min=3,
        shelf_max=7,
        waste_risk="Low",
        waste_risk_score=0,
        recommendation="Store under recommended conditions.",
        image_path="guest.jpg",
        guest_id=first_guest_id,
    )

    assert len(first_guest.get("/api/history").get_json()["predictions"]) == 1
    assert second_guest.get("/api/history").get_json()["predictions"] == []


def test_guest_can_download_own_scan_pdf_and_other_guest_cannot(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "scan-report-test.db")
    init_db()
    owner = app.test_client()
    other_guest = app.test_client()
    owner.get("/api/history")
    other_guest.get("/api/history")
    with owner.session_transaction() as browser_session:
        owner_guest_id = browser_session["guest_id"]

    prediction_id = insert_prediction(
        filename="mango.jpg",
        label="FreshOrange",
        condition="Fresh",
        confidence=0.756,
        quality_score=75.6,
        quality_level="Good",
        shelf_min=2,
        shelf_max=7,
        waste_risk="Medium",
        waste_risk_score=0.244,
        recommendation="Use soon.",
        image_path="mango.jpg",
        guest_id=owner_guest_id,
    )

    response = owner.get(
        f"/api/history/{prediction_id}/report.pdf?confirmed_fruit=Mango&confirmed_condition=Fresh"
    )
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF")
    assert other_guest.get(
        f"/api/history/{prediction_id}/report.pdf?confirmed_fruit=Mango&confirmed_condition=Fresh"
    ).status_code == 404


def test_waste_risk_score_matches_medium_category():
    detection = process_detections([
        {"label": "FreshOrange", "confidence": 0.756},
    ])[0]
    assert detection["waste_risk"] == "Medium"
    assert detection["waste_risk_score"] == 0.244
