from app.config import Settings, load_settings
from app.db import connect, init_db, utcnow


def cleanup_once(settings: Settings, now: int | None = None) -> dict[str, int]:
    now = utcnow() if now is None else now
    conn = connect(settings.data_dir / "fileops.db")
    try:
        init_db(conn)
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
        conn.commit()
        return {"files": len(rows), "shares": share_count}
    finally:
        conn.close()


def main() -> None:
    settings = load_settings()
    result = cleanup_once(settings)
    print(f"files={result['files']} shares={result['shares']}")


if __name__ == "__main__":
    main()
