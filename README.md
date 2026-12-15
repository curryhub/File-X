# File X

自托管多用户文件管理程序：上传/下载/分享/删除、多级文件夹、文件过期自动删除、登录失败清空数据、Vue 3 前端。

## 快速开始

```bash
# 后端依赖
uv venv --python python3.13 /opt/kdev/agents/wenhu.shan/venvs/file-x
uv pip install --python /opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python \
  fastapi uvicorn python-multipart pytest httpx

# 前端构建（产物到 app/static/dist，不入库）
pnpm --dir frontend --store-dir /opt/kdev/cache/pnpm install --child-concurrency=4
pnpm --dir frontend build

# 运行
/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.main
```

打开 `http://127.0.0.1:8000/`。默认只监听回环地址；配置项见 `docs/config-spec.md`（`DATA_DIR`、`STORAGE_DIR`、`DEFAULT_EXPIRE_SECONDS`、`MAX_UPLOAD_SIZE`、`MAX_LOGIN_FAILURES`、`COOKIE_SECURE`、`PORT` 等）。

过期文件由进程内后台任务按 `CLEANUP_INTERVAL_SECONDS` 清理，也可手动执行：

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.cleanup
```

## 测试

```bash
pnpm --dir frontend build
/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m pytest -q
```

## 文档

- 设计：`docs/superpowers/specs/2026-12-14-file-x-design.md`、`docs/superpowers/specs/2026-12-15-vue-security-folders-design.md`
- 计划：`docs/superpowers/plans/2026-12-15-vue-security-folders-plan.md`
- 配置：`docs/config-spec.md` · 构建：`docs/build-spec.md` · 测试：`docs/test-spec.md` · 日志：`docs/dev-log.md`
