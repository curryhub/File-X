# 构建与运行事实（file-ops）

## 工具链

- Python 3.13.5
- 虚拟环境：`/opt/kdev/agents/wenhu.shan/venvs/file-ops`（uv 0.12.12 创建）
- 无前端构建链；`app/static/` 直接由 FastAPI 托管

## 依赖

运行时：`fastapi==0.168.0`、`uvicorn==0.56.0`、`python-multipart==0.0.34`
开发：`pytest==9.2.0`、`httpx==0.29.0`
传递依赖：`starlette==1.10.0`、`pydantic==2.14.4`

## 安装

```bash
uv venv --python python3.13 /opt/kdev/agents/wenhu.shan/venvs/file-ops
uv pip install --python /opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python \
  fastapi uvicorn python-multipart pytest httpx
```

## 运行

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m app.main
```

默认监听 `127.0.0.1:8000`，可通过 `HOST` / `PORT` 覆盖（见 `config-spec.md`）。

## 数据布局

- `$DATA_DIR/fileops.db`：SQLite 元数据（WAL）
- `$STORAGE_DIR`：上传文件内容（随机 UUID 文件名），默认 `$DATA_DIR/files`

## 清理命令

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m app.cleanup
```

输出 `files=<n> shares=<n>`；退出码 0 表示成功。
