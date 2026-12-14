# 配置事实（file-ops）

所有配置来自环境变量，由 `app/config.py:load_settings()` 解析；非法值在启动时抛 `ValueError` 并退出。

| 变量 | 默认值 | 校验 | 消费位置 |
|---|---|---|---|
| `DATA_DIR` | `./data` | 可创建目录 | SQLite 路径 `$DATA_DIR/fileops.db`（`app/db.py`、`app/cleanup.py`） |
| `STORAGE_DIR` | `$DATA_DIR/files` | 可创建目录 | 上传/下载/删除/清理（`app/files.py`、`app/shares.py`、`app/cleanup.py`） |
| `HOST` | `127.0.0.1` | 字符串 | `app/main.py` 启动 uvicorn |
| `PORT` | `8000` | 1–65535 整数 | `app/main.py` 启动 uvicorn |
| `DEFAULT_EXPIRE_SECONDS` | `0` | ≥ 0 整数；0 表示默认不过期 | 上传未指定 `expires_in_seconds` 时（`app/files.py`） |
| `CLEANUP_INTERVAL_SECONDS` | `300` | ≥ 1 整数 | 后台清理循环间隔（`app/main.py`） |
| `MAX_UPLOAD_SIZE` | `1073741824`（1 GiB） | ≥ 1 整数 | 上传流式计数上限，超出返回 413（`app/files.py`） |
| `SESSION_EXPIRE_SECONDS` | `604800`（7 天） | ≥ 1 整数 | 会话有效期与 Cookie `max_age`（`app/auth.py`） |

示例：

```bash
DATA_DIR=/home/wenhu.shan/file-ops-data \
STORAGE_DIR=/home/wenhu.shan/file-ops-data/files \
DEFAULT_EXPIRE_SECONDS=86400 \
MAX_UPLOAD_SIZE=104857600 \
/opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m app.main
```
