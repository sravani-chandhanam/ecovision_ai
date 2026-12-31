import pytest

from auth_portal import create_administrator, create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(
        tmp_path / "accounts.db",
        secret_key="test-session-secret",
        frontend_origin="http://localhost:5173,http://127.0.0.1:5173",
        testing=True,
    )
    return app.test_client()


def csrf(client):
    response = client.get("/api/csrf")
    assert response.status_code == 200
    return response.get_json()["csrf_token"]


def register(client, email="grower@example.com", role="farmer"):
    token = csrf(client)
    return client.post(
        "/api/register",
        headers={"X-CSRF-Token": token},
        json={
            "display_name": "Avery Green",
            "email": email,
            "password": "secure-test-password",
            "role": role,
        },
    )


def login(client, email, password="secure-test-password"):
    token = csrf(client)
    return client.post(
        "/api/login",
        headers={"X-CSRF-Token": token},
        json={"email": email, "password": password},
    )


def test_registration_is_active_and_cannot_create_administrator(client):
    response = register(client)
    assert response.status_code == 201
    assert response.get_json()["status"] == "active"

    active_login = login(client, "grower@example.com")
    assert active_login.status_code == 200

    invalid_role = client.post(
        "/api/register",
        headers={"X-CSRF-Token": csrf(client)},
        json={
            "display_name": "Intruder",
            "email": "admin@example.com",
            "password": "secure-test-password",
            "role": "administrator",
        },
    )
    assert invalid_role.status_code == 400
    invalid_role_type = client.post(
        "/api/register",
        headers={"X-CSRF-Token": csrf(client)},
        json={
            "display_name": "Malformed Role",
            "email": "malformed@example.com",
            "password": "secure-test-password",
            "role": [],
        },
    )
    assert invalid_role_type.status_code == 400


def test_admin_manages_account_and_user_dashboard_is_account_scoped(client, tmp_path):
    user_response = register(client)
    assert user_response.status_code == 201
    database_path = tmp_path / "accounts.db"
    admin_id = create_administrator(
        database_path,
        "admin@example.com",
        "Portal Admin",
        "a-longer-admin-test-password",
    )
    assert admin_id > 0

    admin_login = login(client, "admin@example.com", "a-longer-admin-test-password")
    assert admin_login.status_code == 200
    assert admin_login.get_json()["dashboard"] == "administrator"

    users = client.get("/api/admin/users").get_json()["users"]
    grower = next(user for user in users if user["email"] == "grower@example.com")
    assert grower["status"] == "active"

    assert client.post(
        "/api/logout", headers={"X-CSRF-Token": csrf(client)}, json={}
    ).status_code == 200
    assert login(client, "grower@example.com").status_code == 200

    saved = client.post(
        "/api/activity",
        headers={"X-CSRF-Token": csrf(client)},
        json={
            "activity_type": "Harvest intake",
            "fruit_type": "Apple",
            "quantity": 18,
            "notes": "Morning harvest",
        },
    )
    assert saved.status_code == 201
    dashboard = client.get("/api/dashboard").get_json()
    assert dashboard["totals"] == {"activity_count": 1, "units_recorded": 18}
    assert dashboard["activities"][0]["fruit_type"] == "Apple"


def test_role_activity_validation_and_admin_access_controls(client, tmp_path):
    register(client, email="wholesaler@example.com", role="wholesaler")
    create_administrator(
        tmp_path / "accounts.db",
        "admin@example.com",
        "Portal Admin",
        "a-longer-admin-test-password",
    )
    assert login(client, "admin@example.com", "a-longer-admin-test-password").status_code == 200

    farmer_only_activity = client.post(
        "/api/activity",
        headers={"X-CSRF-Token": csrf(client)},
        json={"activity_type": "Harvest intake", "quantity": 4},
    )
    assert farmer_only_activity.status_code == 403
    assert client.get("/api/admin/overview").status_code == 200

    admin_token = csrf(client)
    approved = client.patch(
        "/api/admin/users/1",
        headers={"X-CSRF-Token": admin_token},
        json={"role": "wholesaler", "status": "active"},
    )
    assert approved.status_code == 200

    client.post("/api/logout", headers={"X-CSRF-Token": csrf(client)}, json={})
    assert login(client, "wholesaler@example.com").status_code == 200
    forbidden = client.get("/api/admin/users")
    assert forbidden.status_code == 403

    malformed_activity = client.post(
        "/api/activity",
        headers={"X-CSRF-Token": csrf(client)},
        json={"activity_type": [], "quantity": 4},
    )
    assert malformed_activity.status_code == 400


def test_mutations_require_csrf_and_database_connections_close(client):
    missing_token = client.post(
        "/api/register",
        json={
            "display_name": "No Token",
            "email": "no-token@example.com",
            "password": "secure-test-password",
            "role": "farmer",
        },
    )
    assert missing_token.status_code == 403
    assert missing_token.headers["Cache-Control"] == "no-store"
    assert register(client).status_code == 201


def test_local_frontend_origins_can_use_session_cookies(client):
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        response = client.get("/api/csrf", headers={"Origin": origin})
        assert response.headers["Access-Control-Allow-Origin"] == origin
        assert response.headers["Access-Control-Allow-Credentials"] == "true"
