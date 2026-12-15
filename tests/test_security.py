import os
import stat

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.files import sanitize_filename
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return load_settings(
        {
            "DATA_DIR": str(tmp_path / "data"),
            "STORAGE_DIR": str(tmp_path / "files"),
            "DEFAULT_EXPIRE_SECONDS": "0",
        }
    )


@pytest.fixture
def client(settings):
    app = create_app(settings)
    with TestClient(app) as c:
        c.get("/api/auth/csrf")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        yield c


def test_csrf_enforced(settings):
    with TestClient(create_app(settings)) as c:
        r = c.post("/api/auth/register", json={"username": "alice", "password": "Abcdefgh12"})
        assert r.status_code == 403
        assert r.json()["detail"] == "csrf failed"
        c.get("/api/auth/csrf")
        r = c.post(
            "/api/auth/register",
            json={"username": "alice", "password": "Abcdefgh12"},
            headers={"X-CSRF-Token": "wrong"},
        )
        assert r.status_code == 403
        r = c.post(
            "/api/auth/register",
            json={"username": "alice", "password": "Abcdefgh12"},
            headers={"X-CSRF-Token": c.cookies["csrf_token"]},
        )
        assert r.status_code == 201


def test_csrf_cookie_set_on_index(settings):
    with TestClient(create_app(settings)) as c:
        r = c.get("/")
        assert r.status_code == 200
        assert "csrf_token" in c.cookies
        assert "csrf_token=" in r.headers.get("set-cookie", "")


@pytest.mark.parametrize(
    "method,path,kwargs",
    [
        ("POST", "/api/auth/register", {"json": {"username": "bob", "password": "Abcdefgh12"}}),
        ("POST", "/api/auth/login", {"json": {"username": "bob", "password": "Abcdefgh12"}}),
        ("POST", "/api/auth/logout", {}),
        ("POST", "/api/files", {}),
        ("PATCH", "/api/files/does-not-exist", {"json": {"folder_id": None}}),
        ("DELETE", "/api/files/does-not-exist", {}),
        ("POST", "/api/folders", {"json": {"name": "x"}}),
        ("DELETE", "/api/folders/does-not-exist", {}),
        ("POST", "/api/files/does-not-exist/shares", {"json": {}}),
        ("DELETE", "/api/shares/does-not-exist", {}),
    ],
)
def test_csrf_blocks_all_mutating_api_endpoints(settings, method, path, kwargs):
    with TestClient(create_app(settings)) as c:
        c.get("/")
        cookie = c.cookies["csrf_token"]
        assert cookie
        c.headers["X-CSRF-Token"] = cookie
        assert c.post(
            "/api/auth/register", json={"username": "alice", "password": "Abcdefgh12"}
        ).status_code == 201
        session = c.cookies["session"]
    with TestClient(create_app(settings), cookies={"session": session}) as raw:
        raw.get("/")
        r = raw.request(method, path, **kwargs)
        assert r.status_code == 403
        assert r.json() == {"detail": "csrf failed"}


def test_security_headers(client):
    for path in ("/healthz", "/", "/api/auth/me"):
        r = client.get(path)
        assert "default-src 'self'" in r.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert "camera=()" in r.headers["permissions-policy"]


def test_cookie_secure_flag(tmp_path):
    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "COOKIE_SECURE": "true",
        }
    )
    with TestClient(create_app(settings), base_url="https://testserver") as c:
        c.get("/api/auth/csrf")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        r = c.post("/api/auth/register", json={"username": "alice", "password": "Abcdefgh12"})
        assert r.status_code == 201
        assert "secure" in r.headers["set-cookie"].lower()


def test_login_rotates_session(settings, client):
    r = client.post("/api/auth/register", json={"username": "alice", "password": "Abcdefgh12"})
    assert r.status_code == 201
    old_session = client.cookies["session"]
    r = client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    assert r.status_code == 200
    new_session = client.cookies["session"]
    assert new_session != old_session
    with TestClient(create_app(settings), cookies={"session": old_session}) as old_client:
        assert old_client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("password", ["Abcdefgh1", "abcdefghij", "1234567890", "short"])
def test_password_policy_rejects(client, password):
    r = client.post("/api/auth/register", json={"username": "alice", "password": password})
    assert r.status_code == 422


def test_password_policy_accepts(client):
    r = client.post("/api/auth/register", json={"username": "alice", "password": "Abcdefgh12"})
    assert r.status_code == 201


def test_sanitize_filename():
    assert sanitize_filename("../dir/a\x00b\r\n\tc .txt") == "abc .txt"
    assert sanitize_filename("..") == "unnamed"
    assert sanitize_filename("") == "unnamed"
    long_name = "x" * 296 + ".txt"
    cleaned = sanitize_filename(long_name)
    assert len(cleaned) == 200
    assert cleaned.endswith(".txt")


def test_upload_truncates_long_filename(client):
    client.post("/api/auth/register", json={"username": "alice", "password": "Abcdefgh12"})
    r = client.post(
        "/api/files", files={"file": ("y" * 250 + ".txt", b"data", "text/plain")}
    )
    assert r.status_code == 201
    name = r.json()["original_name"]
    assert len(name) == 200
    assert name.endswith(".txt")


def test_storage_permissions(settings, client):
    client.post("/api/auth/register", json={"username": "alice", "password": "Abcdefgh12"})
    r = client.post("/api/files", files={"file": ("a.txt", b"data", "text/plain")})
    assert r.status_code == 201
    assert stat.S_IMODE(settings.data_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(settings.storage_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE((settings.data_dir / "file-x.db").stat().st_mode) == 0o600
    stored = list(settings.storage_dir.iterdir())
    assert len(stored) == 1
    assert stat.S_IMODE(stored[0].stat().st_mode) == 0o600
