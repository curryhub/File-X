import hashlib
import hmac
import logging
import secrets
from typing import Annotated

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.audit import log_action
from app.db import get_db, utcnow
from app.security import CSRF_COOKIE, ensure_csrf_cookie

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SESSION_COOKIE = "session"
REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"

logger = logging.getLogger(__name__)

Username = Annotated[str, Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")]


def _check_password_strength(value: str) -> str:
    if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
        raise ValueError("password must contain letters and digits")
    return value


class RegisterRequest(BaseModel):
    username: Username
    password: str = Field(min_length=10, max_length=128)
    activation_code: str | None = Field(default=None, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _check_password_strength(value)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangeUsernameRequest(BaseModel):
    username: Username


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return _check_password_strength(value)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, AttributeError):
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=len(expected)
    )
    return hmac.compare_digest(actual, expected)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_refresh_token(conn, user_id: str, ttl_seconds: int, impersonator_id: str | None = None) -> str:
    token = secrets.token_urlsafe(48)
    now = utcnow()
    conn.execute(
        "INSERT INTO refresh_tokens(token_hash, user_id, created_at, expires_at, impersonator_id)"
        " VALUES (?,?,?,?,?)",
        (_token_hash(token), user_id, now, now + ttl_seconds, impersonator_id),
    )
    conn.commit()
    return token


def create_session(
    conn,
    user_id: str,
    ttl_seconds: int,
    ip: str = "",
    user_agent: str = "",
    impersonator_id: str | None = None,
) -> str:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    conn.execute(
        "INSERT INTO sessions(token_hash, user_id, created_at, expires_at, ip, user_agent, impersonator_id)"
        " VALUES (?,?,?,?,?,?,?)",
        (_token_hash(token), user_id, now, now + ttl_seconds, ip, user_agent[:300], impersonator_id),
    )
    conn.commit()
    return token


def get_current_user(request: Request, conn=Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")
    row = conn.execute(
        "SELECT u.id, u.username, u.wipe_on_failure, u.is_admin, u.disabled,"
        " s.impersonator_id, imp.username AS impersonator_username"
        " FROM sessions s"
        " JOIN users u ON u.id = s.user_id"
        " LEFT JOIN users imp ON imp.id = s.impersonator_id"
        " WHERE s.token_hash = ? AND s.expires_at > ? AND u.disabled = 0",
        (_token_hash(token), utcnow()),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    return row


def require_admin(user=Depends(get_current_user)):
    if not user["is_admin"] or user["impersonator_id"]:
        raise HTTPException(status_code=403, detail="admin required")
    return user


_DUMMY_HASH = hash_password("dummy-password-for-timing")


def _bump_login_failure(conn, username: str) -> int:
    now = utcnow()
    conn.execute(
        "INSERT INTO login_failures(username, failed_count, updated_at) VALUES (?, 1, ?)"
        " ON CONFLICT(username) DO UPDATE SET"
        " failed_count = failed_count + 1, updated_at = excluded.updated_at",
        (username, now),
    )
    conn.commit()
    row = conn.execute(
        "SELECT failed_count FROM login_failures WHERE username = ?", (username,)
    ).fetchone()
    return row["failed_count"]


def wipe_user_data(conn, user_id: str, username: str, settings) -> int:
    rows = conn.execute("SELECT stored_name FROM files").fetchall()
    conn.execute("DELETE FROM folders")
    conn.execute("DELETE FROM files")
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM login_failures")
    conn.commit()
    for row in rows:
        try:
            (settings.storage_dir / row["stored_name"]).unlink()
        except FileNotFoundError:
            pass
    logger.warning("login wipe triggered_by=%s scope=all files=%d", username, len(rows))
    return len(rows)


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=request.app.state.settings.session_expire_seconds,
        httponly=True,
        samesite="lax",
        path="/",
        secure=request.app.state.settings.cookie_secure,
    )


def _set_refresh_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=request.app.state.settings.refresh_token_expire_seconds,
        httponly=True,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
        secure=request.app.state.settings.cookie_secure,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


def _issue_tokens(conn, request: Request, response: Response, user_id: str, impersonator_id: str | None = None) -> None:
    settings = request.app.state.settings
    ip = request.client.host if request and request.client else ""
    user_agent = request.headers.get("user-agent", "") if request else ""
    session_token = create_session(
        conn, user_id, settings.session_expire_seconds, ip=ip, user_agent=user_agent,
        impersonator_id=impersonator_id,
    )
    _set_session_cookie(response, request, session_token)
    refresh_token = create_refresh_token(
        conn, user_id, settings.refresh_token_expire_seconds, impersonator_id=impersonator_id
    )
    _set_refresh_cookie(response, request, refresh_token)


def _check_login_rate(conn, request: Request, settings) -> None:
    if settings.login_rate_limit <= 0:
        return
    ip = request.client.host if request.client else "unknown"
    now = utcnow()
    row = conn.execute(
        "SELECT window_start, count FROM login_rate WHERE ip = ?", (ip,)
    ).fetchone()
    if row is None or row["window_start"] <= now - settings.login_rate_window_seconds:
        conn.execute(
            "INSERT INTO login_rate(ip, window_start, count) VALUES (?,?,1)"
            " ON CONFLICT(ip) DO UPDATE SET window_start = excluded.window_start, count = 1",
            (ip, now),
        )
        conn.commit()
        return
    if row["count"] >= settings.login_rate_limit:
        raise HTTPException(status_code=429, detail="too many attempts")
    conn.execute(
        "UPDATE login_rate SET count = count + 1 WHERE ip = ?", (ip,)
    )
    conn.commit()


router = APIRouter(prefix="/api/auth")


@router.get("/csrf")
def csrf_token(request: Request):
    token = request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    response = JSONResponse({"csrf_token": token})
    ensure_csrf_cookie(request, response, token)
    return response


@router.get("/registration-info")
def registration_info(request: Request, conn=Depends(get_db)):
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    return {
        "needs_activation_code": bool(
            count > 0 and request.app.state.settings.require_activation_code
        )
    }


@router.post("/register", status_code=201)
def register(body: RegisterRequest, request: Request, response: Response, conn=Depends(get_db)):
    settings = request.app.state.settings
    user_id = secrets.token_urlsafe(16)
    now = utcnow()
    conn.execute("BEGIN IMMEDIATE")
    try:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        conn.execute(
            "INSERT INTO users(id, username, password_hash, created_at, is_admin)"
            " VALUES (?,?,?,?, CASE WHEN ? = 0 THEN 1 ELSE 0 END)",
            (user_id, body.username, hash_password(body.password), now, count),
        )
        needs_code = count > 0 and settings.require_activation_code
        if needs_code:
            code = (body.activation_code or "").strip()
            if not code:
                raise HTTPException(status_code=400, detail="activation code required")
            cur = conn.execute(
                "UPDATE activation_codes SET used_by = ?, used_at = ?"
                " WHERE code = ? AND used_by IS NULL"
                " AND (expires_at IS NULL OR expires_at > ?)",
                (user_id, now, code, now),
            )
            if cur.rowcount != 1:
                raise HTTPException(status_code=400, detail="invalid activation code")
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="username taken") from None
    except Exception:
        conn.rollback()
        raise
    conn.execute("DELETE FROM login_failures WHERE username = ?", (body.username,))
    conn.commit()
    _issue_tokens(conn, request, response, user_id)
    log_action(conn, request, {"id": user_id, "username": body.username}, "register")
    return {"username": body.username}


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response, conn=Depends(get_db)):
    settings = request.app.state.settings
    _check_login_rate(conn, request, settings)
    row = conn.execute(
        "SELECT id, username, password_hash, wipe_on_failure, disabled FROM users WHERE username = ?",
        (body.username,),
    ).fetchone()
    if row is None:
        verify_password(body.password, _DUMMY_HASH)
        _bump_login_failure(conn, body.username)
        log_action(conn, request, None, "login_failed", target=body.username)
        raise HTTPException(status_code=401, detail="invalid credentials")
    if row["disabled"] or not verify_password(body.password, row["password_hash"]):
        if not row["disabled"]:
            failures = _bump_login_failure(conn, body.username)
            if (
                settings.max_login_failures > 0
                and row["wipe_on_failure"]
                and failures >= settings.max_login_failures
            ):
                wiped = wipe_user_data(conn, row["id"], row["username"], settings)
                log_action(
                    conn, request, row, "login_wipe", detail=f"files={wiped}"
                )
        log_action(conn, request, row, "login_failed", target=body.username)
        raise HTTPException(status_code=401, detail="invalid credentials")
    conn.execute("DELETE FROM login_failures WHERE username = ?", (body.username,))
    conn.commit()
    old_token = request.cookies.get(SESSION_COOKIE)
    if old_token:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(old_token),))
    old_refresh = request.cookies.get(REFRESH_COOKIE)
    if old_refresh:
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE token_hash = ?",
            (utcnow(), _token_hash(old_refresh)),
        )
    conn.commit()
    _issue_tokens(conn, request, response, row["id"])
    log_action(conn, request, row, "login_success")
    return {"username": row["username"]}


@router.post("/refresh")
def refresh(request: Request, conn=Depends(get_db)):
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        response = JSONResponse({"detail": "invalid refresh token"}, status_code=401)
        _clear_auth_cookies(response)
        return response
    now = utcnow()
    token_hash = _token_hash(raw)
    row = conn.execute(
        "SELECT u.id, u.username, rt.impersonator_id FROM refresh_tokens rt JOIN users u ON u.id = rt.user_id"
        " WHERE rt.token_hash = ? AND rt.revoked_at IS NULL AND rt.expires_at > ?",
        (token_hash, now),
    ).fetchone()
    if row is None:
        response = JSONResponse({"detail": "invalid refresh token"}, status_code=401)
        _clear_auth_cookies(response)
        return response
    conn.execute(
        "UPDATE refresh_tokens SET revoked_at = ? WHERE token_hash = ?", (now, token_hash)
    )
    conn.commit()
    response = JSONResponse({"username": row["username"]})
    _issue_tokens(conn, request, response, row["id"], impersonator_id=row["impersonator_id"])
    log_action(conn, request, row, "token_refresh")
    return response


@router.post("/logout", status_code=204)
def logout(request: Request, conn=Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
    refresh_token = request.cookies.get(REFRESH_COOKIE)
    if refresh_token:
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE token_hash = ?",
            (utcnow(), _token_hash(refresh_token)),
        )
    if token or refresh_token:
        conn.commit()
        log_action(conn, request, None, "logout")
    response = Response(status_code=204)
    _clear_auth_cookies(response)
    return response


@router.get("/me")
def me(user=Depends(get_current_user)):
    data = {"username": user["username"], "is_admin": bool(user["is_admin"])}
    if user["impersonator_id"]:
        data["impersonated"] = True
        data["impersonator"] = user["impersonator_username"]
    return data


@router.post("/stop-impersonating")
def stop_impersonating(request: Request, response: Response, conn=Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")
    token_hash = _token_hash(token)
    now = utcnow()
    row = conn.execute(
        "SELECT s.impersonator_id, u.username AS target_username FROM sessions s"
        " JOIN users u ON u.id = s.user_id"
        " WHERE s.token_hash = ? AND s.expires_at > ? AND u.disabled = 0",
        (token_hash, now),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    if not row["impersonator_id"]:
        raise HTTPException(status_code=400, detail="not impersonating")
    imp = conn.execute(
        "SELECT id, username, is_admin, disabled FROM users WHERE id = ?",
        (row["impersonator_id"],),
    ).fetchone()
    if imp is None or imp["disabled"] or not imp["is_admin"]:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        conn.commit()
        raise HTTPException(status_code=401, detail="impersonator unavailable")
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
    raw_refresh = request.cookies.get(REFRESH_COOKIE)
    if raw_refresh:
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE token_hash = ?",
            (now, _token_hash(raw_refresh)),
        )
    conn.commit()
    _issue_tokens(conn, request, response, imp["id"])
    log_action(
        conn, request, {"id": imp["id"], "username": imp["username"]},
        "admin_stop_impersonate", target=row["target_username"],
    )
    return {"username": imp["username"]}


@router.post("/change-username")
def change_username(
    body: ChangeUsernameRequest,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    if body.username == user["username"]:
        return {"username": user["username"]}
    try:
        conn.execute(
            "UPDATE users SET username = ? WHERE id = ?", (body.username, user["id"])
        )
        conn.execute(
            "DELETE FROM login_failures WHERE username IN (?, ?)",
            (user["username"], body.username),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="username taken") from None
    log_action(conn, request, {"id": user["id"], "username": body.username}, "change_username", detail=user["username"])
    return {"username": body.username}


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    row = conn.execute(
        "SELECT password_hash FROM users WHERE id = ?", (user["id"],)
    ).fetchone()
    if not verify_password(body.current_password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="invalid current password")
    settings = request.app.state.settings
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (hash_password(body.new_password), user["id"]),
    )
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    conn.execute("DELETE FROM refresh_tokens WHERE user_id = ?", (user["id"],))
    conn.execute("DELETE FROM login_failures WHERE username = ?", (user["username"],))
    conn.commit()
    _issue_tokens(conn, request, response, user["id"])
    log_action(conn, request, user, "change_password")
    return {"username": user["username"]}


@router.get("/sessions")
def list_sessions(request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    current = request.cookies.get(SESSION_COOKIE)
    current_hash = _token_hash(current) if current else ""
    rows = conn.execute(
        "SELECT token_hash, created_at, expires_at, ip, user_agent FROM sessions"
        " WHERE user_id = ? AND expires_at > ? ORDER BY created_at DESC",
        (user["id"], utcnow()),
    ).fetchall()
    return [
        {
            "id": row["token_hash"][:12],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "ip": row["ip"] or "",
            "user_agent": row["user_agent"] or "",
            "current": row["token_hash"] == current_hash,
        }
        for row in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(
    session_id: str,
    request: Request,
    response: Response,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    rows = conn.execute(
        "SELECT token_hash FROM sessions WHERE user_id = ? AND substr(token_hash, 1, 12) = ?",
        (user["id"], session_id),
    ).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="not found")
    for row in rows:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (row["token_hash"],))
    conn.commit()
    current = request.cookies.get(SESSION_COOKIE)
    if current and _token_hash(current) in {row["token_hash"] for row in rows}:
        _clear_auth_cookies(response)
    return Response(status_code=204)


@router.post("/sessions/revoke-others")
def revoke_other_sessions(request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    current = request.cookies.get(SESSION_COOKIE)
    current_hash = _token_hash(current) if current else ""
    cur = conn.execute(
        "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
        (user["id"], current_hash),
    )
    cur2 = conn.execute(
        "DELETE FROM refresh_tokens WHERE user_id = ? AND token_hash != ?",
        (user["id"], _token_hash(request.cookies.get(REFRESH_COOKIE, ""))),
    )
    conn.commit()
    log_action(conn, request, user, "revoke_other_sessions", detail=f"revoked={cur.rowcount}")
    return {"revoked": cur.rowcount, "refresh_revoked": cur2.rowcount}
