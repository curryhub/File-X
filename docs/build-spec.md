# 构建与运行事实（File X）

## 后端

- Python 3.13.5，虚拟环境 `/opt/kdev/agents/wenhu.shan/venvs/file-x`（uv 0.12.12 创建）
- 运行时依赖：`fastapi==0.168.0`、`uvicorn==0.57.0`、`python-multipart==0.0.34`
- 开发依赖：`pytest==9.2.0`、`httpx==0.29.0`
- 安装：

```bash
uv venv --python python3.13 /opt/kdev/agents/wenhu.shan/venvs/file-x
uv pip install --python /opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python \
  fastapi uvicorn python-multipart pytest httpx
```

## 前端

- Node v22.24.0（`/opt/node-v22.24.0-linux-x64`，`/usr/local/bin` 软链）、pnpm 12.4.2（npm -g），共享 store `/opt/kdev/cache/pnpm`
- `vue@3.5.47`、`vite@7.3.8`、`@vitejs/plugin-vue@6.1.1`
- 源码在 `frontend/`，`pnpm-lock.yaml` 入库；`node_modules/` 与构建产物 `app/static/dist/` 不入库
- 项目内 `frontend/.npmrc` 固定 `store-dir=/opt/kdev/cache/pnpm` 与 `package-import-method=copy`（共享 store 文件属主可能是其他用户，硬链接后 chmod 会 EPERM）
- `frontend/pnpm-workspace.yaml` 设置 `allowBuilds: { esbuild: true }`（pnpm 12 不再读 package.json 的 pnpm 字段，否则报 ERR_PNPM_IGNORED_BUILDS）
- 安装与构建：

```bash
pnpm --dir frontend install --child-concurrency=4
pnpm --dir frontend build
```

- Vite 配置：`base: "/static/"`，`outDir: "../app/static/dist"`，`emptyOutDir: true`
- 产物：`app/static/dist/index.html`、`assets/*`、`logo.svg`、`favicon.svg`；FastAPI `GET /` 返回 `dist/index.html`（未构建返回 503），`/static` 挂载 `dist/`

## 运行

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.main
```

## 数据布局

- `$DATA_DIR/file-x.db`：SQLite 元数据（WAL，0600）
- `$STORAGE_DIR`：上传文件内容（随机 UUID 文件名，目录 0700、文件 0600），默认 `$DATA_DIR/files`

## 清理命令

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.cleanup
```

输出 `files=<n> shares=<n>`；退出码 0 表示成功。
