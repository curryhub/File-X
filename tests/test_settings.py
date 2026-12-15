from fastapi.testclient import TestClient

from app.config import load_settings
from app.db import connect, init_db, utcnow
from app.main import create_app


def register(client, username="alice", password="Abcdefgh12"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def upload(client, name="a.txt", content=b"data"):
    r = client.post("/api/files", files={"file": (name, content, "text/plain")})
    assert r.status_code == 201
    return r.json()


def test_settings_defaults_and_toggle(client):
    register(client)
    r = client.get("/api/settings")
    assert r.status_code == 200
    assert r.json() == {"wipe_on_failure": True, "max_login_failures": 5}

    r = client.patch("/api/settings", json={"wipe_on_failure": False})
    assert r.status_code == 200
    assert r.json()["wipe_on_failure"] is False
    assert client.get("/api/settings").json()["wipe_on_failure"] is False

    r = client.patch("/api/settings", json={"wipe_on_failure": True})
    assert r.status_code == 200
    assert client.get("/api/settings").json()["wipe_on_failure"] is True


def test_settings_validation_and_auth(client):
    assert client.get("/api/settings").status_code == 401
    register(client)
    assert client.patch("/api/settings", json={"wipe_on_failure": "maybe"}).status_code == 422
    assert client.patch("/api/settings", json={}).status_code == 422


def test_disabling_wipe_blocks_data_wipe(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        upload(client)
        assert client.patch("/api/settings", json={"wipe_on_failure": False}).status_code == 200
        client.post("/api/auth/logout")
        for _ in range(5):
            r = client.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass99"})
            assert r.status_code == 401
        assert client.post(
            "/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}
        ).status_code == 200
        assert len(client.get("/api/files").json()) == 1


def test_reenabling_wipe_works_again(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        upload(client)
        assert client.patch("/api/settings", json={"wipe_on_failure": False}).status_code == 200
        assert client.patch("/api/settings", json={"wipe_on_failure": True}).status_code == 200
        client.post("/api/auth/logout")
        for _ in range(5):
            client.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass99"})
        assert client.post(
            "/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}
        ).status_code == 200
        assert client.get("/api/files").json() == []


def test_change_password_requires_login(client):
    assert client.post(
        "/api/auth/change-password",
        json={"current_password": "Abcdefgh12", "new_password": "Newpass1234"},
    ).status_code == 401


def test_change_password_flow(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        old_session = client.cookies["session"]

        bad = client.post(
            "/api/auth/change-password",
            json={"current_password": "Wrongpass99", "new_password": "Newpass1234"},
        )
        assert bad.status_code == 400
        assert bad.json()["detail"] == "invalid current password"

        weak = client.post(
            "/api/auth/change-password",
            json={"current_password": "Abcdefgh12", "new_password": "short"},
        )
        assert weak.status_code == 422

        ok = client.post(
            "/api/auth/change-password",
            json={"current_password": "Abcdefgh12", "new_password": "Newpass1234"},
        )
        assert ok.status_code == 200
        assert client.get("/api/auth/me").status_code == 200
        assert client.cookies["session"] != old_session

        with TestClient(create_app(settings), cookies={"session": old_session}) as old:
            assert old.get("/api/auth/me").status_code == 401

        client.post("/api/auth/logout")
        assert client.post(
            "/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}
        ).status_code == 401
        assert client.post(
            "/api/auth/login", json={"username": "alice", "password": "Newpass1234"}
        ).status_code == 200


def test_change_password_resets_login_failures(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        upload(client)
        client.post("/api/auth/logout")
        for _ in range(4):
            client.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass99"})
        assert client.post(
            "/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}
        ).status_code == 200
        assert client.post(
            "/api/auth/change-password",
            json={"current_password": "Abcdefgh12", "new_password": "Newpass1234"},
        ).status_code == 200
        conn = connect(settings.data_dir / "file-x.db")
        count = conn.execute(
            "SELECT COUNT(*) FROM login_failures WHERE username = ?", ("alice",)
        ).fetchone()[0]
        conn.close()
        assert count == 0
        assert len(client.get("/api/files").json()) == 1


def test_users_table_migration_adds_wipe_column(tmp_path):
    settings = load_settings({"DATA_DIR": str(tmp_path / "d"), "STORAGE_DIR": str(tmp_path / "f")})
    conn = connect(settings.data_dir / "file-x.db")
    conn.executescript(
        """
        CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL, created_at INTEGER NOT NULL);
        INSERT INTO users VALUES ('u1', 'alice', 'x', 1);
        """
    )
    conn.commit()
    init_db(conn)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    assert "wipe_on_failure" in cols
    row = conn.execute("SELECT wipe_on_failure FROM users WHERE id='u1'").fetchone()
    assert row["wipe_on_failure"] == 1
    conn.close()


def test_reenabling_wipe_clears_all_users_files(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client, "alice")
        upload(client, "alice.txt", b"alice")
        register(client, "bob")
        upload(client, "bob.txt", b"bob")
        client.post("/api/auth/logout")
        for _ in range(5):
            client.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass99"})
        assert list(settings.storage_dir.iterdir()) == []
        assert client.post(
            "/api/auth/login", json={"username": "bob", "password": "Abcdefgh12"}
        ).status_code == 200
        assert client.get("/api/files").json() == []


def test_change_username_flow(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        r = client.post("/api/auth/change-username", json={"username": "alice_new"})
        assert r.status_code == 200
        assert r.json() == {"username": "alice_new"}
        assert client.get("/api/auth/me").json()["username"] == "alice_new"
        assert client.get("/api/settings").status_code == 200

        client.post("/api/auth/logout")
        assert client.post(
            "/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}
        ).status_code == 401
        assert client.post(
            "/api/auth/login", json={"username": "alice_new", "password": "Abcdefgh12"}
        ).status_code == 200


def test_change_username_validation_and_conflict(client):
    assert client.post("/api/auth/change-username", json={"username": "newname"}).status_code == 401
    register(client, "alice")
    for bad in ("ab", "a b", "x" * 65):
        assert client.post("/api/auth/change-username", json={"username": bad}).status_code == 422
    client.post("/api/auth/logout")
    register(client, "bob")
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
    assert client.post("/api/auth/change-username", json={"username": "bob"}).status_code == 409


def test_change_username_resets_login_failures(client, settings):
    register(client)
    client.post("/api/auth/logout")
    for _ in range(4):
        client.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass99"})
    assert client.post(
        "/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}
    ).status_code == 200
    assert client.post("/api/auth/change-username", json={"username": "renamed"}).status_code == 200
    conn = connect(settings.data_dir / "file-x.db")
    count = conn.execute("SELECT COUNT(*) FROM login_failures").fetchone()[0]
    conn.close()
    assert count == 0
