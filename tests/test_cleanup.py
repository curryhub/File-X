import logging
import os
import subprocess
import sys
from pathlib import Path

from app.cleanup import cleanup_once
from app.db import connect, init_db, utcnow


def seed(settings, files, shares=()):
    conn = connect(settings.data_dir / "file-x.db")
    init_db(conn)
    now = utcnow()
    conn.execute(
        "INSERT OR IGNORE INTO users(id, username, password_hash, created_at) VALUES (?,?,?,?)",
        ("u1", "alice", "x", now),
    )
    for f in files:
        stored = settings.storage_dir / f["stored_name"]
        if f.get("on_disk", True):
            stored.write_bytes(b"data")
        conn.execute(
            "INSERT INTO files(id, user_id, original_name, stored_name, size, content_type, created_at, expires_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (f["id"], "u1", f["id"] + ".txt", f["stored_name"], 4, "text/plain", now, f["expires_at"]),
        )
    for s in shares:
        conn.execute(
            "INSERT INTO shares(id, file_id, token, created_at, expires_at, max_downloads, download_count, revoked_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                s["id"],
                s["file_id"],
                "tok-" + s["id"],
                now,
                s["expires_at"],
                s.get("max_downloads"),
                s.get("download_count", 0),
                s.get("revoked_at"),
            ),
        )
    conn.commit()
    conn.close()


def test_cleanup_deletes_expired_file_disk_db_and_shares(settings):
    now = utcnow()
    seed(
        settings,
        [
            {"id": "old", "stored_name": "old.bin", "expires_at": now - 10},
            {"id": "keep", "stored_name": "keep.bin", "expires_at": now + 3600},
            {"id": "forever", "stored_name": "forever.bin", "expires_at": None},
        ],
        shares=[
            {"id": "s_old", "file_id": "old", "expires_at": None},
            {"id": "s_keep", "file_id": "keep", "expires_at": None},
        ],
    )
    result = cleanup_once(settings, now=now)
    assert result["files"] == 1
    assert result["shares"] == 0
    assert not (settings.storage_dir / "old.bin").exists()
    assert (settings.storage_dir / "keep.bin").exists()
    assert (settings.storage_dir / "forever.bin").exists()
    conn = connect(settings.data_dir / "file-x.db")
    file_ids = {r["id"] for r in conn.execute("SELECT id FROM files")}
    share_ids = {r["id"] for r in conn.execute("SELECT id FROM shares")}
    conn.close()
    assert file_ids == {"keep", "forever"}
    assert share_ids == {"s_keep"}


def test_cleanup_deletes_only_expired_shares(settings):
    now = utcnow()
    seed(
        settings,
        [{"id": "keep", "stored_name": "keep.bin", "expires_at": None}],
        shares=[
            {"id": "s_exp", "file_id": "keep", "expires_at": now},
            {"id": "s_future", "file_id": "keep", "expires_at": now + 3600},
            {"id": "s_none", "file_id": "keep", "expires_at": None},
        ],
    )
    result = cleanup_once(settings, now=now)
    assert result == {"files": 0, "shares": 1}
    conn = connect(settings.data_dir / "file-x.db")
    share_ids = {r["id"] for r in conn.execute("SELECT id FROM shares")}
    conn.close()
    assert share_ids == {"s_future", "s_none"}
    assert (settings.storage_dir / "keep.bin").exists()


def test_cleanup_boundary_and_idempotent(settings):
    now = utcnow()
    seed(settings, [{"id": "edge", "stored_name": "edge.bin", "expires_at": now}])
    assert cleanup_once(settings, now=now) == {"files": 1, "shares": 0}
    assert cleanup_once(settings, now=now) == {"files": 0, "shares": 0}


def test_cleanup_missing_disk_file_does_not_crash(settings):
    now = utcnow()
    seed(
        settings,
        [{"id": "gone", "stored_name": "gone.bin", "expires_at": now - 5, "on_disk": False}],
    )
    assert cleanup_once(settings, now=now) == {"files": 1, "shares": 0}


def test_cleanup_sweeps_stale_temp_files(settings):
    now = utcnow()
    seed(settings, [])
    old = settings.storage_dir / ".tmp-old"
    old.write_bytes(b"x")
    os.utime(old, (now - 86400 - 5, now - 86400 - 5))
    fresh = settings.storage_dir / ".tmp-fresh"
    fresh.write_bytes(b"x")
    cleanup_once(settings, now=now)
    assert not old.exists()
    assert fresh.exists()


def test_cleanup_logs_counts(settings, caplog):
    now = utcnow()
    seed(settings, [{"id": "old", "stored_name": "old.bin", "expires_at": now - 10}])
    with caplog.at_level(logging.INFO, logger="app.cleanup"):
        cleanup_once(settings, now=now)
    assert "files=1 shares=0" in caplog.text


def test_cleanup_cli(tmp_path):
    env = dict(os.environ)
    env["DATA_DIR"] = str(tmp_path / "data")
    env["STORAGE_DIR"] = str(tmp_path / "files")
    Path(env["DATA_DIR"]).mkdir()
    Path(env["STORAGE_DIR"]).mkdir()
    now = utcnow()
    from app.config import load_settings

    seed(load_settings(env), [{"id": "old", "stored_name": "old.bin", "expires_at": now - 10}])
    repo = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        [sys.executable, "-m", "app.cleanup"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert "files=1 shares=0" in proc.stdout


def test_cleanup_prunes_stale_login_failures(settings):
    now = utcnow()
    seed(settings, [])
    conn = connect(settings.data_dir / "file-x.db")
    conn.execute(
        "INSERT INTO login_failures(username, failed_count, updated_at) VALUES (?,?,?)",
        ("olduser", 3, now - 31 * 86400),
    )
    conn.execute(
        "INSERT INTO login_failures(username, failed_count, updated_at) VALUES (?,?,?)",
        ("recent", 2, now - 60),
    )
    conn.commit()
    conn.close()
    cleanup_once(settings, now=now)
    conn = connect(settings.data_dir / "file-x.db")
    names = {r["username"] for r in conn.execute("SELECT username FROM login_failures")}
    conn.close()
    assert names == {"recent"}
