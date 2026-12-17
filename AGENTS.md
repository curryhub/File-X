# File X 项目规则

- 本机规则见 `/home/wenhu.shan/.kimi-code/AGENTS.md`。
- 后端虚拟环境：`/opt/kdev/agents/wenhu.shan/venvs/file-x`。
- 前端：`frontend/`（Vue 3 + Vite），依赖安装用 `pnpm --dir frontend install --child-concurrency=4`，构建 `pnpm --dir frontend build`（输出 `app/static/dist/`，不入库）。
- 测试：先构建前端，再 `/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m pytest -q`。
- 运行：`/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.main`（默认绑定 `127.0.0.1:8000`）。
- 清理：`/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.cleanup`。
- 安全：所有 `/api/*` 写请求需 `X-CSRF-Token`（与 `csrf_token` Cookie 一致）；`MAX_LOGIN_FAILURES` 默认 5（0 禁用），用户开启"登录失败清空"开关且达到次数时，清空**全部用户**的文件/文件夹/分享及磁盘内容，并注销该账号会话。
- 文档：设计 `docs/superpowers/specs/`，计划 `docs/superpowers/plans/`；事实清单见 `docs/build-spec.md`、`docs/config-spec.md`、`docs/test-spec.md`；过程记录见 `docs/dev-log.md`。
- UI 文案遵守 D16：不写解释性文案/副标题。
