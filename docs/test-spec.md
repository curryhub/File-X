# 测试事实（file-ops）

## 命令

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m pytest -q
```

2026-12-14 全量结果：57 passed（1 条 StarletteDeprecationWarning，来自 TestClient/httpx 组合，不影响结果）。

## 测试文件

| 文件 | 覆盖 |
|---|---|
| `tests/test_config.py` | 默认值、目录创建、6 类非法配置启动失败 |
| `tests/test_db.py` | 四张表、外键级联、WAL |
| `tests/test_auth.py` | 注册/登录/登出/me、重复用户名、错误密码、非法用户名/密码、过期会话 |
| `tests/test_files.py` | 上传/列表/下载/删除、用户隔离、过期过滤、默认与覆盖过期、同名文件、特殊文件名、超限上传、磁盘与 DB 清理 |
| `tests/test_shares.py` | 分享创建/公开页/下载、次数上限、链接过期、取消、文件过期/删除、未知 token、非所有者、参数校验、并发下载计数、HTML 转义 |
| `tests/test_cleanup.py` | 过期文件清理、过期分享清理、边界 `expires_at == now`、幂等、磁盘缺失、CLI 子进程 |
| `tests/test_ui.py` | `/`、`/static/app.js`、`/healthz` |
| `tests/test_e2e_flow.py` | 注册→上传→分享→匿名下载→次数用尽→删除→分享失效；过期文件清理全流程 |

## 真机验收配方

```bash
cd /home/wenhu.shan/workspace/file-ops
D=$(mktemp -d)
PORT=18080
DATA_DIR="$D" PORT=$PORT /opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m app.main &
SPID=$!
# 等 /healthz 就绪后：
C="$D/cookies"
curl -s -c "$C" -H 'Content-Type: application/json' \
  -d '{"username":"smoke","password":"password123"}' http://127.0.0.1:$PORT/api/auth/register
echo hello > "$D/up.txt"
curl -s -b "$C" -F "file=@$D/up.txt" http://127.0.0.1:$PORT/api/files
curl -s -b "$C" http://127.0.0.1:$PORT/api/files
kill $SPID
rm -rf "$D"
```

已验证（2026-12-14）：`/healthz` 200、注册 201、上传 201、`/` 200、`/static/app.js` 200。
