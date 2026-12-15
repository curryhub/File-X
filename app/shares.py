import html
import secrets
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from app.audit import log_action
from app.auth import get_current_user, hash_password, verify_password
from app.db import get_db, utcnow

STATE_TEXTS = {
    "not_found": "链接不存在",
    "revoked": "分享已取消",
    "link_expired": "链接已过期",
    "file_expired": "文件已过期",
    "exhausted": "下载次数已用尽",
}


class ShareCreate(BaseModel):
    expires_in_seconds: int | None = None
    max_downloads: int | None = None
    password: str | None = Field(default=None, max_length=128)


def _serialize(share) -> dict:
    return {
        "id": share["id"],
        "file_id": share["file_id"],
        "token": share["token"],
        "created_at": share["created_at"],
        "expires_at": share["expires_at"],
        "max_downloads": share["max_downloads"],
        "download_count": share["download_count"],
        "has_password": bool(share["password_hash"]),
    }


def _resolve(conn, token: str, now: int):
    share = conn.execute("SELECT * FROM shares WHERE token = ?", (token,)).fetchone()
    if share is None:
        return None, None, "not_found"
    if share["revoked_at"] is not None:
        return share, None, "revoked"
    if share["expires_at"] is not None and share["expires_at"] <= now:
        return share, None, "link_expired"
    file = conn.execute("SELECT * FROM files WHERE id = ?", (share["file_id"],)).fetchone()
    if file is None or (file["expires_at"] is not None and file["expires_at"] <= now):
        return share, file, "file_expired"
    if share["max_downloads"] is not None and share["download_count"] >= share["max_downloads"]:
        return share, file, "exhausted"
    return share, file, None


def _error_page(state: str) -> HTMLResponse:
    text = html.escape(STATE_TEXTS[state])
    body = f"<!doctype html><html lang=\"zh\"><meta charset=\"utf-8\"><title>{text}</title><body><p>{text}</p></body></html>"
    return HTMLResponse(body, status_code=410)


router = APIRouter()


@router.post("/api/files/{file_id}/shares", status_code=201)
def create_share(
    file_id: str,
    request: Request,
    body: ShareCreate | None = None,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    body = body or ShareCreate()
    if body.expires_in_seconds is not None and body.expires_in_seconds < 0:
        raise HTTPException(status_code=422, detail="expires_in_seconds must be >= 0")
    if body.max_downloads is not None and body.max_downloads <= 0:
        raise HTTPException(status_code=422, detail="max_downloads must be > 0")
    now = utcnow()
    file = conn.execute(
        "SELECT * FROM files WHERE id = ? AND user_id = ?", (file_id, user["id"])
    ).fetchone()
    if file is None or (file["expires_at"] is not None and file["expires_at"] <= now):
        raise HTTPException(status_code=404, detail="not found")
    share_id = uuid.uuid4().hex
    token = secrets.token_urlsafe(24)
    expires_at = now + body.expires_in_seconds if body.expires_in_seconds else None
    password = (body.password or "").strip()
    password_hash = hash_password(password) if password else None
    conn.execute(
        "INSERT INTO shares(id, file_id, token, created_at, expires_at, max_downloads, password_hash)"
        " VALUES (?,?,?,?,?,?,?)",
        (share_id, file_id, token, now, expires_at, body.max_downloads, password_hash),
    )
    conn.commit()
    share = conn.execute("SELECT * FROM shares WHERE id = ?", (share_id,)).fetchone()
    log_action(conn, request, user, "share_create", target=file_id, detail="password=1" if password else "")
    return _serialize(share)


@router.delete("/api/shares/{share_id}", status_code=204)
def revoke_share(
    share_id: str,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    row = conn.execute(
        "SELECT s.id FROM shares s JOIN files f ON f.id = s.file_id WHERE s.id = ? AND f.user_id = ?",
        (share_id, user["id"]),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    conn.execute("UPDATE shares SET revoked_at = ? WHERE id = ?", (utcnow(), share_id))
    conn.commit()
    log_action(conn, request, user, "share_revoke", target=share_id)
    return Response(status_code=204)


def _countdown_html(share) -> str:
    if share["expires_at"] is None:
        return ""
    return (
        f"<p>剩余时间: <span id=\"share-countdown\" data-expires=\"{share['expires_at']}\"></span></p>"
        "<script src=\"/static/share-countdown.js\" defer></script>"
    )


@router.get("/s/{token}")
def share_page(token: str, conn=Depends(get_db)):
    now = utcnow()
    share, file, state = _resolve(conn, token, now)
    if state is not None:
        return _error_page(state)
    name = html.escape(file["original_name"])
    token_escaped = html.escape(token)
    if share["password_hash"]:
        action = (
            f"<form method=\"post\" action=\"/s/{token_escaped}/download\">"
            "<label>访问密码 <input type=\"password\" name=\"password\" required></label>"
            "<button type=\"submit\">下载</button></form>"
        )
    else:
        action = f"<a href=\"/s/{token_escaped}/download\">下载</a>"
    body = (
        "<!doctype html><html lang=\"zh\"><meta charset=\"utf-8\">"
        f"<title>{name}</title><body>"
        f"<h1>{name}</h1><p>{file['size']} B</p>"
        f"{action}{_countdown_html(share)}"
        "</body></html>"
    )
    return HTMLResponse(body)


def _serve_share(share, file, request, conn):
    path = request.app.state.settings.storage_dir / file["stored_name"]
    if not path.is_file():
        raise HTTPException(status_code=410, detail="file_expired")
    cur = conn.execute(
        "UPDATE shares SET download_count = download_count + 1"
        " WHERE id = ? AND (max_downloads IS NULL OR download_count < max_downloads)",
        (share["id"],),
    )
    if cur.rowcount != 1:
        conn.rollback()
        raise HTTPException(status_code=410, detail="exhausted")
    conn.commit()
    return FileResponse(
        path,
        media_type=file["content_type"] or "application/octet-stream",
        filename=file["original_name"],
    )


@router.get("/s/{token}/download")
def share_download(token: str, request: Request, conn=Depends(get_db)):
    now = utcnow()
    share, file, state = _resolve(conn, token, now)
    if state is not None:
        raise HTTPException(status_code=410, detail=state)
    if share["password_hash"]:
        raise HTTPException(status_code=403, detail="password required")
    return _serve_share(share, file, request, conn)


@router.post("/s/{token}/download")
def share_download_with_password(
    token: str,
    request: Request,
    password: str = Form(""),
    conn=Depends(get_db),
):
    now = utcnow()
    share, file, state = _resolve(conn, token, now)
    if state is not None:
        raise HTTPException(status_code=410, detail=state)
    if share["password_hash"] and not verify_password(password, share["password_hash"]):
        name = html.escape(file["original_name"])
        token_escaped = html.escape(token)
        body = (
            "<!doctype html><html lang=\"zh\"><meta charset=\"utf-8\">"
            f"<title>{name}</title><body><p>访问密码错误</p>"
            f"<form method=\"post\" action=\"/s/{token_escaped}/download\">"
            "<label>访问密码 <input type=\"password\" name=\"password\" required></label>"
            "<button type=\"submit\">下载</button></form></body></html>"
        )
        return HTMLResponse(body, status_code=403)
    return _serve_share(share, file, request, conn)
