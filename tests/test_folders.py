import sqlite3

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.config import load_settings
from app.db import utcnow
from app.main import create_app


def register(client, username="alice", password="Abcdefgh12"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def new_client(tmp_path):
    settings = load_settings({"DATA_DIR": str(tmp_path / "d"), "STORAGE_DIR": str(tmp_path / "f")})
    c = TestClient(create_app(settings))
    c.__enter__()
    c.get("/api/auth/csrf")
    c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
    return c, settings


def create_folder(client, name, parent_id=None):
    body = {"name": name}
    if parent_id is not None:
        body["parent_id"] = parent_id
    return client.post("/api/folders", json=body)


def upload(client, name="a.txt", content=b"data", folder_id=None):
    data = {}
    if folder_id is not None:
        data["folder_id"] = folder_id
    return client.post("/api/files", files={"file": (name, content, "text/plain")}, data=data)


def test_create_list_nested_and_breadcrumbs(client):
    register(client)
    docs = create_folder(client, "docs")
    assert docs.status_code == 201
    docs_id = docs.json()["id"]
    assert docs.json()["parent_id"] is None
    child = create_folder(client, "2026", docs_id)
    assert child.status_code == 201
    child_id = child.json()["id"]

    roots = client.get("/api/folders").json()
    assert [f["name"] for f in roots] == ["docs"]
    children = client.get("/api/folders", params={"parent_id": docs_id}).json()
    assert [f["name"] for f in children] == ["2026"]

    detail = client.get(f"/api/folders/{child_id}").json()
    assert [b["name"] for b in detail["breadcrumbs"]] == ["docs", "2026"]
    assert detail["folder"]["id"] == child_id
    assert detail["folders"] == []
    assert detail["files"] == []


def test_duplicate_and_invalid_names(client):
    register(client)
    a = create_folder(client, "docs").json()
    assert create_folder(client, "docs").status_code == 409
    assert create_folder(client, "sub", a["id"]).status_code == 201
    assert create_folder(client, "sub").status_code == 201
    for name in ("", "   ", "a/b", "a\\b", ".", "..", "x" * 101):
        assert create_folder(client, name).status_code == 422, name


def test_depth_limit(client):
    register(client)
    parent = None
    for i in range(20):
        r = create_folder(client, f"d{i}", parent)
        assert r.status_code == 201, (i, r.text)
        parent = r.json()["id"]
    assert create_folder(client, "too-deep", parent).status_code == 422


def test_cross_user_isolation(client):
    register(client, "alice")
    folder = create_folder(client, "alice-docs").json()
    f = upload(client, folder_id=folder["id"]).json()
    client.post("/api/auth/logout")
    register(client, "bob")

    assert client.get("/api/folders").json() == []
    assert client.get(f"/api/folders/{folder['id']}").status_code == 404
    assert client.get("/api/folders", params={"parent_id": folder["id"]}).status_code == 404
    assert create_folder(client, "x", folder["id"]).status_code == 404
    assert client.delete(f"/api/folders/{folder['id']}").status_code == 404
    assert upload(client, folder_id=folder["id"]).status_code == 404
    assert client.get("/api/files", params={"folder_id": folder["id"]}).status_code == 404
    assert client.patch(f"/api/files/{f['id']}", json={"folder_id": None}).status_code == 404
    bob_file = upload(client, "bob.txt").json()
    assert client.patch(f"/api/files/{bob_file['id']}", json={"folder_id": folder["id"]}).status_code == 404


def test_upload_into_folder_and_move(client):
    register(client)
    folder = create_folder(client, "docs").json()
    f = upload(client, "in-folder.txt", b"abc", folder_id=folder["id"]).json()
    assert f["folder_id"] == folder["id"]
    assert client.get("/api/files").json() == []
    listed = client.get("/api/files", params={"folder_id": folder["id"]}).json()
    assert [x["id"] for x in listed] == [f["id"]]
    detail = client.get(f"/api/folders/{folder['id']}").json()
    assert [x["id"] for x in detail["files"]] == [f["id"]]

    moved = client.patch(f"/api/files/{f['id']}", json={"folder_id": None})
    assert moved.status_code == 200
    assert moved.json()["folder_id"] is None
    assert [x["id"] for x in client.get("/api/files").json()] == [f["id"]]
    assert client.get("/api/files", params={"folder_id": folder["id"]}).json() == []

    again = client.patch(f"/api/files/{f['id']}", json={"folder_id": folder["id"]})
    assert again.status_code == 200
    assert again.json()["folder_id"] == folder["id"]


def test_recursive_folder_delete(client, settings):
    register(client)
    root = create_folder(client, "root").json()
    sub = create_folder(client, "sub", root["id"]).json()
    f = upload(client, "deep.txt", b"deep", folder_id=sub["id"]).json()
    share = client.post(f"/api/files/{f['id']}/shares", json={}).json()
    assert len(list(settings.storage_dir.iterdir())) == 1

    assert client.delete(f"/api/folders/{root['id']}").status_code == 204
    assert client.get("/api/files").json() == []
    assert client.get(f"/api/folders/{root['id']}").status_code == 404
    assert client.get(f"/api/folders/{sub['id']}").status_code == 404
    assert client.get(f"/s/{share['token']}/download").status_code == 410
    assert list(settings.storage_dir.iterdir()) == []


def test_migration_adds_folder_column(tmp_path):
    settings = load_settings({"DATA_DIR": str(tmp_path / "d"), "STORAGE_DIR": str(tmp_path / "f")})
    conn = sqlite3.connect(settings.data_dir / "file-x.db")
    conn.executescript(
        """
        CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL, created_at INTEGER NOT NULL);
        CREATE TABLE files (id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
            original_name TEXT NOT NULL, stored_name TEXT NOT NULL, size INTEGER NOT NULL,
            content_type TEXT, created_at INTEGER NOT NULL, expires_at INTEGER);
        """
    )
    now = utcnow()
    conn.execute(
        "INSERT INTO users VALUES (?,?,?,?)",
        ("u1", "alice", hash_password("Abcdefgh12"), now),
    )
    (settings.storage_dir / "old.bin").write_bytes(b"old")
    conn.execute(
        "INSERT INTO files VALUES (?,?,?,?,?,?,?,?)",
        ("f1", "u1", "old.txt", "old.bin", 3, "text/plain", now, None),
    )
    conn.commit()
    conn.close()

    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        r = client.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"})
        assert r.status_code == 200
        files = client.get("/api/files").json()
        assert [f["id"] for f in files] == ["f1"]
        assert files[0]["folder_id"] is None
        assert create_folder(client, "docs").status_code == 201
