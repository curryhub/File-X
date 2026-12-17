# 测试事实（File X）

## 命令

```bash
pnpm --dir frontend install --child-concurrency=4   # 首次
pnpm --dir frontend build
/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m pytest -q
```

2026-12-15 全量结果：159 passed（1 条 StarletteDeprecationWarning，来自 TestClient/httpx 组合，不影响结果）。`frontend build` 是 UI 测试的前置条件（`GET /` 依赖 `app/static/dist/index.html`）。

## 测试文件

| 文件 | 覆盖 |
|---|---|
| `tests/test_config.py` | 默认值、目录创建、非法配置启动失败 |
| `tests/test_db.py` | 表结构、外键级联、WAL |
| `tests/test_auth.py` | 注册/登录/登出/me、重复用户名、错误密码、非法用户名/密码、过期会话 |
| `tests/test_security.py` | CSRF 缺失/错误 403、安全响应头、Secure Cookie、登录会话轮换、密码策略、文件名清洗、存储权限 |
| `tests/test_login_wipe.py` | 输错 N 次清空全部用户的文件/文件夹/分享/磁盘内容并注销触发账号会话、账号保留、计数重置、N=0 禁用、未知用户隔离 |
| `tests/test_settings.py` | 用户设置读/改与校验、关闭开关阻止清空、重新开启生效、修改密码（校验当前密码/强度/会话轮换/旧密码失效/重置失败计数）、users 表迁移 |
| `tests/test_files.py` | 上传/列表/下载/删除、用户隔离、过期、同名文件、特殊文件名、超限上传、DB 失败清理 |
| `tests/test_shares.py` | 分享创建/公开页/下载、次数上限、链接过期、取消、文件过期、并发计数、HTML 转义 |
| `tests/test_folders.py` | 多级文件夹创建/列表/面包屑、重名/非法名/深度上限、跨用户隔离、上传/移动、递归删除、旧库迁移 |
| `tests/test_cleanup.py` | 过期文件/分享清理、边界、幂等、磁盘缺失、临时文件清扫、超过 30 天的 login_failures 清理、日志、CLI 子进程 |
| `tests/test_ui.py` | 构建产物 `/`、静态资源、logo/favicon、`/healthz` |
| `tests/test_extended.py` | 分享访问密码/倒计时、文件与文件夹重命名/复制/预览、搜索分页、存储配额、非 UTF-8 文件名恢复、激活码批量/有效期/删除、管理员禁用/重置密码/审计日志、退出其他设备、登录 IP 限速、孤儿文件清理、访问日志 token 脱敏 |
| `tests/test_activation.py` | 首个用户免激活码、非首个用户需激活码、激活码生成/列表/标记使用人/失败回滚/复用拒绝、管理员直接创建账号与权限 |
| `tests/test_admin.py` | 首个用户为管理员、权限 401/403、用户列表与文件/文件夹/存储空间统计、已移除管理功能 404、删除用户与自我保护、级联清理、旧库迁移 |
| `tests/test_refresh.py` | 访问令牌 30 分钟过期、刷新令牌签发/轮换/过期/复用拒绝、登出与改密与清空策略吊销刷新令牌、刷新接口 CSRF、清理过期刷新令牌、默认配置 |
| `tests/test_batch.py` | 批量删除/移动/下载 zip（归属隔离、过期/缺失跳过、重名去重、空选择 422） |
| `tests/test_e2e_flow.py` | 注册→上传→分享→下载→删除→失效；文件夹全流程；登录失败清空数据；过期清理 |

## 真机验收配方（含 CSRF）

```bash
cd /home/wenhu.shan/workspace/file-x
D=$(mktemp -d); PORT=18080
DATA_DIR="$D" PORT=$PORT /opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python -m app.main &
SPID=$!
# 等 /healthz 就绪后：
B="http://127.0.0.1:$PORT"; C="$D/c.jar"
curl -s -c "$C" "$B/" -o /dev/null
TOK=$(awk '$6=="csrf_token"{print $7}' "$C")
curl -s -b "$C" -H "X-CSRF-Token: $TOK" -H 'Content-Type: application/json' \
  -d '{"username":"smoke","password":"Abcdefgh12"}' "$B/api/auth/register"
echo hello > "$D/up.txt"
curl -s -b "$C" -H "X-CSRF-Token: $TOK" -F "file=@$D/up.txt" "$B/api/files"
kill $SPID; rm -rf "$D"
```

已验证（2026-12-15）：`/` 返回 Vite 构建页且含 logo/favicon 200，CSRF 缺失 403、注册 201、创建文件夹 201、上传到文件夹 201、根列表为空/文件夹列表 1 项、分享匿名下载 200、输错 3 次（`MAX_LOGIN_FAILURES=3`）清空后登录 200 且文件夹为空、存储目录为空。
