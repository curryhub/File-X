import os

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.auth import require_admin
from app.db import get_db

router = APIRouter(prefix="/api/admin")


@router.get("/users")
def list_users(admin=Depends(require_admin), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT u.id, u.username, u.is_admin, u.created_at,"
        " (SELECT COUNT(*) FROM files f WHERE f.user_id = u.id) AS file_count,"
        " (SELECT COUNT(*) FROM folders fo WHERE fo.user_id = u.id) AS folder_count,"
        " (SELECT COALESCE(SUM(f.size), 0) FROM files f WHERE f.user_id = u.id) AS storage_bytes"
        " FROM users u ORDER BY u.created_at, u.id"
    ).fetchall()
    return [
        {
            "id": row["id"],
            "username": row["username"],
            "is_admin": bool(row["is_admin"]),
            "created_at": row["created_at"],
            "file_count": row["file_count"],
            "folder_count": row["folder_count"],
            "storage_bytes": row["storage_bytes"],
        }
        for row in rows
    ]


@router.delete("/users/{user_id}", status_code=204)
def delete_user(
    user_id: str,
    request: Request,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    target = conn.execute(
        "SELECT id, username FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="not found")
    if target["id"] == admin["id"]:
        raise HTTPException(status_code=400, detail="cannot delete yourself")
    rows = conn.execute(
        "SELECT stored_name FROM files WHERE user_id = ?", (user_id,)
    ).fetchall()
    conn.execute("DELETE FROM folders WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM files WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM login_failures WHERE username = ?", (target["username"],))
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    storage_dir = request.app.state.settings.storage_dir
    for row in rows:
        try:
            os.unlink(storage_dir / row["stored_name"])
        except FileNotFoundError:
            pass
    return Response(status_code=204)
