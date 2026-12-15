import io
import zipfile

from app.db import utcnow


def register(client, username="alice", password="Abcdefgh12"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def upload(client, name="a.txt", content=b"data", folder_id=None):
    data = {}
    if folder_id:
        data["folder_id"] = folder_id
    r = client.post("/api/files", files={"file": (name, content, "text/plain")}, data=data)
    assert r.status_code == 201
    return r.json()


def test_batch_delete(client, settings):
    register(client)
    a = upload(client, "a.txt", b"aaa")
    b = upload(client, "b.txt", b"bbb")
    keep = upload(client, "c.txt", b"ccc")
    r = client.post("/api/files/batch/delete", json={"ids": [a["id"], b["id"]]})
    assert r.status_code == 200
    assert r.json() == {"deleted": 2, "folders_deleted": 0}
    assert [f["id"] for f in client.get("/api/files").json()] == [keep["id"]]
    assert len(list(settings.storage_dir.iterdir())) == 1


def test_batch_delete_ignores_other_users(client):
    register(client, "alice")
    alice_file = upload(client, "a.txt")
    client.post("/api/auth/logout")
    register(client, "bob")
    bob_file = upload(client, "b.txt")
    r = client.post("/api/files/batch/delete", json={"ids": [alice_file["id"], bob_file["id"]]})
    assert r.status_code == 200
    assert r.json() == {"deleted": 1, "folders_deleted": 0}
    assert client.get("/api/files").json() == []


def test_batch_move(client):
    register(client)
    folder = client.post("/api/folders", json={"name": "docs"}).json()
    a = upload(client, "a.txt")
    b = upload(client, "b.txt")
    r = client.post("/api/files/batch/move", json={"ids": [a["id"], b["id"]], "folder_id": folder["id"]})
    assert r.status_code == 200
    assert r.json() == {"moved": 2, "folders_moved": 0}
    assert client.get("/api/files").json() == []
    listed = client.get("/api/files", params={"folder_id": folder["id"]}).json()
    assert {f["id"] for f in listed} == {a["id"], b["id"]}

    r = client.post("/api/files/batch/move", json={"ids": [a["id"]], "folder_id": None})
    assert r.status_code == 200
    assert [f["id"] for f in client.get("/api/files").json()] == [a["id"]]


def test_batch_move_rejects_foreign_folder(client):
    register(client, "alice")
    folder = client.post("/api/folders", json={"name": "docs"}).json()
    f = upload(client, "a.txt")
    client.post("/api/auth/logout")
    register(client, "bob")
    r = client.post("/api/files/batch/move", json={"ids": [f["id"]], "folder_id": folder["id"]})
    assert r.status_code == 404


def test_batch_download_zip(client, settings):
    register(client)
    a = upload(client, "a.txt", b"alpha")
    b = upload(client, "b.txt", b"beta")
    other_user_keep = upload(client, "c.txt", b"gamma")
    expired = upload(client, "old.txt", b"old", folder_id=None)
    conn = __import__("sqlite3").connect(settings.data_dir / "file-x.db")
    conn.execute("UPDATE files SET expires_at=? WHERE id=?", (utcnow() - 1, expired["id"]))
    conn.commit()
    conn.close()

    r = client.post(
        "/api/files/batch/download",
        json={"ids": [a["id"], b["id"], expired["id"], "missing"]},
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert sorted(z.namelist()) == ["a.txt", "b.txt"]
    assert z.read("a.txt") == b"alpha"
    assert z.read("b.txt") == b"beta"
    assert other_user_keep["id"]


def test_batch_download_duplicate_names(client):
    register(client)
    a = client.post("/api/files", files={"file": ("same.txt", b"one", "text/plain")}).json()
    b = client.post("/api/files", files={"file": ("same.txt", b"two", "text/plain")}).json()
    r = client.post("/api/files/batch/download", json={"ids": [a["id"], b["id"]]})
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert len(z.namelist()) == 2
    assert {z.read(n) for n in z.namelist()} == {b"one", b"two"}


def test_batch_download_empty_selection_and_no_valid(client):
    register(client)
    assert client.post("/api/files/batch/download", json={"ids": []}).status_code == 422
    assert client.post("/api/files/batch/download", json={"ids": ["missing"]}).status_code == 404
    assert client.post("/api/files/batch/delete", json={"ids": []}).status_code == 422
    assert client.post("/api/files/batch/move", json={"ids": []}).status_code == 422
    assert client.post("/api/files/batch/delete", json={"ids": [], "folder_ids": []}).status_code == 422


def test_batch_delete_folder_and_files(client, settings):
    register(client)
    root = client.post("/api/folders", json={"name": "root"}).json()
    sub = client.post("/api/folders", json={"name": "sub", "parent_id": root["id"]}).json()
    in_sub = upload(client, "deep.txt", b"deep", folder_id=sub["id"])
    share = client.post(f"/api/files/{in_sub['id']}/shares", json={}).json()
    standalone = upload(client, "solo.txt", b"solo")
    keep = upload(client, "keep.txt", b"keep")
    r = client.post(
        "/api/files/batch/delete",
        json={"ids": [standalone["id"], "missing"], "folder_ids": [root["id"]]},
    )
    assert r.status_code == 200
    assert r.json() == {"deleted": 2, "folders_deleted": 1}
    assert [f["id"] for f in client.get("/api/files").json()] == [keep["id"]]
    assert client.get("/api/folders").json() == []
    assert client.get(f"/s/{share['token']}/download").status_code == 410
    assert len(list(settings.storage_dir.iterdir())) == 1


def test_batch_move_folders(client):
    register(client)
    root = client.post("/api/folders", json={"name": "root"}).json()
    sub = client.post("/api/folders", json={"name": "sub", "parent_id": root["id"]}).json()
    docs = client.post("/api/folders", json={"name": "docs"}).json()
    r = client.post("/api/files/batch/move", json={"folder_ids": [root["id"]], "folder_id": docs["id"]})
    assert r.status_code == 200
    assert r.json() == {"moved": 0, "folders_moved": 1}
    children = client.get("/api/folders", params={"parent_id": docs["id"]}).json()
    assert [c["name"] for c in children] == ["root"]
    assert client.get(f"/api/folders/{sub['id']}").json()["folder"]["parent_id"] == root["id"]

    back = client.post("/api/files/batch/move", json={"folder_ids": [root["id"]], "folder_id": None})
    assert back.status_code == 200
    assert [f["name"] for f in client.get("/api/folders").json()] == ["docs", "root"]


def test_batch_move_folder_rejects_cycle_conflict_and_depth(client):
    register(client)
    parent = client.post("/api/folders", json={"name": "parent"}).json()
    child = client.post("/api/folders", json={"name": "child", "parent_id": parent["id"]}).json()
    other = client.post("/api/folders", json={"name": "other"}).json()
    cycle = client.post("/api/files/batch/move", json={"folder_ids": [parent["id"]], "folder_id": child["id"]})
    assert cycle.status_code in (409, 422)
    self_move = client.post("/api/files/batch/move", json={"folder_ids": [parent["id"]], "folder_id": parent["id"]})
    assert self_move.status_code in (409, 422)

    dup = client.post("/api/folders", json={"name": "parent", "parent_id": other["id"]}).json()
    conflict = client.post("/api/files/batch/move", json={"folder_ids": [parent["id"]], "folder_id": other["id"]})
    assert conflict.status_code == 409
    assert client.get(f"/api/folders/{parent['id']}").json()["folder"]["parent_id"] is None
    assert client.get(f"/api/folders/{dup['id']}").json()["folder"]["parent_id"] == other["id"]


def test_batch_download_folders_nested(client):
    register(client)
    docs = client.post("/api/folders", json={"name": "docs"}).json()
    sub = client.post("/api/folders", json={"name": "sub", "parent_id": docs["id"]}).json()
    upload(client, "a.txt", b"alpha", folder_id=docs["id"])
    upload(client, "b.txt", b"beta", folder_id=sub["id"])
    upload(client, "root.txt", b"root")
    r = client.post(
        "/api/files/batch/download",
        json={"ids": [], "folder_ids": [docs["id"]]},
    )
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert sorted(n for n in z.namelist() if not n.endswith("/")) == [
        "docs/a.txt",
        "docs/sub/b.txt",
    ]
    assert z.read("docs/sub/b.txt") == b"beta"


def test_batch_download_empty_folder(client):
    register(client)
    empty = client.post("/api/folders", json={"name": "empty"}).json()
    r = client.post("/api/files/batch/download", json={"ids": [], "folder_ids": [empty["id"]]})
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.namelist() == ["empty/"]
