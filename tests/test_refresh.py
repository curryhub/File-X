import sqlite3

from fastapi.testclient import TestClient

from app.cleanup import cleanup_once
from app.config import load_settings
from app.db import utcnow
from app.main import create_app


def register(client, username="alice", password="Abcdefgh12"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def db(settings):
    conn = sqlite3.connect(settings.data_dir / "file-x.db")
    conn.row_factory = sqlite3.Row
    return conn


def test_register_issues_access_and_refresh_tokens(client, settings):
    register(client)
    assert "session" in client.cookies
    assert "refresh_token" in client.cookies
    conn = db(settings)
    now = utcnow()
    session = conn.execute("SELECT expires_at FROM sessions").fetchone()
    refresh = conn.execute("SELECT expires_at FROM refresh_tokens").fetchone()
    conn.close()
    assert 1780 <= session["expires_at"] - now <= 1810
    assert 30 * 86400 - 60 <= refresh["expires_at"] - now <= 30 * 86400 + 60


def test_expired_access_token_refreshes_without_relogin(client, settings):
    register(client)
    old_refresh = client.cookies["refresh_token"]
    conn = db(settings)
    conn.execute("UPDATE sessions SET expires_at = ?", (utcnow() - 1,))
    conn.commit()
    conn.close()
    assert client.get("/api/auth/me").status_code == 401

    r = client.post("/api/auth/refresh")
    assert r.status_code == 200
    assert r.json()["username"] == "alice"
    assert client.cookies["refresh_token"] != old_refresh
    assert client.get("/api/auth/me").status_code == 200

    with TestClient(create_app(settings), cookies={"refresh_token": old_refresh}) as reused:
        reused.get("/")
        reused.headers["X-CSRF-Token"] = reused.cookies["csrf_token"]
        assert reused.post("/api/auth/refresh").status_code == 401


def test_refresh_token_expired(client, settings):
    register(client)
    conn = db(settings)
    conn.execute("UPDATE refresh_tokens SET expires_at = ?", (utcnow() - 1,))
    conn.commit()
    conn.close()
    assert client.post("/api/auth/refresh").status_code == 401


def test_logout_revokes_access_and_refresh(client, settings):
    register(client)
    old_session = client.cookies["session"]
    old_refresh = client.cookies["refresh_token"]
    assert client.post("/api/auth/logout").status_code == 204
    with TestClient(create_app(settings), cookies={"session": old_session}) as c:
        assert c.get("/api/auth/me").status_code == 401
    with TestClient(create_app(settings), cookies={"refresh_token": old_refresh}) as c:
        c.get("/")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        assert c.post("/api/auth/refresh").status_code == 401


def test_refresh_requires_csrf(settings):
    with TestClient(create_app(settings)) as c:
        c.get("/")
        r = c.post("/api/auth/refresh")
        assert r.status_code == 403


def test_change_password_rotates_and_revokes_refresh_tokens(client, settings):
    register(client)
    old_refresh = client.cookies["refresh_token"]
    r = client.post(
        "/api/auth/change-password",
        json={"current_password": "Abcdefgh12", "new_password": "Newpass1234"},
    )
    assert r.status_code == 200
    assert client.cookies["refresh_token"] != old_refresh
    with TestClient(create_app(settings), cookies={"refresh_token": old_refresh}) as c:
        c.get("/")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        assert c.post("/api/auth/refresh").status_code == 401


def test_login_wipe_clears_refresh_tokens(client, settings):
    register(client)
    old_refresh = client.cookies["refresh_token"]
    client.post("/api/auth/logout")
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass99"})
    with TestClient(create_app(settings), cookies={"refresh_token": old_refresh}) as c:
        c.get("/")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        assert c.post("/api/auth/refresh").status_code == 401


def test_cleanup_removes_expired_refresh_tokens(client, settings):
    register(client)
    conn = db(settings)
    conn.execute("UPDATE refresh_tokens SET expires_at = ?", (utcnow() - 10,))
    conn.commit()
    conn.close()
    cleanup_once(settings)
    conn = db(settings)
    assert conn.execute("SELECT COUNT(*) FROM refresh_tokens").fetchone()[0] == 0
    conn.close()


def test_config_refresh_defaults(tmp_path):
    s = load_settings({"DATA_DIR": str(tmp_path / "d")})
    assert s.session_expire_seconds == 1800
    assert s.refresh_token_expire_seconds == 30 * 86400
