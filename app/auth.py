import hashlib
import hmac
import secrets
from typing import Annotated, Iterator

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.db import connect, get_db, utcnow

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SESSION_COOKIE = "session"

Username = Annotated[str, Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]


class Credentials(BaseModel):
    username: Username
    password: Password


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


def create_session(conn, user_id: str, ttl_seconds: int) -> str:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    conn.execute(
        "INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
        (_token_hash(token), user_id, now, now + ttl_seconds),
    )
    conn.commit()
    return token


def get_current_user(request: Request, conn=Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")
    row = conn.execute(
        "SELECT u.id, u.username FROM sessions s JOIN users u ON u.id = s.user_id"
        " WHERE s.token_hash = ? AND s.expires_at > ?",
        (_token_hash(token), utcnow()),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    return row


_DUMMY_HASH = hash_password("dummy-password-for-timing")


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=request.app.state.settings.session_expire_seconds,
        httponly=True,
        samesite="lax",
        path="/",
    )


router = APIRouter(prefix="/api/auth")


@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, response: Response, conn=Depends(get_db)):
    user_id = secrets.token_urlsafe(16)
    try:
        conn.execute(
            "INSERT INTO users(id, username, password_hash, created_at) VALUES (?,?,?,?)",
            (user_id, body.username, hash_password(body.password), utcnow()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="username taken") from None
    token = create_session(conn, user_id, request.app.state.settings.session_expire_seconds)
    _set_session_cookie(response, request, token)
    return {"username": body.username}


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, conn=Depends(get_db)):
    row = conn.execute(
        "SELECT id, username, password_hash FROM users WHERE username = ?", (body.username,)
    ).fetchone()
    if row is None:
        verify_password(body.password, _DUMMY_HASH)
        raise HTTPException(status_code=401, detail="invalid credentials")
    if not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="invalid credentials")
    token = create_session(conn, row["id"], request.app.state.settings.session_expire_seconds)
    _set_session_cookie(response, request, token)
    return {"username": row["username"]}


@router.post("/logout", status_code=204)
def logout(request: Request, conn=Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
        conn.commit()
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/me")
def me(user=Depends(get_current_user)):
    return {"username": user["username"]}
