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
