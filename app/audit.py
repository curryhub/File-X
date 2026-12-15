from app.db import utcnow


def client_ip(request) -> str:
    if request is None or request.client is None:
        return ""
    return request.client.host or ""


def log_action(
    conn,
    request,
    user,
    action: str,
    target: str = "",
    detail: str = "",
) -> None:
    user_id = None
    username = ""
    if user is not None:
        try:
            user_id = user["id"]
            username = user["username"]
        except (KeyError, TypeError, IndexError):
            pass
    conn.execute(
        "INSERT INTO audit_logs(user_id, username, action, target, detail, ip, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (user_id, username, action, target, detail, client_ip(request), utcnow()),
    )
    conn.commit()
