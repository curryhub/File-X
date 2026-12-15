import os
import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.auth import get_current_user
from app.db import get_db, utcnow
from app.files import _serialize_file

MAX_FOLDER_NAME = 100
MAX_FOLDER_DEPTH = 20

router = APIRouter(prefix="/api/folders")


def validate_folder_name(name: str) -> str:
    name = (name or "").strip()
    if not (1 <= len(name) <= MAX_FOLDER_NAME):
        raise HTTPException(status_code=422, detail="invalid folder name")
    if name in (".", "..") or any(ch in name for ch in ("/", "\\")):
        raise HTTPException(status_code=422, detail="invalid folder name")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        raise HTTPException(status_code=422, detail="invalid folder name")
    return name


def get_owned_folder(conn, folder_id: str, user_id: str):
    row = conn.execute(
        "SELECT * FROM folders WHERE id = ? AND user_id = ?", (folder_id, user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return row


def _depth(conn, folder_id: str | None) -> int:
    depth = 0
    current = folder_id
    while current:
        row = conn.execute("SELECT parent_id FROM folders WHERE id = ?", (current,)).fetchone()
        if row is None:
            break
        depth += 1
        current = row["parent_id"]
    return depth


def _breadcrumbs(conn, folder) -> list[dict]:
    chain = []
    current = folder
    while current is not None:
        chain.append({"id": current["id"], "name": current["name"]})
        if current["parent_id"] is None:
            current = None
        else:
            current = conn.execute(
                "SELECT * FROM folders WHERE id = ?", (current["parent_id"],)
            ).fetchone()
    chain.reverse()
    return chain


class FolderCreate(BaseModel):
    name: str
    parent_id: str | None = None


def _list_subfolders(conn, user_id: str, parent_id: str | None) -> list[dict]:
    if parent_id is None:
        rows = conn.execute(
            "SELECT id, name, parent_id, created_at FROM folders"
            " WHERE user_id = ? AND parent_id IS NULL ORDER BY name",
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, name, parent_id, created_at FROM folders"
            " WHERE user_id = ? AND parent_id = ? ORDER BY name",
            (user_id, parent_id),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("")
def list_folders(parent_id: str | None = None, user=Depends(get_current_user), conn=Depends(get_db)):
    if parent_id:
        get_owned_folder(conn, parent_id, user["id"])
        return _list_subfolders(conn, user["id"], parent_id)
    return _list_subfolders(conn, user["id"], None)


@router.get("/{folder_id}")
def get_folder(folder_id: str, user=Depends(get_current_user), conn=Depends(get_db)):
    folder = get_owned_folder(conn, folder_id, user["id"])
    now = utcnow()
    rows = conn.execute(
        "SELECT id, original_name, size, content_type, created_at, expires_at, folder_id FROM files"
        " WHERE user_id = ? AND folder_id = ? AND (expires_at IS NULL OR expires_at > ?)"
        " ORDER BY created_at DESC, id DESC",
        (user["id"], folder_id, now),
    ).fetchall()
    return {
        "folder": {
            "id": folder["id"],
            "name": folder["name"],
            "parent_id": folder["parent_id"],
            "created_at": folder["created_at"],
        },
        "breadcrumbs": _breadcrumbs(conn, folder),
        "folders": _list_subfolders(conn, user["id"], folder_id),
        "files": [_serialize_file(conn, row, now) for row in rows],
    }


@router.post("", status_code=201)
def create_folder(body: FolderCreate, user=Depends(get_current_user), conn=Depends(get_db)):
    name = validate_folder_name(body.name)
    parent_id = body.parent_id or None
    if parent_id:
        get_owned_folder(conn, parent_id, user["id"])
        if _depth(conn, parent_id) >= MAX_FOLDER_DEPTH:
            raise HTTPException(status_code=422, detail="folder depth limit exceeded")
    folder_id = uuid.uuid4().hex
    try:
        conn.execute(
            "INSERT INTO folders(id, user_id, parent_id, name, created_at) VALUES (?,?,?,?,?)",
            (folder_id, user["id"], parent_id, name, utcnow()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="folder already exists") from None
    row = conn.execute(
        "SELECT id, name, parent_id, created_at FROM folders WHERE id = ?", (folder_id,)
    ).fetchone()
    return dict(row)


@router.delete("/{folder_id}", status_code=204)
def delete_folder(
    folder_id: str,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    get_owned_folder(conn, folder_id, user["id"])
    rows = conn.execute(
        "WITH RECURSIVE sub(id) AS ("
        " SELECT ? UNION ALL SELECT f.id FROM folders f JOIN sub ON f.parent_id = sub.id"
        ") SELECT stored_name FROM files WHERE user_id = ? AND folder_id IN (SELECT id FROM sub)",
        (folder_id, user["id"]),
    ).fetchall()
    conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
    conn.commit()
    storage_dir = request.app.state.settings.storage_dir
    for row in rows:
        try:
            os.unlink(storage_dir / row["stored_name"])
        except FileNotFoundError:
            pass
    return Response(status_code=204)
