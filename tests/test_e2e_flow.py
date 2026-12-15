import sqlite3

from app.cleanup import cleanup_once
from app.db import utcnow


def test_full_flow(client, settings):
    r = client.post("/api/auth/register", json={"username": "e2e", "password": "password123"})
    assert r.status_code == 201

    r = client.post(
        "/api/files",
        files={"file": ("report.txt", b"e2e content", "text/plain")},
        data={"expires_in_seconds": "60"},
    )
    assert r.status_code == 201
    f = r.json()
    assert f["expires_at"] is not None

    listed = client.get("/api/files").json()
    assert [x["id"] for x in listed] == [f["id"]]

    r = client.post(f"/api/files/{f['id']}/shares", json={"max_downloads": 1})
    assert r.status_code == 201
    share = r.json()

    client.post("/api/auth/logout")
    assert client.get(f"/s/{share['token']}").status_code == 200
    d = client.get(f"/s/{share['token']}/download")
    assert d.status_code == 200
    assert d.content == b"e2e content"
    second = client.get(f"/s/{share['token']}/download")
    assert second.status_code == 410
    assert second.json()["detail"] == "exhausted"

    client.post("/api/auth/login", json={"username": "e2e", "password": "password123"})
    assert client.delete(f"/api/files/{f['id']}").status_code == 204
    gone = client.get(f"/s/{share['token']}/download")
    assert gone.status_code == 410
    assert gone.json()["detail"] == "not_found"
    assert client.get(f"/s/{share['token']}").status_code == 410
    assert client.get("/api/files").json() == []


def test_expiry_cleanup_e2e(client, settings):
    r = client.post("/api/auth/register", json={"username": "e2e2", "password": "password123"})
    assert r.status_code == 201
    r = client.post(
        "/api/files",
        files={"file": ("temp.txt", b"temp", "text/plain")},
        data={"expires_in_seconds": "60"},
    )
    assert r.status_code == 201
    f = r.json()

    conn = sqlite3.connect(settings.data_dir / "file-x.db")
    conn.execute("UPDATE files SET expires_at=? WHERE id=?", (utcnow() - 1, f["id"]))
    conn.commit()
    conn.close()

    assert client.get("/api/files").json() == []
    result = cleanup_once(settings)
    assert result["files"] == 1
    assert list(settings.storage_dir.iterdir()) == []
    assert client.get(f"/api/files/{f['id']}/download").status_code == 404


def test_folder_flow_e2e(client):
    r = client.post("/api/auth/register", json={"username": "foldere2e", "password": "Abcdefgh12"})
    assert r.status_code == 201
    folder = client.post("/api/folders", json={"name": "docs"}).json()
    sub = client.post("/api/folders", json={"name": "2026", "parent_id": folder["id"]}).json()

    f = client.post(
        "/api/files",
        files={"file": ("in-sub.txt", b"folder content", "text/plain")},
        data={"folder_id": sub["id"]},
    )
    assert f.status_code == 201
    file_id = f.json()["id"]
    assert client.get("/api/files").json() == []
    folder_detail = client.get(f"/api/folders/{folder['id']}").json()
    assert [c["id"] for c in folder_detail["folders"]] == [sub["id"]]
    assert [x["id"] for x in client.get("/api/files", params={"folder_id": sub["id"]}).json()] == [file_id]

    moved = client.patch(f"/api/files/{file_id}", json={"folder_id": folder["id"]})
    assert moved.status_code == 200
    share = client.post(f"/api/files/{file_id}/shares", json={}).json()
    client.post("/api/auth/logout")
    assert client.get(f"/s/{share['token']}/download").content == b"folder content"

    client.post("/api/auth/login", json={"username": "foldere2e", "password": "Abcdefgh12"})
    assert client.delete(f"/api/folders/{folder['id']}").status_code == 204
    assert client.get("/api/files").json() == []
    assert client.get(f"/s/{share['token']}/download").status_code == 410


def test_login_wipe_e2e(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import load_settings
    from app.main import create_app

    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "MAX_LOGIN_FAILURES": "3",
        }
    )
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        assert client.post(
            "/api/auth/register", json={"username": "wipe", "password": "Abcdefgh12"}
        ).status_code == 201
        folder = client.post("/api/folders", json={"name": "docs"}).json()
        assert client.post(
            "/api/files",
            files={"file": ("a.txt", b"data", "text/plain")},
            data={"folder_id": folder["id"]},
        ).status_code == 201
        client.post("/api/auth/logout")
        for _ in range(3):
            r = client.post("/api/auth/login", json={"username": "wipe", "password": "Wrongpass99"})
            assert r.status_code == 401
        assert client.post(
            "/api/auth/login", json={"username": "wipe", "password": "Abcdefgh12"}
        ).status_code == 200
        assert client.get("/api/files").json() == []
        assert client.get("/api/folders").json() == []
        assert list(settings.storage_dir.iterdir()) == []
