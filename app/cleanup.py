import logging
import os

from app.config import Settings, load_settings
from app.db import connect, init_db, utcnow

logger = logging.getLogger(__name__)
STALE_TEMP_SECONDS = 86400
LOGIN_FAILURE_WINDOW_SECONDS = 30 * 86400
ORPHAN_GRACE_SECONDS = 3600


def _sweep_stale_temp_files(settings: Settings, now: int) -> None:
    for path in settings.storage_dir.glob(".tmp-*"):
        try:
            if path.stat().st_mtime <= now - STALE_TEMP_SECONDS:
                path.unlink()
        except OSError:
            pass


def cleanup_once(settings: Settings, now: int | None = None) -> dict[str, int]:
    now = utcnow() if now is None else now
    conn = connect(settings.data_dir / "file-x.db")
    try:
        init_db(conn)
        _sweep_stale_temp_files(settings, now)
        rows = conn.execute(
            "SELECT id, stored_name FROM files WHERE expires_at IS NOT NULL AND expires_at <= ?",
            (now,),
        ).fetchall()
        for row in rows:
            try:
                (settings.storage_dir / row["stored_name"]).unlink()
            except FileNotFoundError:
                pass
        if rows:
            conn.executemany("DELETE FROM files WHERE id = ?", [(row["id"],) for row in rows])
        cur = conn.execute(
            "DELETE FROM shares WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,)
        )
        share_count = cur.rowcount
        conn.execute(
            "DELETE FROM login_failures WHERE updated_at < ?",
            (now - LOGIN_FAILURE_WINDOW_SECONDS,),
        )
        conn.execute("DELETE FROM refresh_tokens WHERE expires_at <= ?", (now,))
        conn.commit()
        referenced = {
            row["stored_name"] for row in conn.execute("SELECT stored_name FROM files")
        }
        for path in settings.storage_dir.iterdir():
            if not path.is_file() or path.name in referenced:
                continue
            if path.name.startswith(".tmp-"):
                continue
            try:
                if path.stat().st_mtime <= now - ORPHAN_GRACE_SECONDS:
                    path.unlink()
            except OSError:
                pass
        result = {"files": len(rows), "shares": share_count}
        logger.info("cleanup removed files=%d shares=%d", result["files"], result["shares"])
        return result
    finally:
        conn.close()


def main() -> None:
    settings = load_settings()
    result = cleanup_once(settings)
    print(f"files={result['files']} shares={result['shares']}")


if __name__ == "__main__":
    main()
