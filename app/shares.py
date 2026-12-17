import html
import secrets
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from app.audit import log_action
from app.auth import get_current_user, hash_password, verify_password
from app.db import get_db, utcnow
from app.files import attachment_disposition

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


def _format_size(size) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024


_LOGO_SVG = (
    "<svg viewBox=\"0 0 96 96\" width=\"24\" height=\"24\" role=\"img\" aria-label=\"File X\">"
    "<rect width=\"96\" height=\"96\" rx=\"22\" fill=\"#000000\"/>"
    "<path d=\"M25 20h18l28 56H53z\" fill=\"#ffffff\"/>"
    "<path d=\"M58 20h11L37 76H26z\" fill=\"#ffffff\"/></svg>"
)

_FILE_ICON_SVG = (
    "<svg viewBox=\"0 0 24 24\" width=\"28\" height=\"28\" fill=\"none\" stroke=\"currentColor\""
    " stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">"
    "<path d=\"M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z\"/>"
    "<path d=\"M14 3v5h5\"/></svg>"
)

_DOWNLOAD_ICON_SVG = (
    "<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" stroke=\"currentColor\""
    " stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">"
    "<path d=\"M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4\"/>"
    "<path d=\"M7 10l5 5 5-5\"/><path d=\"M12 15V3\"/></svg>"
)

_ALERT_ICON_SVG = (
    "<svg viewBox=\"0 0 24 24\" width=\"26\" height=\"26\" fill=\"none\" stroke=\"currentColor\""
    " stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">"
    "<path d=\"M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z\"/>"
    "<path d=\"M12 9v4\"/><path d=\"M12 17h.01\"/></svg>"
)

_ALERT_ICON_SM_SVG = (
    "<svg viewBox=\"0 0 24 24\" width=\"16\" height=\"16\" fill=\"none\" stroke=\"currentColor\""
    " stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">"
    "<path d=\"M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z\"/>"
    "<path d=\"M12 9v4\"/><path d=\"M12 17h.01\"/></svg>"
)


def _page(title: str, body: str, status_code: int = 200) -> HTMLResponse:
    brand = f"<p class=\"brand\">{_LOGO_SVG}<span>File X</span></p>"
    html_doc = (
        "<!doctype html><html lang=\"zh\"><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<meta name=\"robots\" content=\"noindex\">"
        "<link rel=\"icon\" href=\"/static/favicon.svg\" type=\"image/svg+xml\">"
        "<link rel=\"stylesheet\" href=\"/static/share.css\">"
        f"<title>{title}</title>"
        f"<main class=\"card\">{brand}{body}</main>"
    )
    return HTMLResponse(html_doc, status_code=status_code)


def _error_page(state: str) -> HTMLResponse:
    text = html.escape(STATE_TEXTS[state])
    body = f"<div class=\"icon-badge\">{_ALERT_ICON_SVG}</div><h1 class=\"title\">{text}</h1>"
    return _page(text, body, status_code=410)


def _password_form(token_escaped: str, autofocus: bool = False) -> str:
    focus = " autofocus" if autofocus else ""
    return (
        f"<form method=\"post\" action=\"/s/{token_escaped}/download\">"
        f"<label class=\"field\">访问密码 <input type=\"password\" name=\"password\" required{focus}></label>"
        f"<button type=\"submit\" class=\"btn\">{_DOWNLOAD_ICON_SVG}下载</button></form>"
    )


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


@router.get("/api/shares")
def list_shares(user=Depends(get_current_user), conn=Depends(get_db)):
    now = utcnow()
    rows = conn.execute(
        "SELECT s.id, s.token, s.created_at, s.expires_at, s.max_downloads, s.download_count,"
        " CASE WHEN s.password_hash IS NOT NULL THEN 1 ELSE 0 END AS has_password,"
        " f.id AS file_id, f.original_name, f.size, f.content_type, f.folder_id"
        " FROM shares s JOIN files f ON f.id = s.file_id"
        " WHERE f.user_id = ? AND s.revoked_at IS NULL"
        " AND (s.expires_at IS NULL OR s.expires_at > ?)"
        " AND (f.expires_at IS NULL OR f.expires_at > ?)"
        " AND (s.max_downloads IS NULL OR s.download_count < s.max_downloads)"
        " ORDER BY s.created_at DESC, s.id DESC",
        (user["id"], now, now),
    ).fetchall()
    return [dict(row) for row in rows]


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
        f"<p class=\"countdown\">剩余时间: <span id=\"share-countdown\" data-expires=\"{share['expires_at']}\"></span></p>"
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
    meta = _format_size(file["size"])
    if share["max_downloads"] is not None:
        meta += f" · 已下载 {share['download_count']}/{share['max_downloads']} 次"
    if share["password_hash"]:
        action = _password_form(token_escaped)
    else:
        action = f"<a class=\"btn\" href=\"/s/{token_escaped}/download\">{_DOWNLOAD_ICON_SVG}下载</a>"
    body = (
        f"<div class=\"file\"><span class=\"file-icon\">{_FILE_ICON_SVG}</span>"
        f"<h1 class=\"file-name\">{name}</h1><p class=\"file-meta\">{meta}</p></div>"
        f"{action}{_countdown_html(share)}"
    )
    return _page(name, body)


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
        headers={"Content-Disposition": attachment_disposition(file["original_name"])},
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
            f"<p class=\"alert\" role=\"alert\">{_ALERT_ICON_SM_SVG}访问密码错误</p>"
            f"{_password_form(token_escaped, autofocus=True)}"
        )
        return _page(name, body, status_code=403)
    return _serve_share(share, file, request, conn)
