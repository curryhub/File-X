# systemd 部署

目录内容：

- `file-x.service`：服务单元模板，由 `install.sh` 渲染路径后安装。
- `file-x.env.example`：全部配置项示例（`app/config.py` 支持的环境变量）。
- `install.sh`：准备虚拟环境、安装依赖、检查前端产物并安装/启动服务。
- `uninstall.sh`：停止并移除服务；可选删除配置（`--purge-config`）与数据（`--purge-data`）。
- `requirements.txt`：后端运行时依赖。

## 安装

用户级服务（默认，推荐，无需 root）：

```bash
./deploy/systemd/install.sh --user
```

系统级服务（root）：

```bash
sudo ./deploy/systemd/install.sh --system
```

可用环境变量覆盖路径：

```bash
APP_DIR=/opt/file-x \
VENV_DIR=/opt/file-x/.venv \
DATA_DIR=/var/lib/file-x \
STORAGE_DIR=/var/lib/file-x/files \
ENV_FILE=/etc/file-x/file-x.env \
./deploy/systemd/install.sh --system
```

安装脚本会：

1. 若 `app/static/dist/index.html` 不存在，用 `pnpm` 构建前端。
2. 若虚拟环境不存在，用 `uv`（或 `python3.13 -m venv`）创建并安装 `requirements.txt`。
3. 首次安装时把 `file-x.env.example` 复制为配置文件（用户级 `~/.config/file-x/file-x.env`，系统级 `/etc/file-x/file-x.env`）。
4. 渲染并启用 `file-x.service`，立即启动服务。

## 配置

编辑配置文件后重启服务：

```bash
systemctl --user restart file-x.service
# 或
sudo systemctl restart file-x.service
```

所有配置项及默认值见 `file-x.env.example` 和 `docs/config-spec.md`。默认监听 `127.0.0.1:8000`。

## 更新版本

`install.sh` 只在前端产物缺失时才构建，且 `enable --now` 不会重启已运行的服务。更新代码后按以下顺序执行：

```bash
git pull
pnpm --dir frontend install --child-concurrency=4
pnpm --dir frontend build
./deploy/systemd/install.sh --user     # 重建依赖、重新渲染 unit
systemctl --user restart file-x.service
```

系统级服务把 `install.sh --user`、`systemctl --user` 换成 `sudo ./deploy/systemd/install.sh --system`、`sudo systemctl`。数据目录内容不受更新影响。

## 卸载

```bash
./deploy/systemd/uninstall.sh --user
# 系统级：sudo ./deploy/systemd/uninstall.sh --system
```

默认只停止并移除服务单元，保留数据目录、配置文件与虚拟环境，路径在执行前打印确认。可选参数：

- `--purge-config`：同时删除 env 配置文件。
- `--purge-data`：同时删除 `DATA_DIR`/`STORAGE_DIR`（交互终端需输入 `yes` 确认；非交互需加 `-y`）。
- 路径覆盖与安装相同：`APP_DIR`、`VENV_DIR`、`DATA_DIR`、`STORAGE_DIR`、`ENV_FILE`。

linger 默认保留（其他用户服务可能依赖），可用 `loginctl disable-linger <用户名>` 关闭。

## 运维

```bash
systemctl --user status file-x.service
journalctl --user -u file-x.service -f
systemctl --user restart file-x.service
```

服务健康检查：`curl http://127.0.0.1:8000/healthz`，页面：`http://127.0.0.1:8000/`，API 文档：`http://127.0.0.1:8000/docs`。

备份与恢复使用仓库根目录的 `scripts/backup.sh`、`scripts/restore.sh`（恢复前先停服务）：

```bash
DATA_DIR=/var/lib/file-x STORAGE_DIR=/var/lib/file-x/files ./scripts/backup.sh
```

过期文件清理（通常由进程内定时任务完成）：

```bash
$VENV_DIR/bin/python -m app.cleanup
```
