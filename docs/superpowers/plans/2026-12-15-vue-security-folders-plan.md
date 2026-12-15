# File X: Vue + Security + Login Wipe + Folders Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor File X frontend to Vue 3 + Vite with a logo, harden backend account/file security, add login-failure data wipe, and add multi-level folders.

**Architecture:** FastAPI backend keeps SQLite (stdlib) + local disk storage; adds CSRF double-submit + security-headers middleware, session rotation, filename sanitization, permissions hardening, `login_failures` tracking with wipe-on-threshold, and `folders` table + folder-scoped file APIs. Frontend becomes Vue 3 SFCs built by Vite into `app/static/dist` (gitignored) and served at `/`.

**Tech Stack:** Python 3.13, FastAPI, SQLite, pytest/httpx; Node 22, pnpm, Vue 3, Vite.

**Spec:** `docs/superpowers/specs/2026-12-15-vue-security-folders-design.md`

## Global Constraints

- CSRF: all `/api/*` POST/PUT/PATCH/DELETE require `X-CSRF-Token` header equal to `csrf_token` cookie (constant-time compare), else 403 `{"detail":"csrf failed"}`. Cookie issued by `/` and `GET /api/auth/csrf`.
- Security headers on every response: CSP `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`.
- New env: `MAX_LOGIN_FAILURES` default 5 (≥0, 0 disables), `COOKIE_SECURE` default false (`true`/`false`, case-insensitive; invalid fails startup).
- Password policy on register only: 10–128 chars, ≥1 letter and ≥1 digit. Login accepts any 1–128 char password (existing accounts keep working).
- Wipe threshold: delete that user's files, folders, shares (cascade), sessions, disk files; reset failure counter; account kept; response stays 401 `invalid credentials`; log warning with username + file count only.
- Folder names: strip, 1–100 chars, no `/`, `\`, control chars, not `.`/`..`; unique per (user, parent) else 409; non-owned parent/folder/file → 404; depth limit 20 else 422.
- File names sanitized on upload: basename, strip control chars, trim, max 200 chars preserving extension, fallback `unnamed`.
- Permissions: `DATA_DIR`/`STORAGE_DIR` 0700; DB file 0600; stored upload files 0600.
- UI: D16 no explanatory copy; all dynamic DOM via Vue text interpolation; logo files `frontend/public/{logo,favicon}.svg`.
- Frontend deps install with pnpm store `/opt/kdev/cache/pnpm`; build to `app/static/dist` via `pnpm --dir frontend build`; dist and node_modules gitignored.

## Review Focus

- CSRF token missing/wrong on every mutating API must 403 while GET downloads still work; frontend XHR upload must send the header.
- Login wipe triggers exactly at N (not N-1), leaves other users intact, does not wipe when N=0, and resets counter on successful login.
- Folder recursion: delete folder removes nested subfolders + files + shares + disk files; cannot touch another user's folder/file by passing ids.
- Old DB migration adds `folder_id` without losing existing files; existing root files still listed without folder param.
- CSP must not block the built Vue app (no inline scripts/styles in dist index.html).

---

### Task 1: Security foundation (config, CSRF, headers, session, password, filename, permissions)

**Files:**
- Modify: `app/config.py` (add `max_login_failures`, `cookie_secure`), `app/main.py`, `app/auth.py`, `app/files.py`, `app/db.py`
- Create: `app/security.py` (CSRF/security headers middleware + csrf cookie helper)
- Modify: `tests/conftest.py` (client sends CSRF), `tests/test_auth.py`, `tests/test_files.py`
- Create: `tests/test_security.py`

**Interfaces:**
- `Settings` fields add `max_login_failures: int`, `cookie_secure: bool`.
- `app.security.install_security(app: FastAPI, settings: Settings) -> None`: registers middlewares; `ensure_csrf_cookie(request, response)`.
- `app.auth`: split `RegisterRequest` (username pattern, password Field min_length=10 max_length=128 + validator letter+digit) and `LoginRequest` (username str 1–64, password str 1–128). `login` deletes current session token before creating new one. Cookie uses `secure=settings.cookie_secure`.
- `app.files.sanitize_filename(name: str) -> str`; upload uses it, chmod stored file 0600; `load_settings()` chmods dirs 0700; `init_db`/startup chmods DB 0600.
- `GET /api/auth/csrf` returns `{"csrf_token": ...}` and sets cookie; `GET /` sets cookie too.

- [ ] Step 1: Update conftest `client` fixture: `client.get("/api/auth/csrf")`, then `client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]`.
- [ ] Step 2: Write failing tests in `tests/test_security.py`: `/api/auth/register` without CSRF header → 403; wrong token → 403; with header → 201; security headers present on `/healthz` and `/`; `COOKIE_SECURE=true` → session cookie has `Secure`; login twice yields different session cookies and old cookie 401; password 9 chars / letters-only / digits-only → 422, `Abcdefgh12` → 201; sanitize filename removes `\r\n\t\0`, basename only, truncates >200 preserving suffix; dirs 0700, uploaded file 0600, DB 0600. Update `test_auth.py`/`test_files.py` expectations for password policy and sanitized filename.
- [ ] Step 3: Run tests, verify FAIL.
- [ ] Step 4: Implement config/security/auth/files/db.
- [ ] Step 5: Run full suite, verify PASS.
- [ ] Step 6: Commit `feat(security): add CSRF, security headers, session rotation and input hardening`.

---

### Task 2: Login failure counter + wipe-on-threshold

**Files:**
- Modify: `app/db.py` (add `login_failures` table), `app/auth.py`, `tests/test_auth.py`
- Create: `tests/test_login_wipe.py`

**Interfaces:**
- `login_failures(username TEXT PRIMARY KEY, failed_count INTEGER NOT NULL, updated_at INTEGER NOT NULL)`.
- Login failure path: upsert increment for submitted username; if user exists and `max_login_failures > 0` and count >= N: collect stored_names of user's files, delete user's files/folders/sessions, delete failure row, commit, unlink files, log warning `"login wipe user=%s files=%d"`.
- Successful login deletes failure row for username.

- [ ] Step 1: Write failing tests: 4 failures keep files, 5th wipes files+shares+disk+sessions while account remains and can log in with empty list; other user untouched; success login resets counter (4 fails + success + 4 fails → files intact); `MAX_LOGIN_FAILURES=0` never wipes; unknown usernames don't wipe anything; failure responses all 401 identical body.
- [ ] Step 2: Run tests, verify FAIL.
- [ ] Step 3: Implement table + logic.
- [ ] Step 4: Run full suite, verify PASS.
- [ ] Step 5: Commit `feat(auth): wipe account files after configured failed login attempts`.

---

### Task 3: Multi-level folders backend

**Files:**
- Modify: `app/db.py` (folders table, files.folder_id migration, indexes), `app/files.py` (folder filter/upload/move, serialize folder_id), `app/auth.py` (wipe includes folders), `app/main.py` (include folders router), `app/cleanup.py` (no change needed beyond schema init)
- Create: `app/folders.py`, `tests/test_folders.py`

**Interfaces:**
- Schema per spec §5.1; `init_db` runs `ALTER TABLE files ADD COLUMN folder_id ...` when missing.
- `app/folders.router` (`prefix="/api/folders"`):
  - `GET /api/folders?parent_id=` → list folders (`id, name, parent_id, created_at`) in parent (default root), owned by user.
  - `GET /api/folders/{id}` → `{folder, breadcrumbs, folders, files}`; 404 if not owned.
  - `POST /api/folders` `{name, parent_id?}` → 201; 409 duplicate; 422 invalid name/depth; 404 bad parent.
  - `DELETE /api/folders/{id}` → 204 recursive (DB cascade + disk unlink); 404 not owned.
- `app/files.py`: `GET /api/files?folder_id=` (absent/empty = root); `POST` accepts `folder_id` form; `PATCH /api/files/{id}` body `{"folder_id": str|null}`; responses include `folder_id`.
- `sanitize_folder_name` validation helper in folders.py.

- [ ] Step 1: Write failing tests in `tests/test_folders.py`: create/list/nested/breadcrumbs; duplicate name 409 (and same name in different parent allowed); invalid names 422; cross-user list/get/delete/upload/move → 404; upload into folder then root list excludes and folder list includes; move file to folder and back to root; delete folder recursively removes subfolder, files, shares, disk files; depth 20 ok, 21 → 422; old DB without folder_id migrates and existing root files list.
- [ ] Step 2: Run tests, verify FAIL.
- [ ] Step 3: Implement folders.py, db schema/migration, files integration, wire router, update wipe to delete folders too.
- [ ] Step 4: Run full suite, verify PASS.
- [ ] Step 5: Commit `feat(folders): add multi-level folders with recursive delete and file move`.

---

### Task 4: Vue frontend scaffold, logo, auth view, backend serving

**Files:**
- Create: `frontend/package.json`, `frontend/vite.config.js`, `frontend/index.html`, `frontend/.gitignore`, `frontend/src/main.js`, `frontend/src/App.vue`, `frontend/src/api.js`, `frontend/src/style.css` (migrate tokens), `frontend/src/components/AuthView.vue`, `frontend/public/logo.svg`, `frontend/public/favicon.svg`
- Modify: `app/main.py` (serve `app/static/dist/index.html` at `/`, 503 JSON if missing, set CSRF cookie), `.gitignore` (frontend/node_modules, app/static/dist), `tests/test_ui.py`
- Delete: `app/static/index.html`, `app/static/app.js`, `app/static/style.css`

**Interfaces:**
- Vite: `base: "/static/"`, `build.outDir: "../app/static/dist"`, `emptyOutDir: true`.
- `logo.svg`: rounded gradient (indigo→violet) square with white document outline and X; `favicon.svg` simplified mark.
- `api.js`: `getCookie`, `ensureCsrf`, `api(path, {json, method})`, `uploadFile(file, {expiresInSeconds, folderId, onProgress})` using XHR and `X-CSRF-Token`.
- `App.vue` starts with `refresh()` (`GET /api/auth/me`), shows `AuthView` or dashboard.

- [ ] Step 1: Update `tests/test_ui.py` expectations (index contains `<div id="app">`, favicon/logo/static asset reachable, healthz). Run — FAIL (dist not built/served yet).
- [ ] Step 2: Create scaffold + logo + AuthView, configure pnpm store `/opt/kdev/cache/pnpm` install, run `pnpm --dir frontend build`.
- [ ] Step 3: Implement backend dist serving + CSRF cookie on `/`; remove old static files.
- [ ] Step 4: Run `pnpm --dir frontend build && pytest -q`, verify PASS; `ui-copy-guard` passes.
- [ ] Step 5: Commit `feat(frontend): scaffold Vue 3 + Vite app with logo and auth view`.

---

### Task 5: Vue dashboard (folders, upload progress, files, share, move)

**Files:**
- Create: `frontend/src/components/AppHeader.vue`, `FolderBar.vue`, `UploadForm.vue`, `FileTable.vue`, `ShareDialog.vue`, `MoveDialog.vue`
- Modify: `frontend/src/App.vue`, `frontend/src/style.css`

**Interfaces:**
- App state: `user`, `currentFolderId`, `folders`, `files`, `breadcrumbs`; loaders `loadFolder(id)`, `loadRoot()`.
- `FolderBar`: breadcrumb navigation, create folder form, folder cards/list with enter + delete (confirm dialog text `删除文件夹及其中所有文件?`).
- `UploadForm`: file input, expiry select (默认/1 小时/1 天/7 天/自定义(分钟)), progress `<progress>` + `%`, posts to `currentFolderId`.
- `FileTable`: name/size/expiry/actions; actions 下载/分享/移动/删除; empty state `暂无文件`; responsive stacked via CSS container query.
- `ShareDialog`: native `<dialog>`, fields 链接有效期(分钟) (min 1), 下载次数 (min 1), existing links with 取消分享.
- `MoveDialog`: folder tree select (indented names + 根目录 option), calls `PATCH /api/files/{id}`.
- Preserve design tokens/dark mode from current `style.css` plus folder styles and logo in header/auth.

- [ ] Step 1: Implement components and wire API.
- [ ] Step 2: `node --check` on built JS or `pnpm --dir frontend build` (0 errors); `pytest -q` green; `ui-copy-guard --path .` passes.
- [ ] Step 3: Manual API smoke with `python -m app.main`: register, create folder, upload into folder, list, download, share, move, recursive delete, wrong-password wipe via curl (including CSRF token flow). Stop by PID.
- [ ] Step 4: Commit `feat(frontend): Vue dashboard with folders, upload progress and share dialog`.

---

### Task 6: Docs, E2E updates, final verification

**Files:**
- Modify: `tests/test_e2e_flow.py` (add folder flow + login wipe scenario), `tests/test_ui.py`, `AGENTS.md`, `README.md`, `docs/build-spec.md`, `docs/config-spec.md`, `docs/test-spec.md`, `docs/dev-log.md`

- [ ] Step 1: Extend E2E: register → create folder → upload to folder → move → share → download → delete folder → share 410; login failure wipe flow with `MAX_LOGIN_FAILURES`.
- [ ] Step 2: Update docs with real build/run/test commands (`pnpm --dir frontend install`, `pnpm --dir frontend build`, pytest), new env vars, security/folders/wipe facts, test counts.
- [ ] Step 3: Full verification: `pnpm --dir frontend build && pytest -q` (all pass), `ui-copy-guard`, smoke start `/healthz` + `/` returns built app + logo 200.
- [ ] Step 4: Fresh-context review of branch; fix Critical/Important with TDD.
- [ ] Step 5: Commit `docs: document Vue frontend, security hardening, wipe policy and folders`.
