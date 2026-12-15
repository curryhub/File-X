import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return load_settings(
        {
            "DATA_DIR": str(tmp_path / "data"),
            "STORAGE_DIR": str(tmp_path / "files"),
        }
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        c.get("/api/auth/csrf")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        yield c


def register(client, username, password="Abcdefgh12", code=None):
    body = {"username": username, "password": password}
    if code is not None:
        body["activation_code"] = code
    return client.post("/api/auth/register", json=body)


def test_registration_info_and_first_user_needs_no_code(client):
    assert client.get("/api/auth/registration-info").json() == {"needs_activation_code": False}
    r = register(client, "alice")
    assert r.status_code == 201
    assert client.get("/api/auth/me").json() == {"username": "alice", "is_admin": True}
    client.post("/api/auth/logout")
    assert client.get("/api/auth/registration-info").json() == {"needs_activation_code": True}


def test_second_user_requires_valid_code(client):
    register(client, "alice")
    client.post("/api/auth/logout")
    missing = register(client, "bob")
    assert missing.status_code == 400
    assert missing.json()["detail"] == "activation code required"
    bad = register(client, "bob", code="nope")
    assert bad.status_code == 400
    assert bad.json()["detail"] == "invalid activation code"

    client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    gen = client.post("/api/admin/activation-codes")
    assert gen.status_code == 201
    code = gen.json()["code"]
    codes = client.get("/api/admin/activation-codes").json()
    assert codes[0]["code"] == code
    assert codes[0]["used"] is False
    client.post("/api/auth/logout")

    ok = register(client, "bob", code=code)
    assert ok.status_code == 201
    assert client.get("/api/auth/me").json()["is_admin"] is False
    client.post("/api/auth/logout")
    reuse = register(client, "carol", code=code)
    assert reuse.status_code == 400
    assert reuse.json()["detail"] == "invalid activation code"


def test_failed_registration_does_not_consume_code(client):
    register(client, "alice")
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    code = client.post("/api/admin/activation-codes").json()["code"]
    client.post("/api/auth/logout")
    assert register(client, "bob", code="missing").status_code == 400
    assert register(client, "alice", code=code).status_code == 409
    assert register(client, "dave", code=code).status_code == 201


def test_activation_code_used_by_recorded(client):
    register(client, "alice")
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    code = client.post("/api/admin/activation-codes").json()["code"]
    client.post("/api/auth/logout")
    assert register(client, "bob", code=code).status_code == 201
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    codes = client.get("/api/admin/activation-codes").json()
    assert codes[0]["used"] is True
    assert codes[0]["used_by"] == "bob"


def test_admin_can_create_account_directly(client):
    register(client, "alice")
    r = client.post(
        "/api/admin/users", json={"username": "created", "password": "Password123"}
    )
    assert r.status_code == 201
    assert r.json()["username"] == "created"
    assert r.json()["is_admin"] is False
    assert client.post(
        "/api/admin/users", json={"username": "created", "password": "Password123"}
    ).status_code == 409
    assert client.post(
        "/api/admin/users", json={"username": "weak", "password": "short"}
    ).status_code == 422
    client.post("/api/auth/logout")
    assert client.post(
        "/api/auth/login", json={"username": "created", "password": "Password123"}
    ).status_code == 200
    assert client.get("/api/auth/me").json()["is_admin"] is False
    assert client.post("/api/admin/activation-codes").status_code == 403
    assert client.get("/api/admin/activation-codes").status_code == 403
    assert client.post(
        "/api/admin/users", json={"username": "x", "password": "Password123"}
    ).status_code == 403
