import os
import secrets
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from app.auth import Username, _check_password_strength, hash_password, require_admin
from app.db import get_db, utcnow

router = APIRouter(prefix="/api/admin")


class AdminUserCreate(BaseModel):
    username: Username
    password: str = Field(min_length=10, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _check_password_strength(value)


@router.post("/users", status_code=201)
def create_user(body: AdminUserCreate, admin=Depends(require_admin), conn=Depends(get_db)):
    user_id = secrets.token_urlsafe(16)
    now = utcnow()
    try:
        conn.execute(
            "INSERT INTO users(id, username, password_hash, created_at, is_admin)"
            " VALUES (?,?,?,?, 0)",
            (user_id, body.username, hash_password(body.password), now),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="username taken") from None
    return {
        "id": user_id,
        "username": body.username,
        "is_admin": False,
        "created_at": now,
    }


@router.post("/activation-codes", status_code=201)
def create_activation_code(admin=Depends(require_admin), conn=Depends(get_db)):
    code = secrets.token_urlsafe(12)
    now = utcnow()
    conn.execute(
        "INSERT INTO activation_codes(code, created_by, created_at) VALUES (?,?,?)",
        (code, admin["id"], now),
    )
    conn.commit()
    return {"code": code, "created_at": now}


@router.get("/activation-codes")
def list_activation_codes(admin=Depends(require_admin), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT ac.code, ac.created_at, ac.used_at, u.username AS used_by_username"
        " FROM activation_codes ac LEFT JOIN users u ON u.id = ac.used_by"
        " ORDER BY ac.created_at DESC, ac.code"
    ).fetchall()
    return [
        {
            "code": row["code"],
            "created_at": row["created_at"],
            "used": row["used_at"] is not None,
            "used_by": row["used_by_username"],
        }
        for row in rows
    ]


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
