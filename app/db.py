import os
import sqlite3
import time
from pathlib import Path

from fastapi import Request

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    wipe_on_failure INTEGER NOT NULL DEFAULT 1,
    is_admin INTEGER NOT NULL DEFAULT 0,
    disabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    ip TEXT,
    user_agent TEXT,
    impersonator_id TEXT
);
CREATE TABLE IF NOT EXISTS folders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    parent_id TEXT REFERENCES folders(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    folder_id TEXT REFERENCES folders(id) ON DELETE CASCADE,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL,
    size INTEGER NOT NULL,
    content_type TEXT,
    created_at INTEGER NOT NULL,
    expires_at INTEGER
);
CREATE TABLE IF NOT EXISTS shares (
    id TEXT PRIMARY KEY,
    file_id TEXT NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    token TEXT UNIQUE NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER,
    max_downloads INTEGER,
    download_count INTEGER NOT NULL DEFAULT 0,
    revoked_at INTEGER,
    password_hash TEXT
);
CREATE TABLE IF NOT EXISTS refresh_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at INTEGER,
    impersonator_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON refresh_tokens(user_id);
CREATE TABLE IF NOT EXISTS activation_codes (
    code TEXT PRIMARY KEY,
    created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    created_at INTEGER NOT NULL,
    used_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    used_at INTEGER,
    expires_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_activation_codes_created ON activation_codes(created_at);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    username TEXT,
    action TEXT NOT NULL,
    target TEXT,
    detail TEXT,
    ip TEXT,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at);
CREATE TABLE IF NOT EXISTS login_rate (
    ip TEXT PRIMARY KEY,
    window_start INTEGER NOT NULL,
    count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (
    username TEXT PRIMARY KEY,
    failed_count INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_folders_user ON folders(user_id);
CREATE INDEX IF NOT EXISTS idx_folders_parent ON folders(parent_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_folders_unique ON folders(user_id, COALESCE(parent_id, ''), name);
CREATE INDEX IF NOT EXISTS idx_files_user ON files(user_id);
CREATE INDEX IF NOT EXISTS idx_files_expires ON files(expires_at);
CREATE INDEX IF NOT EXISTS idx_shares_file ON shares(file_id);
CREATE INDEX IF NOT EXISTS idx_shares_expires ON shares(expires_at);
"""


def utcnow() -> int:
    return int(time.time())


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "wipe_on_failure" not in user_columns:
        conn.execute(
            "ALTER TABLE users ADD COLUMN wipe_on_failure INTEGER NOT NULL DEFAULT 1"
        )
    if "is_admin" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0")
    if "disabled" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0")
    share_columns = {row["name"] for row in conn.execute("PRAGMA table_info(shares)")}
    if "password_hash" not in share_columns:
        conn.execute("ALTER TABLE shares ADD COLUMN password_hash TEXT")
    code_columns = {row["name"] for row in conn.execute("PRAGMA table_info(activation_codes)")}
    if "expires_at" not in code_columns:
        conn.execute("ALTER TABLE activation_codes ADD COLUMN expires_at INTEGER")
    session_columns = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "ip" not in session_columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN ip TEXT")
    if "user_agent" not in session_columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN user_agent TEXT")
    if "impersonator_id" not in session_columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN impersonator_id TEXT")
    refresh_columns = {row["name"] for row in conn.execute("PRAGMA table_info(refresh_tokens)")}
    if "impersonator_id" not in refresh_columns:
        conn.execute("ALTER TABLE refresh_tokens ADD COLUMN impersonator_id TEXT")
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(files)")}
    if "folder_id" not in columns:
        conn.execute(
            "ALTER TABLE files ADD COLUMN folder_id TEXT REFERENCES folders(id) ON DELETE CASCADE"
        )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_files_folder ON files(folder_id)")
    has_admin = conn.execute("SELECT 1 FROM users WHERE is_admin = 1 LIMIT 1").fetchone()
    if has_admin is None:
        first = conn.execute(
            "SELECT id FROM users ORDER BY created_at, id LIMIT 1"
        ).fetchone()
        if first is not None:
            conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (first["id"],))
    conn.commit()
    row = conn.execute("PRAGMA database_list").fetchone()
    if row is not None and row[2]:
        for suffix in ("", "-wal", "-shm"):
            path = Path(f"{row[2]}{suffix}")
            if path.exists():
                os.chmod(path, 0o600)


def get_db(request: "Request"):
    settings = request.app.state.settings
    conn = connect(settings.data_dir / "file-x.db")
    try:
        yield conn
    finally:
        conn.close()
