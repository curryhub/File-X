# 配置事实（File X）

所有配置来自环境变量，由 `app/config.py:load_settings()` 解析；非法值在启动时抛 `ValueError` 并退出。

| 变量 | 默认值 | 校验 | 消费位置 |
|---|---|---|---|
| `DATA_DIR` | `./data` | 可创建目录（chmod 0700） | SQLite `$DATA_DIR/file-x.db`（`app/db.py`、`app/cleanup.py`） |
| `STORAGE_DIR` | `$DATA_DIR/files` | 可创建目录（chmod 0700） | 上传/下载/删除/清理（`app/files.py`、`app/shares.py`、`app/folders.py`、`app/cleanup.py`） |
| `HOST` | `127.0.0.1` | 字符串 | `app/main.py` 启动 uvicorn |
| `PORT` | `8000` | 1–65535 整数 | `app/main.py` 启动 uvicorn |
| `DEFAULT_EXPIRE_SECONDS` | `0` | ≥ 0 整数；0 表示默认不过期 | 上传未指定 `expires_in_seconds` 时（`app/files.py`） |
| `CLEANUP_INTERVAL_SECONDS` | `300` | ≥ 1 整数 | 后台清理循环间隔（`app/main.py`） |
| `MAX_UPLOAD_SIZE` | `1073741824`（1 GiB） | ≥ 1 整数 | 上传流式计数上限，超出 413（`app/files.py`） |
| `SESSION_EXPIRE_SECONDS` | `1800`（30 分钟） | ≥ 1 整数 | 访问令牌（session Cookie）有效期与 `max_age`（`app/auth.py`） |
| `REFRESH_TOKEN_EXPIRE_SECONDS` | `2592000`（30 天） | ≥ 1 整数 | 刷新令牌（`refresh_token` Cookie，Path `/api/auth`，存哈希于 `refresh_tokens` 表）有效期；`POST /api/auth/refresh` 单次使用轮换（`app/auth.py`） |
| `USER_STORAGE_QUOTA` | `0` | ≥ 0 整数；0 表示不限 | 每用户存储配额（按文件 size 汇总），上传/复制超出返回 413（`app/files.py`、`app/folders.py`） |
| `LOGIN_RATE_LIMIT` | `30` | ≥ 0 整数；0 禁用 | 每 IP 在窗口内允许的登录请求数，超出返回 429（`app/auth.py`） |
| `LOGIN_RATE_WINDOW_SECONDS` | `300` | ≥ 1 整数 | 登录限速窗口秒数（`app/auth.py`） |
| `REQUIRE_ACTIVATION_CODE` | `true` | `true`/`false` | 非首个注册用户是否需要管理员生成的激活码（`app/auth.py`） |
| `MAX_LOGIN_FAILURES` | `5` | ≥ 0 整数；0 全局禁用清空策略 | 登录密码连续输错达该次数且用户开关开启时清空系统内全部用户的文件/文件夹/分享及磁盘内容，并注销触发账号的会话（`app/auth.py`）；用户可在设置窗口通过 `GET/PATCH /api/settings` 开关 `users.wipe_on_failure`（旧库启动时自动补列，默认 1） |
| `COOKIE_SECURE` | `false` | `true`/`false`（大小写不敏感） | 会话与 CSRF Cookie 的 `Secure` 标记（`app/auth.py`、`app/security.py`） |

示例：

```bash
DATA_DIR=/home/wenhu.shan/file-x-data \
STORAGE_DIR=/home/wenhu.shan/file-x-data/files \
DEFAULT_EXPIRE_SECONDS=86400 \
MAX_UPLOAD_SIZE=104857600 \
MAX_LOGIN_FAILURES=5 \
COOKIE_SECURE=false \
/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.main
```
