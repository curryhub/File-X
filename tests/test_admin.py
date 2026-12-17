import sqlite3

from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app


def register(client, username="alice", password="Abcdefgh12"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def upload(client, name="a.txt", content=b"data"):
    r = client.post("/api/files", files={"file": (name, content, "text/plain")})
    assert r.status_code == 201
    return r.json()


def test_first_user_is_admin_second_is_not(client):
    register(client, "alice")
    me = client.get("/api/auth/me").json()
    assert me == {"username": "alice", "is_admin": True}
    client.post("/api/auth/logout")
    register(client, "bob")
    assert client.get("/api/auth/me").json() == {"username": "bob", "is_admin": False}
    assert client.get("/api/admin/users").status_code == 403
    assert client.delete("/api/admin/users/missing").status_code == 403
    client.post("/api/auth/logout")
    register(client, "carol")
    assert client.get("/api/auth/me").json() == {"username": "carol", "is_admin": False}


def test_admin_endpoints_require_admin_and_auth(settings):
    with TestClient(create_app(settings)) as anon:
        anon.get("/")
        anon.headers["X-CSRF-Token"] = anon.cookies["csrf_token"]
        assert anon.get("/api/admin/users").status_code == 401
        assert anon.delete("/api/admin/users/missing").status_code == 401
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        assert client.get("/api/admin/users").status_code == 200


def test_admin_lists_users_with_counts(client):
    register(client, "alice")
    upload(client, "root.txt", b"12345")
    folder = client.post("/api/folders", json={"name": "docs"}).json()
    upload(client, "in-folder.txt", b"12345678")
    client.post("/api/auth/logout")
    register(client, "bob")
    upload(client, "bob.txt", b"123")
    client.post("/api/auth/logout")
    register(client, "admin2")

    r = client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    assert r.status_code == 200
    users = client.get("/api/admin/users").json()
    by_name = {u["username"]: u for u in users}
    assert set(by_name) == {"alice", "bob", "admin2"}
    assert by_name["alice"]["is_admin"] is True
    assert by_name["alice"]["file_count"] == 2
    assert by_name["alice"]["folder_count"] == 1
    assert by_name["alice"]["storage_bytes"] == 13
    assert by_name["bob"]["is_admin"] is False
    assert by_name["bob"]["file_count"] == 1
    assert by_name["bob"]["storage_bytes"] == 3
    assert by_name["admin2"]["storage_bytes"] == 0
    assert folder["id"]


def test_removed_admin_features_return_404(client):
    register(client, "alice")
    upload(client, "a.txt")
    users = client.get("/api/admin/users").json()
    assert client.get("/api/admin/files").status_code == 404
    assert client.patch(f"/api/admin/users/{users[0]['id']}", json={"is_admin": False}).status_code == 422
    assert client.delete("/api/admin/files/missing").status_code == 404


def test_admin_deletes_user_and_all_data(client, settings):
    register(client, "alice")
    client.post("/api/auth/logout")
    register(client, "bob")
    folder = client.post("/api/folders", json={"name": "docs"}).json()
    f1 = client.post(
        "/api/files",
        files={"file": ("a.txt", b"a", "text/plain")},
        data={"folder_id": folder["id"]},
    ).json()
    f2 = upload(client, "b.txt", b"b")
    share = client.post(f"/api/files/{f2['id']}/shares", json={}).json()
    bob_session = client.cookies["session"]
    bob_refresh = client.cookies["refresh_token"]

    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    users = client.get("/api/admin/users").json()
    bob = next(u for u in users if u["username"] == "bob")
    alice = next(u for u in users if u["username"] == "alice")
    assert client.delete(f"/api/admin/users/{alice['id']}").status_code == 400

    r = client.delete(f"/api/admin/users/{bob['id']}")
    assert r.status_code == 204
    assert [u["username"] for u in client.get("/api/admin/users").json()] == ["alice"]
    assert list(settings.storage_dir.iterdir()) == []
    assert client.get(f"/s/{share['token']}/download").status_code == 410

    with TestClient(create_app(settings), cookies={"session": bob_session}) as c:
        assert c.get("/api/auth/me").status_code == 401
    with TestClient(create_app(settings), cookies={"refresh_token": bob_refresh}) as c:
        c.get("/")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        assert c.post("/api/auth/refresh").status_code == 401


def test_migration_adds_is_admin_column(tmp_path):
    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "REQUIRE_ACTIVATION_CODE": "false",
        }
    )
    conn = sqlite3.connect(settings.data_dir / "file-x.db")
    conn.executescript(
        """
        CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL, created_at INTEGER NOT NULL);
        INSERT INTO users VALUES ('u1', 'old', 'x', 1);
        """
    )
    conn.commit()
    conn.close()
    with TestClient(create_app(settings)) as client:
        conn = sqlite3.connect(settings.data_dir / "file-x.db")
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
        assert "is_admin" in cols
        row = conn.execute("SELECT is_admin FROM users WHERE id='u1'").fetchone()
        assert row[0] == 1
        conn.close()
        client.get("/")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        assert client.post(
            "/api/auth/register", json={"username": "newbie", "password": "Abcdefgh12"}
        ).status_code == 201
        assert client.get("/api/auth/me").json()["is_admin"] is False


def test_admin_impersonate_user_and_stop(client):
    register(client, "alice")
    upload(client, "alice.txt", b"alice")
    client.post("/api/auth/logout")
    register(client, "bob")
    upload(client, "bob.txt", b"bobdata")
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}).status_code == 200
    users = client.get("/api/admin/users").json()
    by_name = {u["username"]: u for u in users}
    bob = by_name["bob"]
    alice = by_name["alice"]
    assert client.post(f"/api/admin/users/{alice['id']}/impersonate").status_code == 400
    assert client.post("/api/admin/users/missing/impersonate").status_code == 404
    r = client.post(f"/api/admin/users/{bob['id']}/impersonate")
    assert r.status_code == 200
    assert r.json() == {"username": "bob", "impersonated": True, "impersonator": "alice"}
    assert client.get("/api/auth/me").json() == {
        "username": "bob",
        "is_admin": False,
        "impersonated": True,
        "impersonator": "alice",
    }
    assert [f["original_name"] for f in client.get("/api/files").json()] == ["bob.txt"]
    assert client.get("/api/admin/users").status_code == 403
    assert client.post(f"/api/admin/users/{bob['id']}/impersonate").status_code == 403
    assert client.post("/api/auth/refresh").status_code == 200
    me = client.get("/api/auth/me").json()
    assert me["username"] == "bob" and me["impersonated"] is True
    r = client.post("/api/auth/stop-impersonating")
    assert r.status_code == 200
    assert r.json() == {"username": "alice"}
    assert client.get("/api/auth/me").json() == {"username": "alice", "is_admin": True}
    assert client.get("/api/admin/users").status_code == 200
    assert client.post("/api/auth/stop-impersonating").status_code == 400
    logs = client.get("/api/admin/audit-logs").json()
    assert any(l["action"] == "admin_impersonate" and l["target"] == "bob" for l in logs)
    assert any(l["action"] == "admin_stop_impersonate" and l["target"] == "bob" for l in logs)
    assert client.patch(f"/api/admin/users/{bob['id']}", json={"disabled": True}).status_code == 200
    assert client.post(f"/api/admin/users/{bob['id']}/impersonate").status_code == 400


def test_non_admin_cannot_impersonate(client):
    register(client, "alice")
    client.post("/api/auth/logout")
    register(client, "bob")
    users = None
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    users = {u["username"]: u for u in client.get("/api/admin/users").json()}
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "bob", "password": "Abcdefgh12"})
    assert client.post(f"/api/admin/users/{users['alice']['id']}/impersonate").status_code == 403
    assert users["bob"]
    assert client.post("/api/auth/stop-impersonating").status_code == 400
