# file-ops Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a self-hosted multi-user file manager with upload/download/share/delete and per-file/global expiration auto-delete.

**Architecture:** Single-process FastAPI app with SQLite metadata (WAL, stdlib sqlite3), local UUID-named file storage, server-side sessions, static HTML/JS frontend, and an in-process asyncio cleanup task backed by a shared idempotent `cleanup_once()` function.

**Tech Stack:** Python 3.13, FastAPI, uvicorn, python-multipart, SQLite, pytest, httpx; venv at `/opt/kdev/agents/wenhu.shan/venvs/file-ops`.

**Spec:** `docs/superpowers/specs/2026-12-14-file-ops-design.md`

## Global Constraints

- All timestamps are UTC epoch seconds (`int`).
- Config comes from environment variables only; invalid values fail at startup (`ValueError`).
- Passwords: stdlib `hashlib.scrypt` with random salt; session token stored hashed (SHA-256) in DB, raw token only in `HttpOnly; SameSite=Lax` cookie.
- Files on disk stored under `STORAGE_DIR` with random UUID names; original filename used only for display/`Content-Disposition`.
- Access to another user's file/share returns 404 (never reveal existence).
- D16: no explanatory user-visible UI copy; only labels, states, error messages.
- Dependencies limited to `fastapi`, `uvicorn`, `python-multipart` (+ dev `pytest`, `httpx`).
- All responses with dynamic content must be safe against XSS (frontend uses `textContent`).

## Review Focus

- Non-ASCII / quote / newline filenames in upload, download `Content-Disposition`, and share page — must round-trip without header injection or mojibake.
- Uploading the same original filename twice (same or different users) — must not overwrite each other's stored bytes.
- Concurrent downloads hitting `max_downloads` — the counter update must be atomic so downloads never exceed the limit.
- Upload exceeding `MAX_UPLOAD_SIZE` — must return 413, leave no temp file, and not break subsequent uploads.
- Expiry boundary — `expires_at <= now` counts as expired everywhere (list, download, share page, share download, cleanup).

---

### Task 1: Project scaffold, config, and DB

**Files:**
- Create: `pyproject.toml`, `app/__init__.py`, `app/config.py`, `app/db.py`
- Create: `tests/conftest.py`, `tests/test_config.py`, `tests/test_db.py`
- Create: `AGENTS.md`, `README.md` (minimal, real commands only)

**Interfaces:**
- Produces:
  - `app.config.Settings` frozen dataclass with fields `data_dir: Path`, `storage_dir: Path`, `host: str`, `port: int`, `default_expire_seconds: int`, `cleanup_interval_seconds: int`, `max_upload_size: int`, `session_expire_seconds: int`.
  - `app.config.load_settings(env: Mapping[str, str] | None = None) -> Settings` — reads env vars from spec §7, validates (int ranges), creates `data_dir`/`storage_dir`, raises `ValueError` on invalid values.
  - `app.db.connect(db_path: Path) -> sqlite3.Connection` — `row_factory=sqlite3.Row`, `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`.
  - `app.db.init_db(conn: sqlite3.Connection) -> None` — creates `users`, `sessions`, `files`, `shares` tables per spec §4.
  - `app.db.utcnow() -> int`.
  - `tests/conftest.py` fixture `settings(tmp_path) -> Settings` (all data under `tmp_path`, `default_expire_seconds=0`) and `client(settings) -> TestClient` (calls `app.main.create_app(settings)`, which exists from Task 2; Task 1 tests use `settings` only, `client` fixture may be added in Task 2).

- [ ] **Step 1: Write failing config tests** in `tests/test_config.py`: defaults (host `127.0.0.1`, port `8000`, default expire `0`, cleanup interval `300`, max upload `1073741824`, session expire `604800`); `DATA_DIR`/`STORAGE_DIR` directories are created; invalid `PORT=abc`, `PORT=70000`, `DEFAULT_EXPIRE_SECONDS=-1`, `CLEANUP_INTERVAL_SECONDS=0`, `MAX_UPLOAD_SIZE=0`, `SESSION_EXPIRE_SECONDS=0` each raise `ValueError`.
- [ ] **Step 2: Write failing DB test** in `tests/test_db.py`: after `init_db`, all four tables exist (`sqlite_master`), inserting a user/file/share works, deleting a file cascades to shares (`ON DELETE CASCADE`).
- [ ] **Step 3: Run tests, verify they fail** (`pytest tests/test_config.py tests/test_db.py` → import/attribute errors).
- [ ] **Step 4: Implement** `app/config.py`, `app/db.py`, `pyproject.toml` (deps + pytest config `testpaths = ["tests"]`), `app/__init__.py`, `tests/conftest.py` (`settings` fixture). Create venv `/opt/kdev/agents/wenhu.shan/venvs/file-ops` with `uv venv` and install deps with `uv pip install` (check `/opt/kdev/cache` reused).
- [ ] **Step 5: Run tests, verify PASS.**
- [ ] **Step 6: Commit** (`git add ... && git commit -m "feat(config): add settings, sqlite schema and scaffold"`).

---

### Task 2: App factory, auth, and sessions

**Files:**
- Create: `app/main.py`, `app/auth.py`, `tests/test_auth.py`
- Modify: `app/db.py` (add `get_db`), `tests/conftest.py` (add `client` fixture and `db` fixture)

**Interfaces:**
- Consumes: `Settings`, `load_settings`, `connect`, `init_db`, `utcnow`.
- Produces:
  - `app.main.create_app(settings: Settings | None = None) -> FastAPI` — if `settings is None` calls `load_settings()`; stores settings in `app.state.settings`, initializes DB on startup (lifespan; cleanup loop added in Task 5), includes auth/files/shares routers.
  - `app.main.__main__`: runs uvicorn with `create_app()` on the configured host/port (`python -m app.main`).
  - `app.db.get_db(request: Request) -> Iterator[sqlite3.Connection]` FastAPI dependency opening/closing a connection using `request.app.state.settings`.
  - `app.auth.hash_password(password: str) -> str` (format `scrypt$<salt_hex>$<hash_hex>` using `hashlib.scrypt`), `verify_password(password: str, stored: str) -> bool`.
  - `app.auth.create_session(conn, user_id: str, ttl_seconds: int) -> str` (returns raw token; stores SHA-256 hex), `app.auth.get_current_user(request: Request, conn=Depends(get_db)) -> sqlite3.Row` (401 if missing/invalid/expired session).
  - Endpoints: `POST /api/auth/register` (201, sets cookie; 409 duplicate username; 422 invalid username/password), `POST /api/auth/login` (200 + cookie; 401 wrong creds), `POST /api/auth/logout` (204, clears cookie + deletes session), `GET /api/auth/me` (200 `{"username": ...}` or 401).
  - Cookie name `session`, `httponly=True`, `samesite="lax"`, `path="/"`.
  - Username rule: 3–64 chars `[A-Za-z0-9_.-]`; password min length 8 (spec says 13+ for machine accounts, app users: min 8, max 128).
- `POST /api/auth/register` and `/login` accept JSON body `{"username": str, "password": str}`.

- [ ] **Step 1: Write failing auth tests** in `tests/test_auth.py`: register → 201 and `/api/auth/me` returns username; duplicate register → 409; login wrong password → 401; login right password → 200; logout → 204 and `/api/auth/me` → 401; unknown username login → 401 (same status/body as wrong password); invalid username (`"ab"`, `"a b"`) → 422; short password → 422; expired session (manually update `sessions.expires_at` to past in DB) → `/api/auth/me` 401.
- [ ] **Step 2: Run tests, verify FAIL.**
- [ ] **Step 3: Implement** `app/auth.py`, `app/main.py` (`create_app` with lifespan creating tables; `__main__` block calling `uvicorn.run(create_app(), host=settings.host, port=settings.port)`), conftest `client` fixture.
- [ ] **Step 4: Run tests, verify PASS.**
- [ ] **Step 5: Commit** (`feat(auth): add registration, login, sessions and logout`).

---

### Task 3: Files upload, list, download, delete

**Files:**
- Create: `app/files.py`, `tests/test_files.py`
- Modify: `app/main.py` (include files router)

**Interfaces:**
- Consumes: `get_current_user`, `get_db`, `Settings`.
- Produces: `router = APIRouter(prefix="/api/files")` included in `create_app`:
  - `GET /api/files` → JSON list of `{id, original_name, size, content_type, created_at, expires_at, shares: [...]}` for own, non-expired files (shares list per spec §5, only non-revoked/non-expired shares).
  - `POST /api/files` multipart: `file: UploadFile`, `expires_in_seconds: int | None = Form(None)`; non-negative else 422; effective `expires_at = now + (expires_in_seconds if provided else settings.default_expire_seconds)` when > 0 else NULL. Stream in chunks to temp file in `STORAGE_DIR`, abort with 413 if total > `max_upload_size` (delete temp file), else rename to UUID name; insert DB row; return 201 with file object.
  - `GET /api/files/{file_id}/download` → own + not expired else 404; `FileResponse`/`StreamingResponse` with `Content-Disposition: attachment; filename="<ascii fallback>"; filename*=UTF-8''<percent-encoded>`.
  - `DELETE /api/files/{file_id}` → own else 404; delete DB row (cascades shares), then unlink stored file (`missing_ok=True`); 204.

- [ ] **Step 1: Write failing tests** in `tests/test_files.py`: upload/list/download round-trip content and filename; list excludes expired file and other user's files; second user download/delete → 404; unauthenticated → 401; upload with `expires_in_seconds=0` when default is 60 → `expires_at is None`; default expiry applied when field omitted; negative `expires_in_seconds` → 422; same filename uploaded twice keeps both distinct contents; non-ASCII + quote + newline filename (`"报告\"v1\n.txt"`) downloads with correct decoded filename (`Content-Disposition` parse) and no header injection; upload exceeding `max_upload_size` (use small settings override) → 413, no leftover files in `storage_dir`, subsequent small upload succeeds; delete removes DB row, share rows, and disk file.
- [ ] **Step 2: Run tests, verify FAIL.**
- [ ] **Step 3: Implement** `app/files.py` and include router. Use chunked read loop; enforce size by counting bytes written rather than trusting Content-Length.
- [ ] **Step 4: Run tests, verify PASS.**
- [ ] **Step 5: Commit** (`feat(files): add upload, list, download and delete`).

---

### Task 4: Share links (create, revoke, public access)

**Files:**
- Create: `app/shares.py`, `app/static/share.html` (or rendered inline HTML), `tests/test_shares.py`
- Modify: `app/main.py` (include shares router)

**Interfaces:**
- Consumes: `get_current_user`, `get_db`, `utcnow`.
- Produces: `router = APIRouter()` with:
  - `POST /api/files/{file_id}/shares` body `{"expires_in_seconds": int | null, "max_downloads": int | null}` → 201 `{id, token, file_id, expires_at, max_downloads, download_count, created_at}`; owner only else 404; file expired → 404; `max_downloads <= 0` → 422; `expires_in_seconds < 0` → 422; token `secrets.token_urlsafe(24)`.
  - `DELETE /api/shares/{share_id}` → 204, sets `revoked_at = utcnow()`; owner only else 404.
  - `GET /s/{token}` → HTML page: 200 with filename/size/download link when valid; 410 with distinct state text for `not_found` / `revoked` / `link_expired` / `file_expired` / `exhausted` (texts: `链接不存在`, `分享已取消`, `链接已过期`, `文件已过期`, `下载次数已用尽`; valid page label `下载`).
  - `GET /s/{token}/download` → same state checks, 410 with JSON `{"detail": "<state code>"}` (`not_found`, `revoked`, `link_expired`, `file_expired`, `exhausted`) when invalid; otherwise atomically increment `download_count` via `UPDATE shares SET download_count = download_count + 1 WHERE id = ? AND (max_downloads IS NULL OR download_count < max_downloads)` and check `rowcount == 1` else 410 `exhausted`; then stream file.

- [ ] **Step 1: Write failing tests** in `tests/test_shares.py`: create share + public page 200 + download content matches; unlimited downloads work repeatedly; `max_downloads=2` allows two downloads then 410 `exhausted` (third download too); share with `expires_in_seconds=0` or expired timestamps → 410 `link_expired`; revoked share → 410 `revoked`; deleted/expired file → 410 `file_expired`; unknown token → 410 `not_found`; non-owner share create/revoke → 404; `max_downloads=0` → 422; concurrency test: `max_downloads=1` with two parallel download requests (threads) yields exactly one 200 and one 410; HTML page escapes filename (upload filename `<b>x</b>.txt` → page contains escaped text, not raw `<b>`).
- [ ] **Step 2: Run tests, verify FAIL.**
- [ ] **Step 3: Implement** `app/shares.py`, include router in `app/main.py`. Generate HTML with `html.escape` for filename; no explanatory copy beyond labels/states.
- [ ] **Step 4: Run tests, verify PASS.**
- [ ] **Step 5: Commit** (`feat(shares): add public share links with limits and revocation`).

---

### Task 5: Expiration cleanup task and CLI

**Files:**
- Create: `app/cleanup.py`, `tests/test_cleanup.py`
- Modify: `app/main.py` (lifespan starts `_cleanup_loop`, cancels on shutdown; expose `cleanup_once` on app.state or module)

**Interfaces:**
- Consumes: `Settings`, `connect`, `init_db`, `utcnow`.
- Produces:
  - `app.cleanup.cleanup_once(settings: Settings, now: int | None = None) -> dict[str, int]` returning `{"files": <deleted file count>, "shares": <deleted share count>}`. Deletes files with `expires_at IS NOT NULL AND expires_at <= now` (unlink stored file missing_ok, delete DB row cascading shares), then deletes shares with `expires_at IS NOT NULL AND expires_at <= now` (only those whose file still exists; file cascade already removed others). Idempotent.
  - `python -m app.cleanup` (`main()`): `load_settings()`, run `cleanup_once`, print `files=<n> shares=<n>`.
  - `app.main._cleanup_loop(settings)` async loop sleeping `settings.cleanup_interval_seconds` between runs, catching exceptions and logging them, started in lifespan.

- [ ] **Step 1: Write failing tests** in `tests/test_cleanup.py`: `cleanup_once` deletes expired file's disk file + DB row + its shares, keeps non-expired file (disk + DB); expired share row removed while its file remains; expired file at exact boundary `expires_at == now` is deleted; second run returns `{"files": 0, "shares": 0}`; missing disk file for expired row doesn't crash; `python -m app.cleanup` subprocess with env `DATA_DIR=tmp` returns 0 and prints counts.
- [ ] **Step 2: Run tests, verify FAIL.**
- [ ] **Step 3: Implement** `app/cleanup.py` and lifespan loop in `app/main.py` (use `asyncio.create_task`, cancel + await on shutdown).
- [ ] **Step 4: Run tests, verify PASS.**
- [ ] **Step 5: Commit** (`feat(cleanup): add expiration cleanup task and CLI`).

---

### Task 6: Web UI and app wiring

**Files:**
- Create: `app/static/index.html`, `app/static/app.js`, `app/static/style.css`
- Modify: `app/main.py` (serve `/` → `index.html`, mount `/static`, `GET /healthz` → `{"status":"ok"}`)

**Interfaces:**
- Consumes: auth/files/shares HTTP API from Tasks 2–4.
- Produces:
  - `GET /` returns `index.html`.
  - UI flows: register/login form; after auth shows upload form (file input, expiry select: 默认 / 1 小时 / 1 天 / 7 天 / 自定义秒数), file table (name, size, expiry, share, delete), share creation with optional expiry seconds + max downloads, displays share URL `location.origin + "/s/" + token`, revoke button. All dynamic DOM via `textContent`; no explanatory copy (D16); all labels in Chinese, short.

- [ ] **Step 1: Write failing test** in `tests/test_ui.py`: `GET /` 200 contains `<html`; `GET /static/app.js` 200; `GET /healthz` 200 `{"status":"ok"}`.
- [ ] **Step 2: Run test, verify FAIL.**
- [ ] **Step 3: Implement** static files and routes.
- [ ] **Step 4: Run test, verify PASS.**
- [ ] **Step 5: Manual smoke** (optional) start `uvicorn` on `127.0.0.1:<free port>` in background, curl `/healthz`, register + upload via curl, stop process.
- [ ] **Step 6: Commit** (`feat(ui): add web interface and static hosting`).

---

### Task 7: End-to-end flow test, docs, and final verification

**Files:**
- Create: `tests/test_e2e_flow.py`
- Create: `docs/dev-log.md`, `docs/build-spec.md`, `docs/test-spec.md`, `docs/config-spec.md`
- Modify: `AGENTS.md`, `README.md`

**Interfaces:**
- Consumes: all earlier endpoints and `cleanup_once`.

- [ ] **Step 1: Write E2E test** `tests/test_e2e_flow.py`: register user → upload with expiry → list shows it → create share with `max_downloads=1` → anonymous download 200 → second download 410 → delete file → share download 410 `not_found` (file row gone) and share page 410; separate flow: upload with `expires_in_seconds=60`, force `expires_at` into past via DB, `cleanup_once` removes file from disk and list.
- [ ] **Step 2: Run full suite** `pytest -v` → all PASS.
- [ ] **Step 3: Fill docs** with actual commands/values from implementation (no placeholders/TBD); AGENTS.md records project rules, venv path, test/build/run commands.
- [ ] **Step 4: Run ui-copy-guard** `python3 /opt/kdev/shared/agent-rules/ui-copy-guard/ui-copy-guard.py --path .` if available; fix violations.
- [ ] **Step 5: Verify app starts** with `python -m app.main` in background on a free port via env, `/healthz` responds; stop it (kill by PID).
- [ ] **Step 6: Commit** (`test(e2e): add end-to-end flow tests and project docs`).
