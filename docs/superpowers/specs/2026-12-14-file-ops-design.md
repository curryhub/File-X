# file-ops 设计文档

日期：2026-12-14
状态：已确认（待实现）

## 1. 目标与范围

提供一个自托管的文件管理程序：

- 多用户注册/登录；文件按用户隔离。
- 上传、列表、下载、删除文件。
- 随机链接分享文件，可设置链接过期时间、下载次数上限，可随时取消。
- 文件过期自动删除：支持全局默认过期时长 + 每个文件上传时覆盖；后台定时清理，访问路径惰性校验。

不做的事（YAGNI）：文件修改/重命名/版本管理、文件夹、分享密码、断点续传、管理员后台、对象存储。

## 2. 技术选型

- Python 3.13 + FastAPI + uvicorn，单进程。
- SQLite（WAL 模式）存元数据，标准库 `sqlite3`，不引入 ORM。
- 本地磁盘存文件内容，文件名使用随机 UUID，不信任用户提供的文件名作为路径。
- 密码哈希使用标准库 `hashlib.scrypt`（随机盐）。会话为服务端随机会话表 + `HttpOnly; SameSite=Lax` Cookie，可失效/吊销。
- 前端为静态单页 HTML + 原生 JS，由 FastAPI 静态托管，无构建链。
- 依赖尽量少：`fastapi`、`uvicorn`、`python-multipart`；测试用 `pytest`、`httpx`。
- 项目虚拟环境位于 `/opt/kdev/agents/wenhu.shan/venvs/file-ops`（共享机 R3 约定）。

## 3. 目录结构

```
file-ops/
  app/
    __init__.py
    main.py          # FastAPI 应用、路由、启动时后台清理任务
    config.py        # 环境变量配置与校验（非法值启动即失败）
    db.py            # SQLite 连接与建表、事务辅助
    auth.py          # 密码哈希、会话、当前用户依赖
    files.py         # 文件 API 与存储操作
    shares.py        # 分享 API 与公开分享访问
    cleanup.py       # 过期文件/分享清理逻辑 + python -m app.cleanup 入口
    static/
      index.html
      app.js
      style.css
  tests/
    conftest.py
    test_auth.py
    test_files.py
    test_shares.py
    test_cleanup.py
    test_config.py
    test_e2e_flow.py
  docs/
    superpowers/specs/2026-12-14-file-ops-design.md
    build-spec.md / test-spec.md / config-spec.md / dev-log.md 等（实现阶段补齐）
  AGENTS.md
  pyproject.toml
  README.md
```

## 4. 数据模型

- `users(id TEXT PK, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, created_at INTEGER NOT NULL)`
  - 用户名：3–64 字符，仅 `[A-Za-z0-9_.-]`；密码：8–128 字符。
- `sessions(token_hash TEXT PK, user_id TEXT NOT NULL, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL)`
  - Cookie 里存随机 token（`secrets.token_urlsafe(32)`），库里存其 SHA-256，避免库泄露即会话泄露。Cookie 名 `session`，`HttpOnly; SameSite=Lax; Path=/`。会话默认 7 天过期。
- `files(id TEXT PK, user_id TEXT NOT NULL, original_name TEXT NOT NULL, stored_name TEXT NOT NULL, size INTEGER NOT NULL, content_type TEXT, created_at INTEGER NOT NULL, expires_at INTEGER NULL)`
  - 所有时间戳统一 UTC epoch 秒；`expires_at` 为 NULL 表示永不过期。
- `shares(id TEXT PK, file_id TEXT NOT NULL, token TEXT UNIQUE NOT NULL, created_at INTEGER NOT NULL, expires_at INTEGER NULL, max_downloads INTEGER NULL, download_count INTEGER NOT NULL DEFAULT 0, revoked_at INTEGER NULL)`
  - `max_downloads` 为 NULL 表示不限。
- 表间外键开启 `PRAGMA foreign_keys=ON`，删除文件时级联删除其 shares。

## 5. HTTP 接口

### 认证
- `POST /api/auth/register` `{username, password}` → 201，同时建立会话。
- `POST /api/auth/login` `{username, password}` → 200 + Set-Cookie；失败 401（统一错误，区分于 404/422）。
- `POST /api/auth/logout` → 204，删除会话与 Cookie。
- `GET /api/auth/me` → 200 `{username}` 或 401。

### 文件（需登录，只能操作自己的文件）
- `GET /api/files` → 返回未过期文件列表：`{id, original_name, size, content_type, created_at, expires_at, shares: [{id, token, expires_at, max_downloads, download_count}]}`。
- `POST /api/files`：multipart，字段 `file`（必填）、`expires_in_seconds`（可选非负整数，覆盖全局默认）。`expires_in_seconds` 为 0 或全局默认 0 表示永不过期。超 `MAX_UPLOAD_SIZE` 返回 413。流式写盘，先写临时文件再原子 rename，失败时清理临时文件。
- `GET /api/files/{id}/download`：本人且未过期才可下载，返回原文件名（RFC 5987 `Content-Disposition`）；不存在/非本人/已过期一律 404。
- `DELETE /api/files/{id}`：删除 DB 记录及所有分享，再删磁盘文件（磁盘文件缺失不报错）；非本人 404。

### 分享
- `POST /api/files/{id}/shares`：仅文件所有者，请求体 `{"expires_in_seconds": int | null, "max_downloads": int | null}`（字段可省略/为 null）；`max_downloads` 若给则必须为正整数；`expires_in_seconds` 为 0 或不给表示链接不过期。返回分享对象。
- `DELETE /api/shares/{id}`：仅所有者，设置 `revoked_at`（取消分享）。
- 公开访问（无需登录）：
  - `GET /s/{token}`：HTML 页面，展示文件信息（原文件名、大小）与下载按钮；失效时页面返回 410 并渲染对应状态（链接不存在 / 已取消 / 链接已过期 / 文件已过期 / 次数已用尽）。
  - `GET /s/{token}/download`：成功下载时原子 `download_count += 1`（条件更新 `download_count < max_downloads`）；状态判断顺序：不存在 → 已取消 → 链接过期 → 文件已过期/已删除 → 次数用尽。失效状态均返回 410（页面端按状态渲染不同文案），成功返回文件流。计数在确认文件内容存在后才递增，文件缺失不消耗下载次数。

## 6. 过期自动删除

- 配置：
  - `DEFAULT_EXPIRE_SECONDS`（默认 `0`，`0` 表示默认不过期）
  - `CLEANUP_INTERVAL_SECONDS`（默认 `300`，必须 > 0）
- 惰性校验：文件下载、列表、分享访问时都按 `expires_at <= now` 判定过期，不依赖清理任务是否已运行。
- 后台任务：FastAPI lifespan 启动一个 `asyncio` 任务，每 `CLEANUP_INTERVAL_SECONDS` 调用 `cleanup_once(settings)`；关闭时取消任务。
- `cleanup_once()` 行为（幂等）：删除所有 `expires_at <= now` 的文件的磁盘文件与 DB 记录（含其分享）；删除已过期（`expires_at <= now`）且未取消的分享记录（或将其标记失效；本设计直接删除过期分享行）；记录日志（数量即可，不打印敏感内容）。
- 入口：`python -m app.cleanup` 执行一次 `cleanup_once()`，便于测试与手动触发。

## 7. 配置（环境变量）

| 变量 | 默认值 | 校验 |
|---|---|---|
| `DATA_DIR` | `./data` | 可创建目录；SQLite 位于 `$DATA_DIR/fileops.db` |
| `STORAGE_DIR` | `$DATA_DIR/files` | 可创建目录 |
| `HOST` | `127.0.0.1` | 字符串 |
| `PORT` | `8000` | 1–65535 整数 |
| `DEFAULT_EXPIRE_SECONDS` | `0` | 非负整数 |
| `CLEANUP_INTERVAL_SECONDS` | `300` | 正整数 |
| `MAX_UPLOAD_SIZE` | `1073741824`（1 GiB） | 正整数 |
| `SESSION_EXPIRE_SECONDS` | `604800`（7 天） | 正整数 |

非法值启动即失败（抛出明确异常，进程退出非 0）。

## 8. 前端

单页 `index.html` + `app.js`：
- 未登录：注册/登录表单。
- 已登录：上传区（文件选择 + 过期时间选择：默认/1 小时/1 天/7 天/自定义秒数）、文件列表（文件名、大小、过期时间、分享按钮、删除按钮）、创建分享时填写有效期与下载次数上限，展示分享链接（`/s/{token}`）与取消分享按钮。
- 遵守 D16：不写解释性文案/副标题；只保留控件标签、状态与必要错误提示。
- 页面所有动态内容用 `textContent` 写入，避免 XSS。

## 9. 错误处理与安全

- 所有 SQL 用参数化查询。
- 上传文件名只用于展示与 `Content-Disposition`（转义/编码），落盘名与请求参数无关。
- 下载与分享访问不暴露文件系统路径。
- 未登录访问 `/api/*` 返回 401；访问他人资源返回 404，不泄露资源是否存在。
- 配置解析与目录创建在启动阶段完成。
- 记录基本请求日志；不打印密码、会话 token、分享 token 全文。

## 10. 测试计划

- `tests/conftest.py`：用 `tmp_path` 构造 `Settings`，创建全新应用与 `TestClient`。
- 认证：注册/登录/登出/me；错误密码 401；重复用户名 409；会话失效后 401。
- 文件：上传→列表→下载（内容与文件名一致）→删除；未登录 401；用户 B 看不到/下不到/删不到 A 的文件（404）；超限 413；非法 `expires_in_seconds` 422。
- 分享：创建→公开页→下载；无限制多次下载；`max_downloads` 用尽后 410；分享过期 410；取消后 410；文件过期后 410；取消分享/非本人 404。
- 清理：`cleanup_once` 删除过期文件的磁盘文件与 DB 行、保留未过期文件、删除过期/取消 shares；`python -m app.cleanup` 可运行。
- 配置：非法 `PORT`、负 `DEFAULT_EXPIRE_SECONDS`、0 `CLEANUP_INTERVAL_SECONDS` 启动失败。
- 端到端：注册→上传→分享→匿名下载→删除→分享 410 全流程。
- 每个异常路径都同时验证正常路径仍可用，确保测试可杀死变异。

## 11. 非目标与假设

- 单机单进程部署；SQLite 写并发由 WAL + 短事务承受，不做多实例共享。
- 不做 CSRF token（同源 + `SameSite=Lax` Cookie；状态变更全部为 JSON POST/DELETE）。
- 分享下载次数默认按成功开始下载计数。
