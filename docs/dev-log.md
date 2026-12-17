# 开发日志（File X）

## 2026-12-14

- 需求确认：多用户登录、上传/下载/分享/删除、分享随机链接可限制有效期与下载次数、每文件可选过期 + 全局默认过期、后台定时清理。
- 设计文档：`docs/superpowers/specs/2026-12-14-file-x-design.md`
- 实现计划：`docs/superpowers/plans/2026-12-14-file-x-plan.md`
- 模板仓库 `http://192.168.176.164/dev-team/kos-template.git` 需要登录鉴权，本机未配置凭据，无法匿名克隆；项目按模板要求的文档结构自行建立 `AGENTS.md` 与 `docs/`。
- 实现提交：
  - `dabbc0f feat(config)` 配置、SQLite 表结构、项目骨架
  - `6fc80e8 feat(auth)` 注册/登录/会话/登出
  - `58e538f feat(files)` 上传/列表/下载/删除
  - `b590025 feat(shares)` 分享链接、次数/有效期限制、取消
  - `521035e feat(cleanup)` 后台清理任务与 `python -m app.cleanup`
  - `25ed2ae feat(ui)` 静态网页界面与 `/healthz`
- 决策记录：
  - 删除文件后其分享 token 返回 `not_found`（DB 级联删除），文件未删除但过期时返回 `file_expired`。
  - 浏览器/httpx 在 multipart 中会对引号、换行、角括号文件名做百分号编码，服务端按收到的文件名存储；下载响应使用 Starlette `FileResponse(filename=...)` 生成 RFC 5987 头（无 CR/LF 注入）。
- 验证：全量 `pytest` 57 passed；真机 smoke（`/healthz`、注册、上传、首页、静态 JS）通过。
- 独立复核后修复（2026-12-14，同一日）：
  - 分享 `expires_in_seconds=0` 与上传语义对齐为「不过期」（原先立即过期）。
  - 下载计数改为确认磁盘文件存在后再原子递增，文件缺失不再消耗次数。
  - 上传写盘后 DB 写入失败时回删已落盘文件；清理任务顺带清扫超过 24 小时的 `.tmp-*` 残留。
  - 清理任务记录 `files/shares` 数量日志。
  - 并发下载测试加强为 8 并发 / 上限 5，并断言 DB 计数恰为 5。

## 2026-12-15

- 项目更名为 **File X**（界面标题、README、文档标题、pyproject 包名）；目录 `file-x`、虚拟环境路径与 SQLite 文件名 `file-x.db` 保持不变。
- 更正上条：已按用户要求全面更名——仓库目录 `file-ops` → `file-x`、虚拟环境 → `/opt/kdev/agents/wenhu.shan/venvs/file-x`、SQLite 文件 `fileops.db` → `file-x.db`（现有 `data/fileops.db` 已迁移为 `data/file-x.db`）、设计/计划文档文件名中的 `file-ops` → `file-x`。上条中“保持不变”的说法作废。
- 2026-12-15 页面美化：卡片式布局、靛蓝主色设计 tokens、自动深/浅色（prefers-color-scheme）、粘性顶栏与表头、响应式表格（容器查询窄屏堆叠）、原生 dialog 遮罩与阴影、空状态“暂无文件”。仅改 `app/static/{style.css,index.html,app.js}`，接口与 DOM id 不变；57 项测试与 ui-copy-guard 通过。说明：本机 Chromium 缺 `libatk-1.0.so.0` 等系统库，无法启动真实浏览器截图验证，视觉结论未经真机屏幕实测。
- 2026-12-15 前端调整：上传改为 XHR 并显示进度条与百分比；文件自定义过期与分享链接有效期输入单位由秒改为分钟（提交时换算为秒，接口不变）；同时修复 `.auth` 的 `display:grid` 覆盖 `hidden` 属性导致登录区块始终可见的问题（补充 `[hidden]` 规则）。58 项测试与 ui-copy-guard 通过，仍未做浏览器实测。

## 2026-12-15（Vue 重构 + 安全 + 清空策略 + 文件夹）

- 设计：`docs/superpowers/specs/2026-12-15-vue-security-folders-design.md`；计划：`docs/superpowers/plans/2026-12-15-vue-security-folders-plan.md`。
- 安全：CSRF 双提交（`X-CSRF-Token` + `csrf_token` Cookie，写 `/api/*` 缺失/错误 403）；安全响应头（CSP/nosniff/X-Frame-Options/Referrer-Policy/Permissions-Policy）；登录会话轮换；`COOKIE_SECURE`；密码 10–128 位且含字母和数字（仅注册校验）；文件名去控制字符、限长 200、保留扩展名；目录 0700/DB 与文件 0600。
- 登录失败清空：`login_failures` 表 + `MAX_LOGIN_FAILURES`（默认 5，0 禁用）；达到阈值清空该账号文件、文件夹、分享、会话和磁盘文件，账号保留、计数清零、成功登录重置；日志仅记录 `login wipe user=<name> files=<n>`。
- 文件夹：`folders` 表 + `files.folder_id`（旧库自动 `ALTER TABLE` 迁移），多级、同层重名 409、深度上限 20、递归删除清理磁盘与分享，上传/列表/移动接口按文件夹作用域，跨用户 404。
- 前端：Vue 3 + Vite（`frontend/`，产物 `app/static/dist` 不入库），新 logo `logo.svg`/`favicon.svg`；AuthView/AppHeader/FolderBar/UploadForm/FileTable/ShareDialog/MoveDialog；XHR 上传进度、分钟单位、响应式与深浅色样式迁移。
- 验证：100 passed（先 `pnpm --dir frontend build`）；ui-copy-guard 通过；curl 冒烟覆盖 CSRF/文件夹/上传/分享/清空策略。
- 复核修复：清理任务顺带删除超过 30 天的 `login_failures` 记录；补充 `/` 下发 CSRF Cookie、所有写方法端点 CSRF 403、新配置校验的测试。
- 说明：本机 Chromium 仍缺 `libatk-1.0.so.0`，未做浏览器截图实测。

- 2026-12-15 pnpm 12 兼容修复：`frontend/pnpm-workspace.yaml` 改为 `allowBuilds: {esbuild: true}`（解决 ERR_PNPM_IGNORED_BUILDS）；`frontend/.npmrc` 设置共享 store + `package-import-method=copy`（解决共享 store 跨用户硬链接 chmod EPERM）。文档命令统一为 `pnpm --dir frontend install --child-concurrency=4`。

- 2026-12-15 前端交互调整：上传改为「上传文件」按钮 + 弹窗（支持选择文件/拖入、弹窗内进度条与过期设置）；新建文件夹改为「新建文件夹」按钮 + 小弹窗输入名称；两个入口放到文件夹栏右侧。`pnpm --dir frontend build`、UI 测试与 ui-copy-guard 通过。

- 2026-12-15 目录/操作区样式对齐网盘参考 + 设置窗口：面包屑改为“文件 / 文件夹 / 当前文件夹”（当前加粗）；操作区为深色「＋ 上传文件」与白底描边「新建文件夹」按钮并带 SVG 图标；顶栏用户名前增加齿轮设置按钮、退出改为图标按钮。设置窗口支持修改密码（`POST /api/auth/change-password`：校验当前密码、密码策略、轮换会话并注销其他会话、重置失败计数）与按账号开关“失败 N 次清空文件”（`GET/PATCH /api/settings`，`users.wipe_on_failure` 默认 1，旧库自动迁移）。108 项测试、ui-copy-guard 通过；仍受限于本机缺少 libatk 未做浏览器截图。
- 2026-12-15 目录展示并入文件列表：文件夹作为表格行排在文件前（文件夹图标 + 名称可点击进入，操作列“打开/删除”），移除上方独立文件夹卡片区；顶栏设置与退出图标按钮去掉边框和填充背景（悬停浅色底）。

- 2026-12-15 路径与工具栏微调：面包屑根节点文案改为“根目录”；「上传文件」「新建文件夹」按钮移到面包屑上方并缩小尺寸（36px 高、16px 图标）。

- 2026-12-15 文件列表新增“上传时间”列（文件夹行显示文件夹创建时间）；所有列表时间统一格式化为 `YYYY/MM/DD HH:mm`（只到分钟）。

- 2026-12-15 去除路径与操作按钮区外层卡片边框（去掉该区域 panel 卡片样式，内容直接置于背景上）。

- 2026-12-15 文件列表操作按钮（打开/下载/分享/移动/删除）改为无边框图标按钮，与顶栏设置/退出图标风格一致（带 aria-label/title）。

- 2026-12-15 批量操作与排序：新增 `POST /api/files/batch/{delete,move,download}`（批量删除/移动、zip 打包下载，归属校验、过期缺失跳过、重名去重）；文件列表增加多选/全选复选框与批量操作栏（下载/移动/删除/取消选择）；文件名、大小、上传时间、过期时间列支持点击表头排序，排序三角指示器仅在悬浮表头（或键盘聚焦）时显示，文件夹与文件一起排序；移动弹窗改为批量移动。115 项测试、ui-copy-guard 通过。

- 2026-12-15 行勾选框改为默认隐藏（表头全选框始终显示），鼠标悬浮行、键盘聚焦或已选中时显示；无 hover 的触屏设备保持常显。

- 2026-12-15 文件夹支持勾选：批量选择同时包含文件夹与文件；批量删除支持递归删除选中文件夹；批量移动支持移动文件夹（校验目标循环、深度上限、同层重名 409）；批量下载 zip 包含选中文件夹的目录结构（空文件夹生成目录项）。120 项测试通过。

- 2026-12-15 设置窗口“失败 N 次清空文件”勾选框改为开关（switch）样式控件。

- 2026-12-15 行操作按钮（打开/下载/分享/移动/删除）默认隐藏，鼠标悬浮文件行或行内键盘聚焦时显示；无 hover 的触屏设备保持常显。

- 2026-12-15 文件列表新增“类型”列（文件夹/图片/视频/音频/文档/压缩包/代码/安装包/其他，按扩展名与 content-type 推断），支持点击表头排序。

- 2026-12-15 超长文本处理：文件/文件夹名、面包屑、分享链接单行显示，超出部分省略号截断，悬浮通过 title 展示完整文本；文件表格改为固定布局并为各列设定宽度。

- 2026-12-15 操作按钮恢复常显（撤销悬浮才显示）；行勾选框保持悬浮/选中显示。

- 2026-12-15 修正：操作按钮恢复“悬浮到行才显示”，且操作列不再被超长文本的 overflow/ellipsis 裁切（action-cell 设为 overflow visible 并调整列宽/内边距）。

- 2026-12-15 令牌过期与刷新：访问令牌（session Cookie）默认 30 分钟（`SESSION_EXPIRE_SECONDS=1800`），新增刷新令牌（`refresh_token` Cookie，Path `/api/auth`，默认 30 天 `REFRESH_TOKEN_EXPIRE_SECONDS`，`refresh_tokens` 表存 SHA-256 哈希）；`POST /api/auth/refresh`（需 CSRF）校验后吊销旧刷新令牌并轮换签发新访问+刷新令牌；登出/改密/登录失败清空均吊销对应刷新令牌；清理任务删除过期刷新令牌；前端 `api()` 与 XHR 上传在 401 时自动单飞刷新并重试一次。130 项测试通过。

- 2026-12-15 管理员与后台管理：首个注册用户自动为管理员（`users.is_admin`，旧库自动补列并把最早注册用户提升为管理员）；`/api/auth/me` 返回 `is_admin`；新增 `/api/admin/users`（列出/设为管理员或取消/删除用户并清理全部数据）、`/api/admin/files`（列出全部用户文件/删除任意文件）；前端管理员顶栏显示盾牌管理按钮，管理弹窗包含用户管理与文件管理两个表格。137 项测试通过。

- 2026-12-15 分享弹窗默认值：链接有效期默认 10 分钟，下载次数默认 1 次（创建后重置回默认值）。

- 2026-12-15 管理员用户管理调整：用户列表新增“存储空间”列（按文件 size 汇总）；移除“设为管理员/取消管理员”与“文件管理”功能及对应后端接口（`/api/admin/files*`、`PATCH /api/admin/users/{id}` 均返回 404），仅保留用户列表与删除用户。136 项测试通过。

- 2026-12-15 输错密码清空策略范围调整：由“仅清空该账号文件”改为“清空系统内全部用户的文件/文件夹/分享及磁盘内容”（保留各用户账号；触发账号的会话和刷新令牌注销；清空全部失败计数）；设置窗口开关文案改为“输错 N 次清空全部文件”。137 项测试通过。

- 2026-12-15 设置窗口新增“修改用户名”：`POST /api/auth/change-username`（用户名规则同注册，重名 409），更新后清理相关登录失败计数并立即刷新顶栏用户名。140 项测试通过。

- 2026-12-15 管理员创建账号与激活码：管理员用户管理支持直接创建账号（`POST /api/admin/users`）与生成/查看激活码（`POST/GET /api/admin/activation-codes`）；非首个注册用户必须提供未使用的激活码（`GET /api/auth/registration-info` 告知前端，注册失败回滚不消耗激活码，激活码记录使用人）；新增 `REQUIRE_ACTIVATION_CODE` 开关（默认 true）。147 项测试通过（新增 `tests/test_activation.py`）。

- 2026-12-15 将管理员入口的名称由“管理”改为“后台管理”（顶栏按钮 tooltip/aria-label 与管理弹窗标题）。

- 2026-12-15 后台管理改为标签页（Tab）切换：用户管理与激活码不同时展示，点击标签切换功能。

- 2026-12-15 “全部补齐”批次（后端 + 前端 + 运维）：
  - 分享：访问密码（分享页表单、下载需 POST 密码校验）、页面剩余有效期倒计时（`share-countdown.js`）、分享弹窗复制链接/有效期/密码标记。
  - 激活码：批量生成、有效期、删除、激活/过期状态展示、复制；注册校验过期与单次使用。
  - 文件/文件夹：重命名、复制（含文件夹递归复制）、搜索+分页、图片/文本预览（≤5MB，inline）、单行操作图标；排序偏好本地持久化。
  - 上传：支持多选/拖入多个文件顺序上传与进度显示。
  - 账号与后台：IP 登录限速（`LOGIN_RATE_LIMIT`/`LOGIN_RATE_WINDOW_SECONDS`）、管理员禁用/启用用户与重置密码、审计日志（后台新 Tab）、退出其他设备（设置窗口）、每用户存储配额（`USER_STORAGE_QUOTA`）。
  - 健壮性：删除/清理磁盘异常不再 500、上传写盘移入线程池、非 UTF-8 文件名恢复、uvicorn 访问日志分享 token 脱敏、清理任务清扫 1 小时以上未引用孤儿文件。
  - 运维：`scripts/backup.sh`、`scripts/restore.sh`、`deploy/file-x.service`（systemd --user 示例）与部署文档；API 文档使用内置 `/docs`。159 项测试通过。

- 2026-12-15 搜索框移到上传文件/新建文件夹同行右侧，缩短搜索框，搜索按钮改为放大镜图标按钮。

- 2026-12-15 移除搜索按钮，搜索框回车直接搜索。

- 2026-12-17 分享下载页改版：`/s/{token}` 页面、密码页、密码错误页与 410 状态页统一为与主应用同一套设计语言的自包含卡片样式（内联 CSS、logo/文件/下载/警示图标全部内联 SVG，浅色/深色跟随 `prefers-color-scheme`）；新增 viewport 与 favicon、`noindex`；尺寸改为人类可读格式（KB/MB/GB），设置了下载上限时显示“已下载 n/m 次”；倒计时脚本支持天/小时格式（`N天 HH:MM:SS` / `H:MM:SS`）；密码错误页错误提示样式化并自动聚焦输入框。161 项测试通过。

- 2026-12-17 部署文档更新：修正 `deploy/docker/README.md` 数据卷名前缀（compose 项目名为 `docker`，卷名 `docker_file-x-data`，备份示例与说明同步）；`deploy/systemd/README.md` 与 `deploy/README.md` 新增"更新版本"一节（`install.sh` 仅在前端产物缺失时构建、`enable --now` 不重启已运行服务，更新需手动 `pnpm build` + 重跑安装脚本 + 显式 restart；Docker 路径 `docker compose up -d --build`）。

- 2026-12-17 新增 `deploy/systemd/uninstall.sh`：停止并禁用 `file-x.service`、移除渲染后的 unit 文件并 daemon-reload；默认保留数据/配置/虚拟环境（执行前打印路径），`--purge-config` 删 env 文件，`--purge-data` 删数据/存储目录（TTY 需输入 `yes`，非交互需 `-y`；内置 `/`、`$HOME` 等危险路径拒绝逻辑）；linger 默认保留并提示关闭命令。docker 卸载步骤与顶层/子 README"卸载"一节同步补充。已在隔离目录实测：普通卸载、purge-config、非交互拒绝、`-y` 强制、危险路径守护五个分支。

- 2026-12-17 分享页样式修复与居中改版：根因为全局 CSP `style-src 'self'` 拦截页面内联 `<style>`，导致 `/s/{token}` 实际以浏览器默认样式左对齐呈现；现将分享页样式移至 `frontend/public/share.css`（构建输出 `/static/share.css`，由 `shares.py` 以 `<link rel="stylesheet">` 引用，符合 `style-src 'self'`），页面不再含内联样式。布局改为全居中卡片：品牌行、64px 文件图标、文件名、元信息、下载按钮、倒计时、错误/密码提示全部水平居中，卡片在视口水平与垂直居中；密码表单标签左对齐。161 项测试通过，真实 HTTP 验证 CSP 头与 `share.css` 200、渲染几何断言卡片中心与视口中心重合（浅/深色、密码页、403/410 页）。

- 2026-12-17 uninstall.sh 新增 `--all` 完全卸载：等效 `--purge-config` + `--purge-data` + 删除 `VENV_DIR`（确认逻辑统一，非交互需 `-y`，取消时不删任何数据/配置/虚拟环境）；修正逗号后空格格式，同步 systemd README 与顶层 deploy README。

- 2026-12-17 systemd 部署改为自包含便携包：清空 `deploy/systemd/` 后重建为可直接拷贝到其他机器的目录——内置 `app/`（后端+已构建前端）、`python/`（便携 CPython 3.13 + 运行时依赖，裁剪 tcl/tk/test/pip/pycache）、`file-x.service` 模板、`file-x.env.example`、`install.sh`（复制到安装目录并渲染/启用服务，目标机无需 Python/uv/pnpm）、`uninstall.sh`（`--all` 删除配置+数据+程序目录）、`README.md`。实测打包运行时独立启动服务（healthz/index/share.css 200）、install 渲染与 fake systemctl 调用、uninstall 各分支。

- 2026-12-17 systemd 部署改为单文件可执行 + 安装脚本：撤销上一版直接入库的 `deploy/systemd/app|python`；新增 `deploy/systemd/build.sh`（临时组装后端+已构建前端+便携 CPython 3.13 运行时与依赖，gzip 打包并拼接自解压 launcher，输出 `deploy/systemd/dist/file-x` 约 30MB，可 `./file-x` 直接运行，首次解压到旁边 `.file-x-<build-id>` 或 `$FILEX_EXTRACT_DIR`/缓存）；`install.sh` 改为安装该可执行文件并渲染 `ExecStart=<APP_DIR>/file-x` 的 unit；`uninstall.sh` 保留默认/`--purge-*`/`--all`；新增 `deploy/systemd/.gitignore` 忽略 dist 与解压目录。实测 build 产物直接运行 healthz/index/share.css 200，fake systemctl 下 install、已安装 file-x 运行、uninstall 默认与 `--all` 全通过。

- 2026-12-17 顶栏设置图标旁新增深浅模式切换按钮（light 显示月亮/切深色，dark 显示太阳/切浅色，含 aria-label/title）；新增 `frontend/src/theme.js`（localStorage 记忆 `file-x-theme`，无记录时跟随系统 prefers-color-scheme，启动时立即应用），`style.css` 深色变量由 `@media (prefers-color-scheme: dark)` 改为 `:root[data-theme="dark"]` 并同步 `color-scheme`；`AppHeader`/`App` 接入状态。已重新构建前端与 `deploy/systemd/dist/file-x`，161 项测试通过。

- 2026-12-17 Docker 部署更新与实测：`.dockerignore` 补全嵌套 `__pycache__`/`*.pyc`/`.pytest_cache`/`node_modules`/`.env` 排除，`deploy/docker/.env.example` 同步 `MAX_LOGIN_FAILURES` 清理语义说明；用本机 Docker 完整 `docker build` 通过，容器端到端实测：非 root 用户 `filex`、健康检查转 healthy、`/` 200、`/static/share.css` 200（含外部样式链）、注册/上传/带密码分享（403→POST 密码后 200 下载内容正确），命名卷重启容器后数据保留。

- 2026-12-17 搜索框前新增“我的分享”按钮与弹窗：后端新增 `GET /api/shares`（当前用户未撤销、未过期且未用尽的分享，联表带出文件 id/名称/大小/folder_id/下载次数/有效期/是否有密码，按创建时间倒序）；前端新增 `SharedFilesDialog.vue`（列表展示文件名、下载次数、有效期、密码标记、分享链接，支持复制链接/下载命令/取消分享并刷新列表），`App.vue` 在搜索框前加按钮并接入弹窗，`style.css` 补充样式；`tests/test_shares.py` 新增接口测试。前端已重建、`deploy/systemd/dist/file-x` 已重打包，全量测试 163 项通过。

- 2026-12-17 后台管理新增“伪装登录”：`sessions`/`refresh_tokens` 增加 `impersonator_id` 字段（旧库自动补列），`get_current_user` 关联伪装管理员信息，`require_admin` 在伪装状态下拒绝，刷新令牌保留伪装身份；新增 `POST /api/admin/users/{id}/impersonate`（仅管理员、不能伪装自己/管理员/禁用用户，签发目标用户会话+刷新令牌并记录审计 `admin_impersonate`）与 `POST /api/auth/stop-impersonating`（恢复原管理员会话并记录 `admin_stop_impersonate`）；`/api/auth/me` 在伪装时附加 `impersonated`/`impersonator`；`AdminPanel.vue` 用户行加“伪装登录”按钮，`AppHeader.vue` 显示伪装标记与“退出伪装”按钮。新增 2 项测试，全量 165 项通过，前端与 `file-x` 包已重建。

- 2026-12-17 `deploy/systemd/build.sh` 现在总是先执行 `pnpm --dir frontend build`（缺 node_modules 时先 install，无 pnpm 则报错退出），不再仅在 dist 缺失时构建；同步更新 `deploy/README.md`、`deploy/systemd/README.md`。
