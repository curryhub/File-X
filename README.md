# File X

自托管多用户文件管理程序：上传、下载、分享、多级文件夹、文件过期自动清理、登录失败清空数据，FastAPI 后端 + Vue 3 前端。

## 功能

- **账号与安全**：首个注册用户为管理员，其余用户需激活码（`REQUIRE_ACTIVATION_CODE`，默认开启）或由管理员创建；访问令牌 + 刷新令牌会话；密码强度校验；`/api/*` 写请求要求 `X-CSRF-Token`；登录 IP 限速（`LOGIN_RATE_LIMIT` / `LOGIN_RATE_WINDOW_SECONDS`）；用户开启"登录失败清空"开关后，连续输错密码达到 `MAX_LOGIN_FAILURES`（默认 5，0 禁用）即清空**所有用户**的文件、文件夹、分享与磁盘内容，并注销该账号的全部会话。
- **文件与文件夹**：多级文件夹；上传（多选、拖拽、进度、过期时间）、重命名/移动/复制/删除/预览、搜索分页、排序；批量删除/移动/下载 zip；每用户存储配额 `USER_STORAGE_QUOTA`。
- **分享**：有效期、下载次数上限、访问密码、复制链接、各系统下载命令、倒计时；分享页匿名访问。
- **设置**：修改用户名/密码、查看并退出其他会话/指定会话、开关登录失败清空策略。
- **后台管理**：用户（创建/禁用/重置密码/删除及用量统计）、激活码（批量生成/有效期/删除）、审计日志。
- **运维**：过期文件与分享自动清理、备份/恢复脚本、systemd 与 Docker 部署。

## 快速开始

### 环境要求

- Python >= 3.13、[uv](https://docs.astral.sh/uv/)
- Node.js 22、pnpm 12

### 安装与构建

```bash
# 后端依赖
uv venv --python python3.13 .venv
uv pip install --python .venv/bin/python \
  fastapi uvicorn python-multipart pytest httpx

# 前端构建（产物输出到 app/static/dist，不入库）
pnpm --dir frontend install --child-concurrency=4
pnpm --dir frontend build
```

### 运行

```bash
.venv/bin/python -m app.main
```

默认监听 `127.0.0.1:8000`（`HOST` / `PORT` 可改）。访问 `http://127.0.0.1:8000/`；健康检查 `GET /healthz`；API 文档 `http://127.0.0.1:8000/docs`（Swagger UI）或 `/openapi.json`。前端未构建时 `GET /` 返回 503。

## 配置

全部配置来自环境变量，非法值在启动时报错退出。常用变量：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATA_DIR` | `./data` | 数据目录（SQLite 元数据所在） |
| `STORAGE_DIR` | `$DATA_DIR/files` | 上传文件内容目录 |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | 监听地址 |
| `DEFAULT_EXPIRE_SECONDS` | `0` | 文件默认过期秒数，0 为永不过期 |
| `CLEANUP_INTERVAL_SECONDS` | `300` | 后台清理任务间隔 |
| `MAX_UPLOAD_SIZE` | `1073741824` | 单文件上传上限（字节） |
| `SESSION_EXPIRE_SECONDS` | `1800` | 访问令牌有效期 |
| `REFRESH_TOKEN_EXPIRE_SECONDS` | `2592000` | 刷新令牌有效期 |
| `USER_STORAGE_QUOTA` | `0` | 每用户存储配额（字节），0 为不限制 |
| `LOGIN_RATE_LIMIT` / `LOGIN_RATE_WINDOW_SECONDS` | `30` / `300` | 每 IP 登录限速，0 禁用 |
| `REQUIRE_ACTIVATION_CODE` | `true` | 注册是否需要激活码 |
| `MAX_LOGIN_FAILURES` | `5` | 触发清空的连续失败次数，0 禁用 |
| `COOKIE_SECURE` | `false` | Cookie 是否仅经 HTTPS 发送 |

完整说明见 `docs/config-spec.md`。

数据布局：SQLite 元数据位于 `$DATA_DIR/file-x.db`，上传内容位于 `$STORAGE_DIR`（默认 `$DATA_DIR/files`），目录权限 0700、文件 0600。

## 测试

先构建前端（UI 测试依赖 `app/static/dist/index.html`），再运行测试：

```bash
pnpm --dir frontend install --child-concurrency=4
pnpm --dir frontend build
.venv/bin/python -m pytest -q
```

## 部署与运维

- **systemd**：`./deploy/systemd/build.sh` 打包为单个自包含可执行文件 `deploy/systemd/dist/file-x`（内置运行时与已构建前端，可直接 `./file-x` 运行）；部署用 `./deploy/systemd/install.sh --user` 或 `sudo ./deploy/systemd/install.sh --system`，详见 `deploy/systemd/README.md`。
- **Docker**：`deploy/docker/`，`cd deploy/docker && cp .env.example .env && docker compose up -d --build`，详见 `deploy/docker/README.md`。
- **备份/恢复**：`scripts/backup.sh`、`scripts/restore.sh`（恢复前先停服务），详见 `deploy/README.md`。
- **日志**：由 journald / `docker compose logs` 管理；访问日志中的分享 token 已过滤为 `/s/<redacted>`。

### 清理

进程内后台任务按 `CLEANUP_INTERVAL_SECONDS`（默认 300 秒）清理过期文件与分享；也可手动执行：

```bash
.venv/bin/python -m app.cleanup
```

输出 `files=<n> shares=<n>`，退出码 0 表示成功。

## 项目结构

```
app/          FastAPI 后端（auth / files / folders / shares / settings / admin / audit / cleanup）
app/static/   前端构建产物 dist/（不入库）
frontend/     Vue 3 + Vite 前端源码
tests/        pytest 测试
scripts/      备份 / 恢复脚本
deploy/       systemd 与 Docker 部署文件
docs/         设计、计划、配置 / 构建 / 测试规范与开发日志
```

## 文档

- 设计：`docs/superpowers/specs/2026-12-14-file-x-design.md`、`docs/superpowers/specs/2026-12-15-vue-security-folders-design.md`
- 计划：`docs/superpowers/plans/2026-12-14-file-x-plan.md`、`docs/superpowers/plans/2026-12-15-vue-security-folders-plan.md`
- 配置：`docs/config-spec.md` · 构建：`docs/build-spec.md` · 测试：`docs/test-spec.md` · 开发日志：`docs/dev-log.md`
