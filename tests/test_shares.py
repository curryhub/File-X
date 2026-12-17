import sqlite3
import threading

from app.db import utcnow


def register(client, username="alice", password="password123"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def upload(client, name="hello.txt", content=b"hello world"):
    r = client.post("/api/files", files={"file": (name, content, "text/plain")})
    assert r.status_code == 201
    return r.json()


def create_share(client, file_id, **body):
    return client.post(f"/api/files/{file_id}/shares", json=body)


def db_conn(settings):
    conn = sqlite3.connect(settings.data_dir / "file-x.db")
    conn.row_factory = sqlite3.Row
    return conn


def test_create_share_public_page_and_download(client):
    register(client)
    f = upload(client)
    r = create_share(client, f["id"])
    assert r.status_code == 201
    share = r.json()
    assert share["file_id"] == f["id"]
    assert share["download_count"] == 0
    assert share["max_downloads"] is None
    assert share["expires_at"] is None

    page = client.get(f"/s/{share['token']}")
    assert page.status_code == 200
    assert "hello.txt" in page.text
    assert "下载" in page.text

    client.post("/api/auth/logout")
    d = client.get(f"/s/{share['token']}/download")
    assert d.status_code == 200
    assert d.content == b"hello world"
    assert client.get(f"/s/{share['token']}").status_code == 200


def test_download_header_includes_ascii_fallback(client):
    register(client)
    f = upload(client, "季度报告 v2.pdf")
    share = create_share(client, f["id"]).json()
    header = client.get(f"/s/{share['token']}/download").headers["content-disposition"]
    assert 'filename="v2.pdf"' in header
    assert "filename*=utf-8''%E5%AD%A3%E5%BA%A6%E6%8A%A5%E5%91%8A%20v2.pdf" in header


def test_unlimited_downloads(client):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"]).json()
    for _ in range(3):
        assert client.get(f"/s/{share['token']}/download").status_code == 200


def test_max_downloads_exhausted(client):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"], max_downloads=2).json()
    assert client.get(f"/s/{share['token']}/download").status_code == 200
    assert client.get(f"/s/{share['token']}/download").status_code == 200
    r = client.get(f"/s/{share['token']}/download")
    assert r.status_code == 410
    assert r.json()["detail"] == "exhausted"
    assert client.get(f"/s/{share['token']}").status_code == 410


def test_link_expired(client, settings):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"]).json()
    conn = db_conn(settings)
    conn.execute("UPDATE shares SET expires_at=? WHERE id=?", (utcnow() - 1, share["id"]))
    conn.commit()
    conn.close()
    d = client.get(f"/s/{share['token']}/download")
    assert d.status_code == 410
    assert d.json()["detail"] == "link_expired"
    page = client.get(f"/s/{share['token']}")
    assert page.status_code == 410
    assert "链接已过期" in page.text


def test_zero_expiry_share_never_expires(client):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"], expires_in_seconds=0).json()
    assert share["expires_at"] is None
    assert client.get(f"/s/{share['token']}").status_code == 200
    assert client.get(f"/s/{share['token']}/download").status_code == 200


def test_revoked_share(client):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"]).json()
    assert client.delete(f"/api/shares/{share['id']}").status_code == 204
    d = client.get(f"/s/{share['token']}/download")
    assert d.status_code == 410
    assert d.json()["detail"] == "revoked"
    page = client.get(f"/s/{share['token']}")
    assert page.status_code == 410
    assert "分享已取消" in page.text


def test_file_expired(client, settings):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"]).json()
    conn = db_conn(settings)
    conn.execute("UPDATE files SET expires_at=? WHERE id=?", (utcnow() - 1, f["id"]))
    conn.commit()
    conn.close()
    d = client.get(f"/s/{share['token']}/download")
    assert d.status_code == 410
    assert d.json()["detail"] == "file_expired"
    page = client.get(f"/s/{share['token']}")
    assert page.status_code == 410
    assert "文件已过期" in page.text


def test_file_deleted_gives_not_found(client):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"]).json()
    assert client.delete(f"/api/files/{f['id']}").status_code == 204
    d = client.get(f"/s/{share['token']}/download")
    assert d.status_code == 410
    assert d.json()["detail"] == "not_found"


def test_unknown_token(client):
    d = client.get("/s/no-such-token/download")
    assert d.status_code == 410
    assert d.json()["detail"] == "not_found"
    page = client.get("/s/no-such-token")
    assert page.status_code == 410
    assert "链接不存在" in page.text


def test_non_owner_cannot_share_or_revoke(client):
    register(client, "alice")
    f = upload(client)
    share = create_share(client, f["id"]).json()
    client.post("/api/auth/logout")
    register(client, "bob")
    assert create_share(client, f["id"]).status_code == 404
    assert client.delete(f"/api/shares/{share['id']}").status_code == 404


def test_invalid_share_params(client):
    register(client)
    f = upload(client)
    assert create_share(client, f["id"], max_downloads=0).status_code == 422
    assert create_share(client, f["id"], max_downloads=-1).status_code == 422
    assert create_share(client, f["id"], expires_in_seconds=-1).status_code == 422


def test_missing_file_does_not_consume_download(client, settings):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"], max_downloads=1).json()
    for p in settings.storage_dir.iterdir():
        p.unlink()
    d = client.get(f"/s/{share['token']}/download")
    assert d.status_code == 410
    assert d.json()["detail"] == "file_expired"
    conn = db_conn(settings)
    count = conn.execute("SELECT download_count FROM shares WHERE id=?", (share["id"],)).fetchone()[0]
    conn.close()
    assert count == 0


def test_concurrent_download_respects_max_downloads(client, settings):
    register(client)
    f = upload(client)
    share = create_share(client, f["id"], max_downloads=5).json()
    results = []
    barrier = threading.Barrier(8)

    def dl():
        barrier.wait()
        results.append(client.get(f"/s/{share['token']}/download").status_code)

    threads = [threading.Thread(target=dl) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200] * 5 + [410] * 3
    conn = db_conn(settings)
    count = conn.execute("SELECT download_count FROM shares WHERE id=?", (share["id"],)).fetchone()[0]
    conn.close()
    assert count == 5


def test_share_page_escapes_filename(client):
    register(client)
    f = upload(client, "a&b.txt", b"x")
    share = create_share(client, f["id"]).json()
    page = client.get(f"/s/{share['token']}")
    assert page.status_code == 200
    assert "a&b.txt" not in page.text
    assert "a&amp;b.txt" in page.text


def test_list_active_shares(client):
    assert client.get("/api/shares").status_code == 401
    register(client)
    f1 = upload(client, "one.txt")
    f2 = upload(client, "two.txt")
    s1 = create_share(client, f1["id"], max_downloads=1, password="pass1234").json()
    s2 = create_share(client, f2["id"]).json()
    r = client.get("/api/shares")
    assert r.status_code == 200
    items = r.json()
    assert {i["id"] for i in items} == {s1["id"], s2["id"]}
    item = next(i for i in items if i["id"] == s1["id"])
    assert item["file_id"] == f1["id"]
    assert item["original_name"] == "one.txt"
    assert item["has_password"] == 1
    assert item["max_downloads"] == 1
    item2 = next(i for i in items if i["id"] == s2["id"])
    assert item2["has_password"] == 0
    assert client.delete(f"/api/shares/{s2['id']}").status_code == 204
    assert [i["id"] for i in client.get("/api/shares").json()] == [s1["id"]]
    assert client.post(f"/s/{s1['token']}/download", data={"password": "pass1234"}).status_code == 200
    assert client.get("/api/shares").json() == []


def test_list_shares_scoped_to_user(client):
    register(client, "alice")
    f = upload(client)
    create_share(client, f["id"])
    assert len(client.get("/api/shares").json()) == 1
    client.post("/api/auth/logout")
    register(client, "bob")
    assert client.get("/api/shares").json() == []
