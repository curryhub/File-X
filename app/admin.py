import os

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, StrictBool

from app.auth import require_admin
from app.db import get_db, utcnow

router = APIRouter(prefix="/api/admin")


class AdminUserUpdate(BaseModel):
    is_admin: StrictBool


@router.get("/users")
def list_users(admin=Depends(require_admin), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT u.id, u.username, u.is_admin, u.created_at,"
        " (SELECT COUNT(*) FROM files f WHERE f.user_id = u.id) AS file_count,"
        " (SELECT COUNT(*) FROM folders fo WHERE fo.user_id = u.id) AS folder_count"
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
        }
        for row in rows
    ]


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    body: AdminUserUpdate,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    target = conn.execute(
        "SELECT id, username, is_admin, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="not found")
    if target["id"] == admin["id"] and not body.is_admin:
        raise HTTPException(status_code=400, detail="cannot demote yourself")
    conn.execute(
        "UPDATE users SET is_admin = ? WHERE id = ?",
        (1 if body.is_admin else 0, user_id),
    )
    conn.commit()
    return {
        "id": target["id"],
        "username": target["username"],
        "is_admin": bool(body.is_admin),
        "created_at": target["created_at"],
    }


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


@router.get("/files")
def list_all_files(
    user_id: str | None = None,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    if user_id:
        rows = conn.execute(
            "SELECT f.id, f.user_id, u.username, f.folder_id, f.original_name, f.size,"
            " f.content_type, f.created_at, f.expires_at"
            " FROM files f JOIN users u ON u.id = f.user_id"
            " WHERE f.user_id = ? ORDER BY f.created_at DESC, f.id DESC",
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT f.id, f.user_id, u.username, f.folder_id, f.original_name, f.size,"
            " f.content_type, f.created_at, f.expires_at"
            " FROM files f JOIN users u ON u.id = f.user_id"
            " ORDER BY f.created_at DESC, f.id DESC"
        ).fetchall()
    return [
        {
            "id": row["id"],
            "user_id": row["user_id"],
            "username": row["username"],
            "folder_id": row["folder_id"],
            "original_name": row["original_name"],
            "size": row["size"],
            "content_type": row["content_type"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
        }
        for row in rows
    ]


@router.delete("/files/{file_id}", status_code=204)
def delete_any_file(
    file_id: str,
    request: Request,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    row = conn.execute(
        "SELECT id, stored_name FROM files WHERE id = ?", (file_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
    conn.commit()
    try:
        os.unlink(request.app.state.settings.storage_dir / row["stored_name"])
    except FileNotFoundError:
        pass
    return Response(status_code=204)
