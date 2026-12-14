import sqlite3

from app.db import connect, init_db, utcnow


def test_tables_exist(tmp_path):
    conn = connect(tmp_path / "db.sqlite")
    init_db(conn)
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "sessions", "files", "shares"} <= names


def test_cascade_delete_file_shares(tmp_path):
    conn = connect(tmp_path / "db.sqlite")
    init_db(conn)
    now = utcnow()
    conn.execute(
        "INSERT INTO users(id, username, password_hash, created_at) VALUES (?,?,?,?)",
        ("u1", "alice", "x", now),
    )
    conn.execute(
        "INSERT INTO files(id, user_id, original_name, stored_name, size, content_type, created_at, expires_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("f1", "u1", "a.txt", "stored", 1, "text/plain", now, None),
    )
    conn.execute(
        "INSERT INTO shares(id, file_id, token, created_at) VALUES (?,?,?,?)",
        ("s1", "f1", "tok", now),
    )
    conn.commit()
    conn.execute("DELETE FROM files WHERE id=?", ("f1",))
    conn.commit()
    assert conn.execute("SELECT COUNT(*) AS c FROM shares").fetchone()["c"] == 0
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
