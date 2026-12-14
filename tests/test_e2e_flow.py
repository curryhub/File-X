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

    conn = sqlite3.connect(settings.data_dir / "fileops.db")
    conn.execute("UPDATE files SET expires_at=? WHERE id=?", (utcnow() - 1, f["id"]))
    conn.commit()
    conn.close()

    assert client.get("/api/files").json() == []
    result = cleanup_once(settings)
    assert result["files"] == 1
    assert list(settings.storage_dir.iterdir()) == []
    assert client.get(f"/api/files/{f['id']}/download").status_code == 404
