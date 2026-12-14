# 开发日志（file-ops）

## 2026-12-14

- 需求确认：多用户登录、上传/下载/分享/删除、分享随机链接可限制有效期与下载次数、每文件可选过期 + 全局默认过期、后台定时清理。
- 设计文档：`docs/superpowers/specs/2026-12-14-file-ops-design.md`
- 实现计划：`docs/superpowers/plans/2026-12-14-file-ops-plan.md`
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
- 验证：全量 `pytest` 52 passed；真机 smoke（`/healthz`、注册、上传、首页、静态 JS）通过。
