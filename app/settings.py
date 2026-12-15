from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StrictBool

from app.auth import get_current_user
from app.db import get_db

router = APIRouter(prefix="/api/settings")


class UserSettingsUpdate(BaseModel):
    wipe_on_failure: StrictBool


def _serialize(request: Request, user) -> dict:
    return {
        "wipe_on_failure": bool(user["wipe_on_failure"]),
        "max_login_failures": request.app.state.settings.max_login_failures,
    }


@router.get("")
def get_settings(request: Request, user=Depends(get_current_user)):
    return _serialize(request, user)


@router.patch("")
def update_settings(
    body: UserSettingsUpdate,
    request: Request,
    user=Depends(get_current_user),
    conn=Depends(get_db),
):
    conn.execute(
        "UPDATE users SET wipe_on_failure = ? WHERE id = ?",
        (1 if body.wipe_on_failure else 0, user["id"]),
    )
    conn.commit()
    row = conn.execute(
        "SELECT wipe_on_failure FROM users WHERE id = ?", (user["id"],)
    ).fetchone()
    return _serialize(request, row)
