import sqlite3

from app.db import utcnow


def register(client, username="alice", password="password123"):
    return client.post("/api/auth/register", json={"username": username, "password": password})


def test_register_and_me(client):
    r = register(client)
    assert r.status_code == 201
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == {"username": "alice", "is_admin": True}


def test_duplicate_register(client):
    assert register(client).status_code == 201
    r = register(client)
    assert r.status_code == 409


def test_login_wrong_password(client):
    register(client)
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"username": "alice", "password": "wrongpass1"})
    assert r.status_code == 401


def test_login_success(client):
    register(client)
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"username": "alice", "password": "password123"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_logout(client):
    register(client)
    r = client.post("/api/auth/logout")
    assert r.status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_unknown_user_same_as_wrong_password(client):
    register(client)
    client.post("/api/auth/logout")
    wrong = client.post("/api/auth/login", json={"username": "alice", "password": "wrongpass1"})
    unknown = client.post("/api/auth/login", json={"username": "nobody", "password": "password123"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


def test_invalid_username(client):
    for name in ("ab", "a b", "x" * 65):
        r = client.post("/api/auth/register", json={"username": name, "password": "password123"})
        assert r.status_code == 422, name


def test_short_password(client):
    r = client.post("/api/auth/register", json={"username": "alice", "password": "short"})
    assert r.status_code == 422


def test_expired_session(client, settings):
    register(client)
    conn = sqlite3.connect(settings.data_dir / "file-x.db")
    conn.execute("UPDATE sessions SET expires_at=?", (utcnow() - 1,))
    conn.commit()
    conn.close()
    assert client.get("/api/auth/me").status_code == 401
