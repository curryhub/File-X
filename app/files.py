import logging
import os
import shutil
import sqlite3
import tempfile
import unicodedata
import uuid
import zipfile
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.audit import log_action
from app.auth import get_current_user
from app.db import get_db, utcnow

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024
MAX_FILENAME_LENGTH = 200
MAX_FOLDER_DEPTH = 20

router = APIRouter(prefix="/api/files")


def _serialize_file(conn, row, now: int) -> dict:
    shares = conn.execute(
        "SELECT id, token, expires_at, max_downloads, download_count, created_at,"
        " CASE WHEN password_hash IS NOT NULL THEN 1 ELSE 0 END AS has_password"
        " FROM shares"
        " WHERE file_id = ? AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)"
        " ORDER BY created_at DESC",
        (row["id"], now),
    ).fetchall()
    return {
        "id": row["id"],
        "original_name": row["original_name"],
        "size": row["size"],
        "content_type": row["content_type"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "folder_id": row["folder_id"],
        "shares": [dict(s) for s in shares],
    }


def recover_filename(name: str) -> str:
    try:
        return name.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def check_quota(conn, user_id: str, extra_bytes: int, settings) -> None:
    if settings.user_storage_quota <= 0:
        return
    used = conn.execute(
        "SELECT COALESCE(SUM(size), 0) FROM files WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    if used + extra_bytes > settings.user_storage_quota:
        raise HTTPException(status_code=413, detail="quota exceeded")


def sanitize_filename(name: str) -> str:
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ord(ch) >= 32 and ord(ch) != 127).strip()
    if name in ("", ".", ".."):
        return "unnamed"
    if len(name) > MAX_FILENAME_LENGTH:
        suffix = Path(name).suffix
        if len(suffix) > 20:
            suffix = ""
        name = name[: MAX_FILENAME_LENGTH - len(suffix)] + suffix
    return name


def attachment_disposition(name: str) -> str:
    fallback = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    fallback = "".join("_" if ch in '"\\' else ch for ch in fallback if ord(ch) >= 32 and ord(ch) != 127).strip()
    if not fallback or fallback.startswith("."):
        fallback = "download" + fallback
    quoted = quote(name)
    if quoted == name:
        return f'attachment; filename="{fallback}"'
    return f'attachment; filename="{fallback}"; filename*=utf-8\'\'{quoted}'


def _owned_folder_or_404(conn, folder_id: str, user_id: str):
    row = conn.execute(
        "SELECT id FROM folders WHERE id = ? AND user_id = ?", (folder_id, user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return row


@router.get("")
def list_files(folder_id: str | None = None, user=Depends(get_current_user), conn=Depends(get_db)):
    now = utcnow()
    if folder_id:
        _owned_folder_or_404(conn, folder_id, user["id"])
        rows = conn.execute(
            "SELECT id, original_name, size, content_type, created_at, expires_at, folder_id FROM files"
            " WHERE user_id = ? AND folder_id = ? AND (expires_at IS NULL OR expires_at > ?)"
            " ORDER BY created_at DESC, id DESC",
            (user["id"], folder_id, now),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, original_name, size, content_type, created_at, expires_at, folder_id FROM files"
            " WHERE user_id = ? AND folder_id IS NULL AND (expires_at IS NULL OR expires_at > ?)"
            " ORDER BY created_at DESC, id DESC",
            (user["id"], now),
        ).fetchall()
    return [_serialize_file(conn, row, now) for row in rows]


@router.post("", status_code=201)
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    expires_in_seconds: Annotated[int | None, Form()] = None,
    folder_id: Annotated[str | None, Form()] = None,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    settings = request.app.state.settings
    if expires_in_seconds is not None and expires_in_seconds < 0:
        raise HTTPException(status_code=422, detail="expires_in_seconds must be >= 0")
    target_folder = folder_id or None
    if target_folder:
        _owned_folder_or_404(conn, target_folder, user["id"])
    ttl = expires_in_seconds if expires_in_seconds is not None else settings.default_expire_seconds
    now = utcnow()
    expires_at = now + ttl if ttl > 0 else None

    original_name = sanitize_filename(recover_filename(file.filename or "unnamed"))
    stored_name = uuid.uuid4().hex
    tmp_path = None
    total = 0
    try:
        with tempfile.NamedTemporaryFile(prefix=".tmp-", dir=settings.storage_dir, delete=False) as tmp:
            tmp_path = tmp.name
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > settings.max_upload_size:
                    raise HTTPException(status_code=413, detail="file too large")
                await run_in_threadpool(tmp.write, chunk)
        await run_in_threadpool(os.replace, tmp_path, settings.storage_dir / stored_name)
        await run_in_threadpool(os.chmod, settings.storage_dir / stored_name, 0o600)
        tmp_path = None
    finally:
        await file.close()
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except FileNotFoundError:
                pass

    try:
        check_quota(conn, user["id"], total, settings)
    except HTTPException:
        try:
            os.unlink(settings.storage_dir / stored_name)
        except OSError:
            pass
        raise

    file_id = uuid.uuid4().hex
    try:
        conn.execute(
            "INSERT INTO files(id, user_id, folder_id, original_name, stored_name, size, content_type, created_at, expires_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (file_id, user["id"], target_folder, original_name, stored_name, total, file.content_type, now, expires_at),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        try:
            os.unlink(settings.storage_dir / stored_name)
        except OSError:
            pass
        raise
    log_action(conn, request, user, "file_upload", target=file_id, detail=original_name[:80])
    row = conn.execute(
        "SELECT id, original_name, size, content_type, created_at, expires_at, folder_id FROM files WHERE id = ?",
        (file_id,),
    ).fetchone()
    return _serialize_file(conn, row, now)


class MoveRequest(BaseModel):
    folder_id: str | None = None
    original_name: str | None = None


class CopyRequest(BaseModel):
    folder_id: str | None = None


@router.patch("/{file_id}")
def move_file(
    file_id: str,
    body: MoveRequest,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    _get_owned_file(conn, file_id, user["id"])
    if "folder_id" in body.model_fields_set:
        target = body.folder_id or None
        if target:
            _owned_folder_or_404(conn, target, user["id"])
        conn.execute("UPDATE files SET folder_id = ? WHERE id = ?", (target, file_id))
        log_action(conn, request, user, "file_move", target=file_id, detail=str(target or ""))
    if body.original_name is not None:
        cleaned = sanitize_filename(body.original_name)
        conn.execute("UPDATE files SET original_name = ? WHERE id = ?", (cleaned, file_id))
        log_action(conn, request, user, "file_rename", target=file_id, detail=cleaned[:80])
    conn.commit()
    now = utcnow()
    updated = conn.execute(
        "SELECT id, original_name, size, content_type, created_at, expires_at, folder_id FROM files WHERE id = ?",
        (file_id,),
    ).fetchone()
    return _serialize_file(conn, updated, now)


@router.post("/{file_id}/copy", status_code=201)
def copy_file(
    file_id: str,
    request: Request,
    body: CopyRequest | None = None,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    body = body or CopyRequest()
    settings = request.app.state.settings
    row = _get_owned_file(conn, file_id, user["id"])
    if row["expires_at"] is not None and row["expires_at"] <= utcnow():
        raise HTTPException(status_code=404, detail="not found")
    target = body.folder_id or None
    if target:
        _owned_folder_or_404(conn, target, user["id"])
    check_quota(conn, user["id"], row["size"], settings)
    stored_name = uuid.uuid4().hex
    src = settings.storage_dir / row["stored_name"]
    if not src.is_file():
        raise HTTPException(status_code=404, detail="not found")
    shutil.copyfile(src, settings.storage_dir / stored_name)
    os.chmod(settings.storage_dir / stored_name, 0o600)
    new_id = uuid.uuid4().hex
    now = utcnow()
    try:
        conn.execute(
            "INSERT INTO files(id, user_id, folder_id, original_name, stored_name, size, content_type, created_at, expires_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                new_id,
                user["id"],
                target,
                row["original_name"],
                stored_name,
                row["size"],
                row["content_type"],
                now,
                row["expires_at"],
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        try:
            os.unlink(settings.storage_dir / stored_name)
        except OSError:
            pass
        raise
    log_action(conn, request, user, "file_copy", target=new_id, detail=row["original_name"][:80])
    created = conn.execute(
        "SELECT id, original_name, size, content_type, created_at, expires_at, folder_id FROM files WHERE id = ?",
        (new_id,),
    ).fetchone()
    return _serialize_file(conn, created, now)


@router.get("/search")
def search_files(
    q: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    now = utcnow()
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    where = "user_id = ? AND (expires_at IS NULL OR expires_at > ?)"
    params: list = [user["id"], now]
    if q:
        where += " AND original_name LIKE ? ESCAPE '\\'"
        params.append(f"%{escaped}%")
    total = conn.execute(f"SELECT COUNT(*) FROM files WHERE {where}", params).fetchone()[0]
    offset = (page - 1) * page_size
    rows = conn.execute(
        "SELECT id, original_name, size, content_type, created_at, expires_at, folder_id"
        f" FROM files WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
        (*params, page_size, offset),
    ).fetchall()
    return {
        "items": [_serialize_file(conn, row, now) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{file_id}/preview")
def preview_file(
    file_id: str,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    settings = request.app.state.settings
    row = _get_owned_file(conn, file_id, user["id"])
    if row["expires_at"] is not None and row["expires_at"] <= utcnow():
        raise HTTPException(status_code=404, detail="not found")
    ct = (row["content_type"] or "").lower()
    allowed = ct.startswith("image/") or ct.startswith("text/") or ct == "application/json"
    if not allowed:
        raise HTTPException(status_code=415, detail="preview not supported")
    if row["size"] > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="file too large")
    path = settings.storage_dir / row["stored_name"]
    if not path.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(
        path,
        media_type=ct or "application/octet-stream",
        headers={"Content-Disposition": "inline"},
    )


def _get_owned_file(conn, file_id: str, user_id: str):
    row = conn.execute("SELECT * FROM files WHERE id = ? AND user_id = ?", (file_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return row


@router.get("/{file_id}/download")
def download_file(file_id: str, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    row = _get_owned_file(conn, file_id, user["id"])
    if row["expires_at"] is not None and row["expires_at"] <= utcnow():
        raise HTTPException(status_code=404, detail="not found")
    path = request.app.state.settings.storage_dir / row["stored_name"]
    if not path.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(
        path,
        media_type=row["content_type"] or "application/octet-stream",
        headers={"Content-Disposition": attachment_disposition(row["original_name"])},
    )


@router.delete("/{file_id}", status_code=204)
def delete_file(file_id: str, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    row = _get_owned_file(conn, file_id, user["id"])
    conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
    conn.commit()
    try:
        os.unlink(request.app.state.settings.storage_dir / row["stored_name"])
    except OSError as exc:
        logger.warning("unlink failed: %s", exc)
    log_action(conn, request, user, "file_delete", target=file_id, detail=row["original_name"][:80])
    return Response(status_code=204)


class BatchRequest(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=1000)
    folder_ids: list[str] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def require_selection(self):
        if not self.ids and not self.folder_ids:
            raise ValueError("ids or folder_ids required")
        return self


class BatchMoveRequest(BatchRequest):
    folder_id: str | None = None


def _owned_file_rows(conn, ids: list[str], user_id: str):
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    return conn.execute(
        f"SELECT * FROM files WHERE user_id = ? AND id IN ({placeholders})",
        (user_id, *ids),
    ).fetchall()


def _owned_folder_rows(conn, folder_ids: list[str], user_id: str):
    if not folder_ids:
        return []
    placeholders = ",".join("?" for _ in folder_ids)
    return conn.execute(
        f"SELECT * FROM folders WHERE user_id = ? AND id IN ({placeholders})",
        (user_id, *folder_ids),
    ).fetchall()


def _subtree_folder_ids(conn, root_ids: list[str]) -> list[str]:
    result: list[str] = []
    for root in root_ids:
        rows = conn.execute(
            "WITH RECURSIVE sub(id) AS ("
            " SELECT ? UNION ALL"
            " SELECT f.id FROM folders f JOIN sub ON f.parent_id = sub.id"
            ") SELECT id FROM sub",
            (root,),
        ).fetchall()
        result.extend(row["id"] for row in rows)
    return list(dict.fromkeys(result))


def _files_in_folders(conn, folder_ids: list[str], user_id: str):
    if not folder_ids:
        return []
    placeholders = ",".join("?" for _ in folder_ids)
    return conn.execute(
        f"SELECT * FROM files WHERE user_id = ? AND folder_id IN ({placeholders})",
        (user_id, *folder_ids),
    ).fetchall()


def _folder_depth(conn, folder_id: str) -> int:
    depth = 0
    current = folder_id
    while current:
        row = conn.execute("SELECT parent_id FROM folders WHERE id = ?", (current,)).fetchone()
        if row is None:
            break
        depth += 1
        current = row["parent_id"]
    return depth


def _folder_height(conn, folder_id: str) -> int:
    row = conn.execute(
        "WITH RECURSIVE sub(id, depth) AS ("
        " SELECT ?, 0 UNION ALL"
        " SELECT c.id, sub.depth + 1 FROM folders c JOIN sub ON c.parent_id = sub.id"
        ") SELECT MAX(depth) AS height FROM sub",
        (folder_id,),
    ).fetchone()
    return row["height"] or 0


@router.post("/batch/delete")
def batch_delete(
    body: BatchRequest,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    file_rows = _owned_file_rows(conn, body.ids, user["id"])
    folder_rows = _owned_folder_rows(conn, body.folder_ids, user["id"])
    subtree = _subtree_folder_ids(conn, [row["id"] for row in folder_rows])
    folder_files = _files_in_folders(conn, subtree, user["id"])
    all_files = {row["id"]: row for row in [*file_rows, *folder_files]}
    if folder_rows:
        conn.executemany("DELETE FROM folders WHERE id = ?", [(row["id"],) for row in folder_rows])
    if file_rows:
        conn.executemany("DELETE FROM files WHERE id = ?", [(row["id"],) for row in file_rows])
    conn.commit()
    storage_dir = request.app.state.settings.storage_dir
    for row in all_files.values():
        try:
            os.unlink(storage_dir / row["stored_name"])
        except OSError as exc:
            logger.warning("unlink failed: %s", exc)
    log_action(
        conn,
        request,
        user,
        "file_batch_delete",
        detail=f"files={len(all_files)} folders={len(folder_rows)}",
    )
    return {"deleted": len(all_files), "folders_deleted": len(folder_rows)}


@router.post("/batch/move")
def batch_move(
    body: BatchMoveRequest,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    target = body.folder_id or None
    if target:
        _owned_folder_or_404(conn, target, user["id"])
    file_rows = _owned_file_rows(conn, body.ids, user["id"])
    folder_rows = _owned_folder_rows(conn, body.folder_ids, user["id"])
    target_depth = _folder_depth(conn, target) if target else 0
    for folder in folder_rows:
        if target is not None:
            if target == folder["id"] or target in _subtree_folder_ids(conn, [folder["id"]]):
                raise HTTPException(status_code=422, detail="invalid target folder")
        if target_depth + 1 + _folder_height(conn, folder["id"]) > MAX_FOLDER_DEPTH:
            raise HTTPException(status_code=422, detail="folder depth limit exceeded")
    try:
        if file_rows:
            conn.executemany(
                "UPDATE files SET folder_id = ? WHERE id = ?",
                [(target, row["id"]) for row in file_rows],
            )
        if folder_rows:
            conn.executemany(
                "UPDATE folders SET parent_id = ? WHERE id = ?",
                [(target, row["id"]) for row in folder_rows],
            )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="folder already exists") from None
    log_action(
        conn,
        request,
        user,
        "file_batch_move",
        detail=f"files={len(file_rows)} folders={len(folder_rows)}",
    )
    return {"moved": len(file_rows), "folders_moved": len(folder_rows)}


def _unique_arcname(name: str, used: set[str]) -> str:
    if name not in used:
        used.add(name)
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    index = 1
    while True:
        candidate = f"{stem} ({index})" + (f".{ext}" if dot else "")
        if candidate not in used:
            used.add(candidate)
            return candidate
        index += 1


def _collect_folder_entries(
    conn,
    user_id: str,
    folder_id: str,
    prefix: str,
    entries: list,
    now: int,
    storage_dir: Path,
) -> None:
    subfolders = conn.execute(
        "SELECT id, name FROM folders WHERE user_id = ? AND parent_id = ? ORDER BY name",
        (user_id, folder_id),
    ).fetchall()
    files = conn.execute(
        "SELECT original_name, stored_name, expires_at FROM files"
        " WHERE user_id = ? AND folder_id = ? ORDER BY created_at",
        (user_id, folder_id),
    ).fetchall()
    used: set[str] = set()
    sub_entries = [(_unique_arcname(sf["name"], used), sf["id"]) for sf in subfolders]
    file_entries = []
    for row in files:
        if row["expires_at"] is not None and row["expires_at"] <= now:
            continue
        path = storage_dir / row["stored_name"]
        if not path.is_file():
            continue
        file_entries.append((_unique_arcname(row["original_name"], used), path))
    if not sub_entries and not file_entries:
        entries.append((prefix.rstrip("/") + "/", None))
        return
    for name, path in file_entries:
        entries.append((f"{prefix}/{name}" if prefix else name, path))
    for name, fid in sub_entries:
        _collect_folder_entries(
            conn, user_id, fid, f"{prefix}/{name}" if prefix else name, entries, now, storage_dir
        )


@router.post("/batch/download")
def batch_download(
    body: BatchRequest,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    now = utcnow()
    rows = _owned_file_rows(conn, body.ids, user["id"])
    folder_rows = _owned_folder_rows(conn, body.folder_ids, user["id"])
    storage_dir = request.app.state.settings.storage_dir
    entries: list[tuple[str, Path | None]] = []
    used_top: set[str] = set()
    for row in rows:
        if row["expires_at"] is not None and row["expires_at"] <= now:
            continue
        path = storage_dir / row["stored_name"]
        if not path.is_file():
            continue
        entries.append((_unique_arcname(row["original_name"], used_top), path))
    for folder in folder_rows:
        top = _unique_arcname(folder["name"], used_top)
        _collect_folder_entries(conn, user["id"], folder["id"], top, entries, now, storage_dir)
    if not entries:
        raise HTTPException(status_code=404, detail="not found")

    tmp = tempfile.NamedTemporaryFile(prefix=".tmp-batch-", suffix=".zip", dir=storage_dir, delete=False)
    tmp_path = tmp.name
    tmp.close()
    try:
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_STORED) as zf:
            for arcname, path in entries:
                if path is None:
                    zf.writestr(zipfile.ZipInfo(arcname), b"")
                else:
                    zf.write(path, arcname=arcname)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return FileResponse(
        tmp_path,
        media_type="application/zip",
        filename="files.zip",
        background=BackgroundTask(os.unlink, tmp_path),
    )
