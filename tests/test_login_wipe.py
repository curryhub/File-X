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


def wrong_login(client, username="alice"):
    return client.post("/api/auth/login", json={"username": username, "password": "Wrongpass99"})


def good_login(client, username="alice", password="Abcdefgh12"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_wipe_triggers_at_threshold(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        f = upload(client)
        share = client.post(f"/api/files/{f['id']}/shares", json={}).json()
        old_session = client.cookies["session"]
        register(client, "bob")
        bob_file = upload(client, "bob.txt", b"bob")
        client.post("/api/auth/logout")

        replies = [wrong_login(client) for _ in range(4)]
        assert all(r.status_code == 401 for r in replies)
        bodies = {r.text for r in replies}
        assert len(bodies) == 1
        assert good_login(client).status_code == 200
        assert len(client.get("/api/files").json()) == 1
        client.post("/api/auth/logout")

        for _ in range(4):
            assert wrong_login(client).status_code == 401
        wipe = wrong_login(client)
        assert wipe.status_code == 401
        assert wipe.json() == {"detail": "invalid credentials"}

        assert good_login(client).status_code == 200
        assert client.get("/api/files").json() == []
        assert client.get(f"/s/{share['token']}/download").status_code == 410
        assert len(list(settings.storage_dir.iterdir())) == 1

        with TestClient(create_app(settings), cookies={"session": old_session}) as old:
            assert old.get("/api/auth/me").status_code == 401

        client.post("/api/auth/logout")
        assert good_login(client, "bob").status_code == 200
        assert len(client.get("/api/files").json()) == 1
        assert client.get("/api/files").json()[0]["id"] == bob_file["id"]


def test_successful_login_resets_counter(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        upload(client)
        client.post("/api/auth/logout")
        for _ in range(4):
            wrong_login(client)
        assert good_login(client).status_code == 200
        client.post("/api/auth/logout")
        for _ in range(4):
            wrong_login(client)
        assert good_login(client).status_code == 200
        assert len(client.get("/api/files").json()) == 1


def test_limit_zero_disables_wipe(tmp_path):
    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "MAX_LOGIN_FAILURES": "0",
        }
    )
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        upload(client)
        client.post("/api/auth/logout")
        for _ in range(8):
            assert wrong_login(client).status_code == 401
        assert good_login(client).status_code == 200
        assert len(client.get("/api/files").json()) == 1


def test_unknown_user_failures_do_not_affect_others(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        upload(client)
        client.post("/api/auth/logout")
        for _ in range(10):
            r = wrong_login(client, "ghost")
            assert r.status_code == 401
            assert r.json() == {"detail": "invalid credentials"}
        assert good_login(client).status_code == 200
        assert len(client.get("/api/files").json()) == 1


def test_custom_threshold(tmp_path):
    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "MAX_LOGIN_FAILURES": "2",
        }
    )
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        upload(client)
        client.post("/api/auth/logout")
        assert wrong_login(client).status_code == 401
        assert good_login(client).status_code == 200
        assert len(client.get("/api/files").json()) == 1
        client.post("/api/auth/logout")
        assert wrong_login(client).status_code == 401
        assert wrong_login(client).status_code == 401
        assert good_login(client).status_code == 200
        assert client.get("/api/files").json() == []


def test_wipe_clears_folders(settings):
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        folder = client.post("/api/folders", json={"name": "docs"}).json()
        r = client.post(
            "/api/files",
            files={"file": ("a.txt", b"x", "text/plain")},
            data={"folder_id": folder["id"]},
        )
        assert r.status_code == 201
        client.post("/api/auth/logout")
        for _ in range(5):
            wrong_login(client)
        assert good_login(client).status_code == 200
        assert client.get("/api/folders").json() == []
        assert list(settings.storage_dir.iterdir()) == []
