import logging
import os
import sqlite3

from fastapi.testclient import TestClient

from app.cleanup import cleanup_once
from app.config import load_settings
from app.db import utcnow
from app.files import recover_filename
from app.main import RedactShareTokensFilter, create_app


def register(client, username="alice", password="Abcdefgh12"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201
    return client


def upload(client, name="a.txt", content=b"data", content_type="text/plain"):
    r = client.post("/api/files", files={"file": (name, content, content_type)})
    assert r.status_code == 201
    return r.json()


def new_client(env_extra):
    settings = load_settings(env_extra)
    c = TestClient(create_app(settings))
    c.__enter__()
    c.get("/api/auth/csrf")
    c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
    return c, settings


def test_share_password_and_countdown(client):
    register(client)
    f = upload(client, "secret.txt", b"top secret")
    r = client.post(
        f"/api/files/{f['id']}/shares",
        json={"password": "pass1234", "expires_in_seconds": 600},
    )
    assert r.status_code == 201
    share = r.json()
    assert share["has_password"] is True
    page = client.get(f"/s/{share['token']}")
    assert page.status_code == 200
    assert 'type="password"' in page.text
    assert "share-countdown" in page.text
    assert "share-countdown.js" in page.text
    assert client.get(f"/s/{share['token']}/download").status_code == 403
    wrong = client.post(f"/s/{share['token']}/download", data={"password": "bad"})
    assert wrong.status_code == 403
    assert "访问密码错误" in wrong.text
    ok = client.post(f"/s/{share['token']}/download", data={"password": "pass1234"})
    assert ok.status_code == 200
    assert ok.content == b"top secret"


def test_file_rename_copy_preview(client, settings):
    register(client)
    f = upload(client, "orig.txt", b"hello")
    r = client.patch(f"/api/files/{f['id']}", json={"original_name": "renamed.txt"})
    assert r.status_code == 200
    assert r.json()["original_name"] == "renamed.txt"

    copied = client.post(f"/api/files/{f['id']}/copy", json={})
    assert copied.status_code == 201
    assert copied.json()["id"] != f["id"]
    assert copied.json()["original_name"] == "renamed.txt"
    assert len(list(settings.storage_dir.iterdir())) == 2
    d = client.get(f"/api/files/{copied.json()['id']}/download")
    assert d.content == b"hello"

    preview = client.get(f"/api/files/{f['id']}/preview")
    assert preview.status_code == 200
    assert preview.headers["content-disposition"] == "inline"
    assert preview.content == b"hello"

    pdf = upload(client, "doc.pdf", b"%PDF-1", "application/pdf")
    assert client.get(f"/api/files/{pdf['id']}/preview").status_code == 415
    img = upload(client, "pic.png", b"\x89PNG", "image/png")
    assert client.get(f"/api/files/{img['id']}/preview").status_code == 200


def test_folder_rename_and_copy(client, settings):
    register(client)
    docs = client.post("/api/folders", json={"name": "docs"}).json()
    sub = client.post("/api/folders", json={"name": "sub", "parent_id": docs["id"]}).json()
    r = client.post(
        "/api/files",
        files={"file": ("inside.txt", b"inside", "text/plain")},
        data={"folder_id": docs["id"]},
    )
    assert r.status_code == 201
    client.patch(f"/api/files/{upload(client, 'nested.txt', b'x')['id']}", json={"folder_id": sub["id"]})
    renamed = client.patch(f"/api/folders/{docs['id']}", json={"name": "documents"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "documents"
    client.post("/api/folders", json={"name": "target"})
    dup = client.post("/api/folders", json={"name": "other", "parent_id": None}).json()
    assert client.patch(f"/api/folders/{docs['id']}", json={"name": "target"}).status_code == 409

    copied = client.post(f"/api/folders/{docs['id']}/copy", json={})
    assert copied.status_code == 409  # duplicate name at root
    target = client.get("/api/folders").json()
    target_id = next(f["id"] for f in target if f["name"] == "target")
    ok = client.post(f"/api/folders/{docs['id']}/copy", json={"parent_id": target_id})
    assert ok.status_code == 201
    new_id = ok.json()["id"]
    detail = client.get(f"/api/folders/{new_id}").json()
    assert detail["folder"]["name"] == "documents"
    assert len(detail["files"]) == 1
    assert len(detail["folders"]) == 1
    assert dup["id"]


def test_search_pagination(client):
    register(client)
    for i in range(5):
        upload(client, f"report-{i}.txt", b"x")
    upload(client, "other.bin", b"y")
    r = client.get("/api/files/search", params={"q": "report", "page": 1, "page_size": 2})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 5
    assert len(body["items"]) == 2
    r2 = client.get("/api/files/search", params={"q": "report", "page": 3, "page_size": 2})
    assert len(r2.json()["items"]) == 1
    all_r = client.get("/api/files/search", params={"page_size": 3})
    assert all_r.json()["total"] == 6
    escaped = client.get("/api/files/search", params={"q": "%"}).json()
    assert escaped["total"] == 0


def test_quota(tmp_path):
    c, settings = new_client(
        {"DATA_DIR": str(tmp_path / "d"), "STORAGE_DIR": str(tmp_path / "f"), "USER_STORAGE_QUOTA": "10"}
    )
    try:
        register(c)
        f = upload(c, "a.txt", b"123456")
        r = c.post("/api/files", files={"file": ("b.txt", b"12345", "text/plain")})
        assert r.status_code == 413
        assert r.json()["detail"] == "quota exceeded"
        assert c.post(f"/api/files/{f['id']}/copy", json={}).status_code == 413
    finally:
        c.__exit__(None, None, None)


def test_recover_filename():
    raw = "报告.txt".encode("utf-8").decode("latin-1")
    assert recover_filename(raw) == "报告.txt"
    assert recover_filename("plain.txt") == "plain.txt"


def test_activation_code_batch_expiry_delete(tmp_path):
    c, settings = new_client(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "REQUIRE_ACTIVATION_CODE": "true",
        }
    )
    try:
        register(c)
        r = c.post("/api/admin/activation-codes", json={"count": 2, "expires_in_seconds": 60})
        assert r.status_code == 201
        codes = r.json()["codes"]
        assert len(codes) == 2
        listed = c.get("/api/admin/activation-codes").json()
        assert len(listed) == 2
        assert listed[0]["expires_at"] is not None
        assert c.delete(f"/api/admin/activation-codes/{codes[0]['code']}").status_code == 204
        assert c.delete(f"/api/admin/activation-codes/{codes[0]['code']}").status_code == 404
        conn = sqlite3.connect(settings.data_dir / "file-x.db")
        conn.execute(
            "UPDATE activation_codes SET expires_at=? WHERE code=?",
            (utcnow() - 1, codes[1]["code"]),
        )
        conn.commit()
        conn.close()
        c.post("/api/auth/logout")
        expired = c.post(
            "/api/auth/register",
            json={"username": "newbie", "password": "Abcdefgh12", "activation_code": codes[1]["code"]},
        )
        assert expired.status_code == 400
    finally:
        c.__exit__(None, None, None)


def test_admin_disable_reset_audit_and_sessions_flow(settings):
    with TestClient(create_app(settings)) as admin_client:
        admin_client.get("/api/auth/csrf")
        admin_client.headers["X-CSRF-Token"] = admin_client.cookies["csrf_token"]
        register(admin_client, "alice")
        bob = admin_client.post(
            "/api/admin/users", json={"username": "bob", "password": "Password123"}
        ).json()
        with TestClient(create_app(settings)) as bob_client:
            bob_client.get("/api/auth/csrf")
            bob_client.headers["X-CSRF-Token"] = bob_client.cookies["csrf_token"]
            assert bob_client.post(
                "/api/auth/login", json={"username": "bob", "password": "Password123"}
            ).status_code == 200
            assert admin_client.patch(
                f"/api/admin/users/{bob['id']}", json={"disabled": True}
            ).status_code == 200
            assert bob_client.get("/api/auth/me").status_code == 401
            assert bob_client.post(
                "/api/auth/login", json={"username": "bob", "password": "Password123"}
            ).status_code == 401
            assert admin_client.patch(
                f"/api/admin/users/{bob['id']}", json={"disabled": False}
            ).status_code == 200
            assert bob_client.post(
                "/api/auth/login", json={"username": "bob", "password": "Password123"}
            ).status_code == 200

            assert admin_client.post(
                f"/api/admin/users/{bob['id']}/reset-password",
                json={"new_password": "Resetpass123"},
            ).status_code == 200
            assert bob_client.get("/api/auth/me").status_code == 401
            assert bob_client.post(
                "/api/auth/login", json={"username": "bob", "password": "Password123"}
            ).status_code == 401
            assert bob_client.post(
                "/api/auth/login", json={"username": "bob", "password": "Resetpass123"}
            ).status_code == 200

        logs = admin_client.get("/api/admin/audit-logs").json()
        actions = {row["action"] for row in logs}
        assert {"admin_create_user", "admin_disable_user", "admin_enable_user", "admin_reset_password"} <= actions


def test_revoke_other_sessions(settings):
    with TestClient(create_app(settings)) as c1:
        c1.get("/api/auth/csrf")
        c1.headers["X-CSRF-Token"] = c1.cookies["csrf_token"]
        register(c1, "alice")
        with TestClient(create_app(settings)) as c2:
            c2.get("/api/auth/csrf")
            c2.headers["X-CSRF-Token"] = c2.cookies["csrf_token"]
            assert c2.post(
                "/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}
            ).status_code == 200
            sessions = c1.get("/api/auth/sessions").json()
            assert len(sessions) == 2
            assert sum(1 for s in sessions if s["current"]) == 1
            r = c1.post("/api/auth/sessions/revoke-others")
            assert r.status_code == 200
            assert r.json()["revoked"] == 1
            assert c2.get("/api/auth/me").status_code == 401
            assert c1.get("/api/auth/me").status_code == 200


def test_login_rate_limit(tmp_path):
    c, settings = new_client(
        {
            "DATA_DIR": str(tmp_path / "d"),
            "STORAGE_DIR": str(tmp_path / "f"),
            "LOGIN_RATE_LIMIT": "2",
        }
    )
    try:
        register(c)
        c.post("/api/auth/logout")
        assert c.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass1"}).status_code == 401
        assert c.post("/api/auth/login", json={"username": "alice", "password": "Wrongpass1"}).status_code == 401
        assert c.post("/api/auth/login", json={"username": "alice", "password": "Abcdefgh12"}).status_code == 429
    finally:
        c.__exit__(None, None, None)


def test_orphan_sweep(settings):
    with TestClient(create_app(settings)) as c:
        c.get("/api/auth/csrf")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        register(c)
        f = upload(c, "keep.txt", b"keep")
        orphan = settings.storage_dir / "unreferenced.bin"
        orphan.write_bytes(b"x")
        old = utcnow() - 7200
        os.utime(orphan, (old, old))
        fresh = settings.storage_dir / "fresh-orphan.bin"
        fresh.write_bytes(b"y")
        cleanup_once(settings)
        assert not orphan.exists()
        assert fresh.exists()
        assert c.get(f"/api/files/{f['id']}/download").status_code == 200


def test_access_log_filter_redacts_share_token():
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "x", 1, '%s - "%s %s HTTP/%s" %d', ("ip", "GET", "/s/secretToken123/download", "1.1", 200), None
    )
    assert RedactShareTokensFilter().filter(record)
    assert record.args[2] == "/s/<redacted>"
