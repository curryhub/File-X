# File X：Vue 重构 + 安全加固 + 输错密码清空数据 + 多级文件夹 设计文档

日期：2026-12-15
状态：待用户审阅
前序设计：`docs/superpowers/specs/2026-12-14-file-x-design.md`

## 1. 目标

在现有 File X（FastAPI + SQLite + 本地磁盘）基础上：

1. 前端用 **Vue 3 + Vite** 重构，保留全部现有功能与视觉风格。
2. 后端加固账号与文件安全（CSRF、安全响应头、会话轮换、密码策略、文件/目录权限、文件名清洗）。
3. 新增“登录密码连续输错 N 次清空该账号文件”策略，N 可配置。
4. 新增多级文件夹：创建、进入、递归删除、上传到指定文件夹、移动文件；分享仍只针对单个文件。

非目标：文件夹重命名/分享、管理员后台、找回密码、多实例部署、对象存储。

## 2. 前端（Vue 3 + Vite）

### 2.1 工程结构

```
frontend/
  package.json          # vue, vite, @vitejs/plugin-vue；pnpm
  vite.config.js        # base: "/static/", outDir: "../app/static/dist", emptyOutDir
  index.html
  src/
    main.js
    App.vue
    style.css           # 由现有设计 tokens 迁移
  public/
    logo.svg            # File X 品牌 logo（圆角渐变方块 + 文档 + X 标识）
    favicon.svg         # 站点图标
    api.js              # fetch/XHR 封装，自动带 CSRF 头
    components/
      AuthView.vue
      AppHeader.vue
      FolderBar.vue     # 面包屑 + 新建文件夹 + 文件夹列表/删除
      UploadForm.vue    # XHR 上传进度、过期分钟、目标为当前文件夹
      FileTable.vue     # 文件表（响应式堆叠）、下载/分享/移动/删除
      ShareDialog.vue   # 原生 <dialog>，有效期分钟、次数上限、取消分享
      MoveDialog.vue    # 移动文件到文件夹（树形/缩进 select）
      EmptyState.vue
```

- 构建产物输出 `app/static/dist/`（gitignore，不入库）；后端 `GET /` 返回 `app/static/dist/index.html`，`/static` 继续挂载 `app/static/`。
- 删除旧 `app/static/{index.html,app.js,style.css}`。
- 运行与测试前需 `pnpm --dir frontend install && pnpm --dir frontend build`；pnpm store 使用 `/opt/kdev/cache/pnpm`。
- 功能与交互保持一致：无解释性文案（D16）、空态标签、深浅色、移动端堆叠表格、上传进度条、分钟单位。
- **Logo**：新增 `frontend/public/logo.svg`（靛蓝→紫渐变圆角方块，内含白色文件轮廓与 X 标记）与 `favicon.svg`；登录卡片与顶栏品牌处展示 logo（`/static/logo.svg`），页面 `<link rel="icon" href="/static/favicon.svg">`。

### 2.2 CSRF 配合

- 前端 `api.js` 在写操作（POST/PUT/PATCH/DELETE）自动读取 `csrf_token` Cookie 并发送 `X-CSRF-Token` 头；XHR 上传同样携带。
- 页面加载时若没有 `csrf_token`，先 `GET /api/auth/csrf`。

## 3. 后端安全加固

### 3.1 CSRF（双提交 Cookie）

- Cookie `csrf_token`（`SameSite=Lax; Path=/`，非 HttpOnly，供 JS 读取），由 `GET /` 与 `GET /api/auth/csrf` 下发（若已有则复用）。
- 中间件对 `/api/*` 的 `POST/PUT/PATCH/DELETE` 校验 `X-CSRF-Token` 头与 Cookie 常量时间相等；不匹配/缺失返回 403 `{"detail":"csrf failed"}`。
- 公开分享下载 `GET /s/{token}/download` 是只读 GET，不要求 CSRF。

### 3.2 安全响应头（全局中间件）

- `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`

### 3.3 会话与认证

- 登录成功时丢弃旧会话并签发新 token（防会话固定）；注册同现行为。
- Cookie 增加 `secure` 配置：`COOKIE_SECURE`（默认 `false`，HTTPS 部署设为 `true`）。
- 密码策略：长度 10–128，至少包含 1 个字母和 1 个数字（Pydantic 校验，422）。
- 登录失败响应统一 401 `{"detail":"invalid credentials"}`（不区分用户不存在/密码错误/被清空）。

### 3.4 文件与存储

- 上传文件名清洗：去控制字符（`\r\n\t\0` 等）、去首尾空白、取 basename、长度上限 200（按字符截断，尽量保留扩展名）；清洗后为空则用 `unnamed`。
- `DATA_DIR` 与 `STORAGE_DIR` 创建后 chmod 0700；SQLite 文件 chmod 0600；上传临时文件保持 0600，落盘后 chmod 0600。
- 下载继续使用 `FileResponse` + `attachment` + RFC 5987 编码；全局 `nosniff`。
- 上传仍按字节流计数限 `MAX_UPLOAD_SIZE`（413）；用户隔离继续返回 404。

## 4. 输错 N 次密码清空数据

### 4.1 配置

- 新增环境变量 `MAX_LOGIN_FAILURES`，默认 `5`，取值 ≥ 0，`0` 表示禁用该功能。
- 新增环境变量 `COOKIE_SECURE`，默认 `false`，取值 `true/false`（非法值启动失败）。

### 4.2 计数与行为

- 新表 `login_failures(username TEXT PRIMARY KEY, failed_count INTEGER NOT NULL, updated_at INTEGER NOT NULL)`。
- 登录请求校验失败时：
  1. 用 `INSERT ... ON CONFLICT DO UPDATE` 原子递增该用户名的 `failed_count`（不存在的用户名也记录，之后不触发清空，避免用户枚举差异）。
  2. 若该用户名存在且 `failed_count >= MAX_LOGIN_FAILURES`（且 N > 0）：执行清空流程。
- 清空流程（同一事务 + 磁盘清理）：
  1. 收集该用户所有文件的 `stored_name`。
  2. 删除该用户所有 `files`（级联 `shares`）与 `folders`。
  3. 删除该用户所有 `sessions`。
  4. 重置/删除其 `login_failures` 记录。
  5. 提交后逐个 `unlink` 磁盘文件（缺失忽略）。
  6. 写 warning 日志：用户名、删除文件数（不记录密码）。
- 登录成功：删除该用户名的 `login_failures` 记录。
- 账号保留，用户可用正确密码重新登录（数据已清空）。
- 已知风险（明确接受）：任何人只要知道用户名，即可故意输错 N 次清空该账号文件；这是需求固有属性，文档与日志保留痕迹。

## 5. 多级文件夹

### 5.1 数据模型

- 新表 `folders`：

```sql
folders(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  parent_id TEXT REFERENCES folders(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  created_at INTEGER NOT NULL
)
```

- 唯一约束：同一用户、同一父目录下文件夹名唯一（用 `UNIQUE INDEX ON folders(user_id, COALESCE(parent_id, ''), name)`；删除用级联）。
- `files` 新增列 `folder_id TEXT REFERENCES folders(id) ON DELETE CASCADE`（可为 NULL 表示根目录）。`init_db` 负责对旧库执行 `ALTER TABLE` 补列并建索引 `idx_files_folder`。
- 创建文件夹校验：`name` 去首尾空白后 1–100 字符，不含 `/`、`\`、控制字符，不等于 `.`/`..`；`parent_id` 必须属于当前用户，否则 404；同层重名 409；嵌套深度上限 20（超出 422）。
- 删除文件夹递归：收集子树内所有文件 `stored_name` → 删除目标文件夹（DB 级联子文件夹、文件、分享）→ 提交 → unlink 磁盘文件。

### 5.2 接口（均需登录 + CSRF）

- `GET /api/folders?parent_id=<id|空>`：列出当前用户在指定父目录下的文件夹（默认根目录），返回 `{id, name, parent_id, created_at}`。
- `GET /api/folders/{id}`：返回 `{folder, breadcrumbs: [{id, name}, ...], folders: [...子文件夹], files: [...]}`；非本人 404。
- `POST /api/folders` `{name, parent_id?: str|null}` → 201 文件夹对象。
- `DELETE /api/folders/{id}` → 204，递归删除；非本人 404。
- `GET /api/files?folder_id=<id|空>`：不传或空 = 根目录（`folder_id IS NULL`）；传 id 则校验归属（非本人 404）并只列该目录文件。返回项增加 `folder_id`。
- `POST /api/files` 增加可选表单字段 `folder_id`（归属校验，失败 404）。
- `PATCH /api/files/{id}` `{"folder_id": str | null}`：移动文件；目标文件夹归属校验；返回更新后的文件对象。
- 分享仍只针对文件（`POST /api/files/{id}/shares`），文件过期/删除行为不变。

## 6. 配置汇总（新增）

| 变量 | 默认值 | 校验 |
|---|---|---|
| `MAX_LOGIN_FAILURES` | `5` | ≥ 0 整数；0 禁用清空策略 |
| `COOKIE_SECURE` | `false` | `true`/`false`（大小写不敏感） |

## 7. 测试计划

- `tests/conftest.py`：client fixture 先获取 CSRF cookie 并设置 `X-CSRF-Token` 默认头；需要测试缺失 CSRF 的用例使用未带头/未带 cookie 的客户端或删除头。
- 安全：CSRF 缺失/错误 403 且正确头放行；安全响应头存在；登录轮换 session（旧 cookie 失效/变化）；密码策略（9 位、纯字母、纯数字 422；合法通过）；`COOKIE_SECURE=true` 时 Set-Cookie 含 `Secure`；文件名清洗（控制字符去除、超长截断）；目录/文件权限 0700/0600。
- 输错 N 次清空：N=5 时 4 次清空不触发、第 5 次清空该用户文件/分享/会话与磁盘内容、账号保留且正确密码可登录且列表为空、其他用户数据不受影响；成功登录重置计数；`MAX_LOGIN_FAILURES=0` 禁用；不存在用户名失败不报错也不影响现有用户。
- 文件夹：创建/列表/嵌套/面包屑；重名 409；非法名 422；跨用户访问 404；上传到文件夹；移动文件（含移回根目录）；按目录过滤列表；删除递归清理文件/分享/磁盘；深度上限；旧库迁移补列。
- 前端：构建后 `/` 返回 Vite 入口、静态资源可访问、`/healthz` 正常；`ui-copy-guard` 通过。
- 全量：`pnpm --dir frontend build` 后运行 `pytest -q`。

## 8. 已知取舍

- 资源文件（dist）不入库，运行/测试前必须构建前端；文档写明命令。
- CSRF 中间件对所有 `/api/*` 写请求生效，API 调用方需先 `GET /api/auth/csrf`。
- 清空策略为数据销毁型 DoS 面，按需求实现并记录。
- 无文件夹重命名与文件夹分享。
