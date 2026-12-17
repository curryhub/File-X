import logging
import os
import secrets
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, StrictBool, field_validator

from app.audit import log_action
from app.auth import (
    REFRESH_COOKIE,
    SESSION_COOKIE,
    Username,
    _check_password_strength,
    _issue_tokens,
    _token_hash,
    hash_password,
    require_admin,
)
from app.db import get_db, utcnow

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin")


class AdminUserCreate(BaseModel):
    username: Username
    password: str = Field(min_length=10, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _check_password_strength(value)


class AdminUserUpdate(BaseModel):
    disabled: StrictBool


class AdminResetPassword(BaseModel):
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return _check_password_strength(value)


class ActivationCodeCreate(BaseModel):
    count: int = Field(default=1, ge=1, le=50)
    expires_in_seconds: int | None = Field(default=None, ge=0)


def _serialize_user(row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "is_admin": bool(row["is_admin"]),
        "disabled": bool(row["disabled"]),
        "created_at": row["created_at"],
        "file_count": row["file_count"],
        "folder_count": row["folder_count"],
        "storage_bytes": row["storage_bytes"],
    }


@router.post("/users", status_code=201)
def create_user(
    body: AdminUserCreate,
    request: Request,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    user_id = secrets.token_urlsafe(16)
    now = utcnow()
    try:
        conn.execute(
            "INSERT INTO users(id, username, password_hash, created_at, is_admin, disabled)"
            " VALUES (?,?,?,?, 0, 0)",
            (user_id, body.username, hash_password(body.password), now),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="username taken") from None
    log_action(conn, request, admin, "admin_create_user", target=body.username)
    return {
        "id": user_id,
        "username": body.username,
        "is_admin": False,
        "disabled": False,
        "created_at": now,
    }


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    body: AdminUserUpdate,
    request: Request,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    target = conn.execute(
        "SELECT id, username, disabled FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="not found")
    if target["id"] == admin["id"] and body.disabled:
        raise HTTPException(status_code=400, detail="cannot disable yourself")
    conn.execute(
        "UPDATE users SET disabled = ? WHERE id = ?",
        (1 if body.disabled else 0, user_id),
    )
    if body.disabled:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM sessions WHERE impersonator_id = ?", (user_id,))
        conn.execute("DELETE FROM refresh_tokens WHERE impersonator_id = ?", (user_id,))
    conn.commit()
    log_action(
        conn,
        request,
        admin,
        "admin_disable_user" if body.disabled else "admin_enable_user",
        target=target["username"],
    )
    return {
        "id": target["id"],
        "username": target["username"],
        "disabled": bool(body.disabled),
    }


@router.post("/users/{user_id}/reset-password")
def reset_password(
    user_id: str,
    body: AdminResetPassword,
    request: Request,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    target = conn.execute(
        "SELECT id, username FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="not found")
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (hash_password(body.new_password), user_id),
    )
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM login_failures WHERE username = ?", (target["username"],))
    conn.commit()
    log_action(conn, request, admin, "admin_reset_password", target=target["username"])
    return {"username": target["username"]}


@router.post("/users/{user_id}/impersonate")
def impersonate_user(
    user_id: str,
    request: Request,
    response: Response,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    target = conn.execute(
        "SELECT id, username, is_admin, disabled FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if target is None:
        raise HTTPException(status_code=404, detail="not found")
    if target["id"] == admin["id"]:
        raise HTTPException(status_code=400, detail="cannot impersonate yourself")
    if target["is_admin"]:
        raise HTTPException(status_code=400, detail="cannot impersonate admin")
    if target["disabled"]:
        raise HTTPException(status_code=400, detail="user disabled")
    now = utcnow()
    old_token = request.cookies.get(SESSION_COOKIE)
    if old_token:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(old_token),))
    old_refresh = request.cookies.get(REFRESH_COOKIE)
    if old_refresh:
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE token_hash = ?",
            (now, _token_hash(old_refresh)),
        )
    conn.commit()
    _issue_tokens(conn, request, response, target["id"], impersonator_id=admin["id"])
    log_action(conn, request, admin, "admin_impersonate", target=target["username"])
    return {
        "username": target["username"],
        "impersonated": True,
        "impersonator": admin["username"],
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
    conn.execute("DELETE FROM sessions WHERE impersonator_id = ?", (user_id,))
    conn.execute("DELETE FROM refresh_tokens WHERE impersonator_id = ?", (user_id,))
    conn.execute("DELETE FROM login_failures WHERE username = ?", (target["username"],))
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    storage_dir = request.app.state.settings.storage_dir
    for row in rows:
        try:
            os.unlink(storage_dir / row["stored_name"])
        except OSError as exc:
            logger.warning("unlink failed: %s", exc)
    log_action(conn, request, admin, "admin_delete_user", target=target["username"])
    return Response(status_code=204)


@router.post("/activation-codes", status_code=201)
def create_activation_code(
    request: Request,
    body: ActivationCodeCreate | None = None,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    body = body or ActivationCodeCreate()
    now = utcnow()
    expires_at = (
        now + body.expires_in_seconds
        if body.expires_in_seconds is not None and body.expires_in_seconds > 0
        else None
    )
    codes = []
    for _ in range(body.count):
        code = secrets.token_urlsafe(12)
        conn.execute(
            "INSERT INTO activation_codes(code, created_by, created_at, expires_at)"
            " VALUES (?,?,?,?)",
            (code, admin["id"], now, expires_at),
        )
        codes.append({"code": code, "created_at": now, "expires_at": expires_at})
    conn.commit()
    log_action(
        conn, request, admin, "admin_generate_codes", detail=f"count={body.count}"
    )
    return {"code": codes[0]["code"], "codes": codes}


@router.get("/activation-codes")
def list_activation_codes(admin=Depends(require_admin), conn=Depends(get_db)):
    now = utcnow()
    rows = conn.execute(
        "SELECT ac.code, ac.created_at, ac.used_at, ac.expires_at,"
        " u.username AS used_by_username"
        " FROM activation_codes ac LEFT JOIN users u ON u.id = ac.used_by"
        " ORDER BY ac.created_at DESC, ac.code"
    ).fetchall()
    return [
        {
            "code": row["code"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "used": row["used_at"] is not None,
            "used_by": row["used_by_username"],
            "expired": row["expires_at"] is not None and row["expires_at"] <= now,
        }
        for row in rows
    ]


@router.delete("/activation-codes/{code}", status_code=204)
def delete_activation_code(
    code: str,
    request: Request,
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    row = conn.execute(
        "SELECT code FROM activation_codes WHERE code = ?", (code,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    conn.execute("DELETE FROM activation_codes WHERE code = ?", (code,))
    conn.commit()
    log_action(conn, request, admin, "admin_delete_code", target=code[:8])
    return Response(status_code=204)


@router.get("/users")
def list_users(admin=Depends(require_admin), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT u.id, u.username, u.is_admin, u.disabled, u.created_at,"
        " (SELECT COUNT(*) FROM files f WHERE f.user_id = u.id) AS file_count,"
        " (SELECT COUNT(*) FROM folders fo WHERE fo.user_id = u.id) AS folder_count,"
        " (SELECT COALESCE(SUM(f.size), 0) FROM files f WHERE f.user_id = u.id) AS storage_bytes"
        " FROM users u ORDER BY u.created_at, u.id"
    ).fetchall()
    return [_serialize_user(row) for row in rows]


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    admin=Depends(require_admin),
    conn=Depends(get_db),
):
    rows = conn.execute(
        "SELECT id, username, action, target, detail, ip, created_at FROM audit_logs"
        " ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]
