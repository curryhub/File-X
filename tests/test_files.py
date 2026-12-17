import re
import sqlite3
from urllib.parse import unquote

from fastapi.testclient import TestClient

from app.config import load_settings
from app.db import utcnow
from app.main import create_app


def register(client, username="alice", password="password123"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def upload(client, name="hello.txt", content=b"hello world", content_type="text/plain", expires=None):
    data = {}
    if expires is not None:
        data["expires_in_seconds"] = str(expires)
    return client.post("/api/files", files={"file": (name, content, content_type)}, data=data)


def decode_filename(header: str) -> str:
    m = re.search(r"filename\*=UTF-8''([^;]+)", header, re.I)
    if m:
        return unquote(m.group(1))
    m = re.search(r'filename="([^"]*)"', header)
    assert m, header
    return m.group(1)


def db_conn(settings):
    conn = sqlite3.connect(settings.data_dir / "file-x.db")
    conn.row_factory = sqlite3.Row
    return conn


def test_upload_list_download(client):
    register(client)
    r = upload(client, "hello.txt", b"hello world")
    assert r.status_code == 201
    body = r.json()
    assert body["original_name"] == "hello.txt"
    assert body["size"] == 11
    assert body["expires_at"] is None
    assert body["shares"] == []
    files = client.get("/api/files").json()
    assert [f["id"] for f in files] == [body["id"]]
    d = client.get(f"/api/files/{body['id']}/download")
    assert d.status_code == 200
    assert d.content == b"hello world"
    assert decode_filename(d.headers["content-disposition"]) == "hello.txt"


def test_list_excludes_expired_and_other_users(client, settings):
    register(client, "alice")
    own = upload(client, "own.txt", b"a").json()
    expired = upload(client, "old.txt", b"b", expires=60).json()
    conn = db_conn(settings)
    conn.execute("UPDATE files SET expires_at=? WHERE id=?", (utcnow() - 1, expired["id"]))
    conn.commit()
    conn.close()
    assert [f["id"] for f in client.get("/api/files").json()] == [own["id"]]

    client.post("/api/auth/logout")
    register(client, "bob")
    assert client.get("/api/files").json() == []
    assert client.get(f"/api/files/{own['id']}/download").status_code == 404
    assert client.delete(f"/api/files/{own['id']}").status_code == 404


def test_unauthenticated(client):
    assert client.get("/api/files").status_code == 401
    assert client.post("/api/files", files={"file": ("a.txt", b"a", "text/plain")}).status_code == 401


def test_expires_zero_overrides_default(tmp_path):
    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "DEFAULT_EXPIRE_SECONDS": "60",
        }
    )
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        r = upload(client, "a.txt", b"a", expires=0)
        assert r.status_code == 201
        assert r.json()["expires_at"] is None


def test_default_expiry_applied(tmp_path):
    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "DEFAULT_EXPIRE_SECONDS": "60",
        }
    )
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        r = upload(client, "a.txt", b"a")
        assert r.status_code == 201
        expires_at = r.json()["expires_at"]
        assert expires_at is not None
        assert expires_at > utcnow() + 50


def test_negative_expiry_rejected(client):
    register(client)
    assert upload(client, "a.txt", b"a", expires=-1).status_code == 422


def test_same_filename_twice(client):
    register(client)
    first = upload(client, "same.txt", b"first").json()
    second = upload(client, "same.txt", b"second").json()
    assert first["id"] != second["id"]
    assert client.get(f"/api/files/{first['id']}/download").content == b"first"
    assert client.get(f"/api/files/{second['id']}/download").content == b"second"


def test_special_filename_roundtrip_and_header_safety(client, settings):
    register(client)
    name = "报告.txt"
    r = upload(client, name, b"data")
    assert r.status_code == 201
    fid = r.json()["id"]
    d = client.get(f"/api/files/{fid}/download")
    assert d.status_code == 200
    assert decode_filename(d.headers["content-disposition"]) == name

    raw_name = '报告"v1\n.txt'
    conn = db_conn(settings)
    conn.execute("UPDATE files SET original_name=? WHERE id=?", (raw_name, fid))
    conn.commit()
    conn.close()
    d = client.get(f"/api/files/{fid}/download")
    assert d.status_code == 200
    header = d.headers["content-disposition"]
    assert "\n" not in header and "\r" not in header
    assert decode_filename(header) == raw_name


def test_non_ascii_download_header_includes_ascii_fallback(client):
    register(client)
    fid = upload(client, "季度报告 v2.pdf", b"data").json()["id"]
    header = client.get(f"/api/files/{fid}/download").headers["content-disposition"]
    assert 'filename="v2.pdf"' in header
    assert decode_filename(header) == "季度报告 v2.pdf"

    fid = upload(client, "报告.pdf", b"data").json()["id"]
    header = client.get(f"/api/files/{fid}/download").headers["content-disposition"]
    assert 'filename="download.pdf"' in header
    assert decode_filename(header) == "报告.pdf"


def test_upload_too_large(tmp_path):
    settings = load_settings(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "MAX_UPLOAD_SIZE": "5",
        }
    )
    with TestClient(create_app(settings)) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        r = upload(client, "big.txt", b"0123456789")
        assert r.status_code == 413
        assert list(settings.storage_dir.iterdir()) == []
        r2 = upload(client, "small.txt", b"12345")
        assert r2.status_code == 201


def test_delete_removes_db_shares_and_disk(client, settings):
    register(client)
    f = upload(client, "x.txt", b"x").json()
    conn = db_conn(settings)
    conn.execute(
        "INSERT INTO shares(id, file_id, token, created_at) VALUES (?,?,?,?)",
        ("s1", f["id"], "tok", utcnow()),
    )
    conn.commit()
    conn.close()
    stored = list(settings.storage_dir.iterdir())
    assert len(stored) == 1
    r = client.delete(f"/api/files/{f['id']}")
    assert r.status_code == 204
    assert client.get(f"/api/files/{f['id']}/download").status_code == 404
    assert list(settings.storage_dir.iterdir()) == []
    conn = db_conn(settings)
    assert conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM shares").fetchone()[0] == 0
    conn.close()


def test_upload_db_failure_leaves_no_stored_file(tmp_path):
    import sqlite3 as sqlite

    from fastapi.testclient import TestClient

    from app.config import load_settings
    from app.db import connect, get_db
    from app.main import create_app

    settings = load_settings({"DATA_DIR": str(tmp_path / "d"), "STORAGE_DIR": str(tmp_path / "f")})
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        client.get("/api/auth/csrf")
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        register(client)
        real = connect(settings.data_dir / "file-x.db")

        class Failing:
            def __getattr__(self, name):
                return getattr(real, name)

            def execute(self, sql, *args):
                if sql.strip().startswith("INSERT INTO files"):
                    raise sqlite.OperationalError("boom")
                return real.execute(sql, *args)

        conn = Failing()

        def broken_db():
            yield conn

        app.dependency_overrides[get_db] = broken_db
        r = upload(client, "fail.txt", b"data")
        real.close()
        assert r.status_code == 500
        assert list(settings.storage_dir.iterdir()) == []
