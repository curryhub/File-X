# systemd 部署

## 打包

在开发机执行（需要 pnpm，脚本会先执行 `pnpm --dir frontend build` 再打包）：

```bash
./deploy/systemd/build.sh
```

生成单个自包含可执行文件 `deploy/systemd/dist/file-x`（约 30 MB），内置：

- 后端代码与已构建前端
- 便携 CPython 3.13 运行时与全部依赖（fastapi/uvicorn/pydantic 等）

不需要在目标机安装 Python、uv、pnpm 等任何环境。

## 直接运行

```bash
./file-x
```

首次运行会把内置运行时解压到可执行文件旁边的 `.file-x-<build-id>` 目录（目录不可写时回退到 `~/.cache/file-x/<build-id>`，可用 `FILEX_EXTRACT_DIR` 指定），之后直接复用。默认数据目录为当前目录下的 `data/`，可用环境变量覆盖（`DATA_DIR`、`STORAGE_DIR`、`HOST`、`PORT` 等，见 `file-x.env.example`）。

## systemd 部署

把 `deploy/systemd/`（或只把 `dist/file-x` 和脚本）拷到目标机后执行：

```bash
./install.sh --user                 # 用户级，安装到 ~/.local/share/file-x
sudo ./install.sh --system          # 系统级，安装到 /opt/file-x
```

`install.sh` 默认使用同目录下的 `dist/file-x`，也可用 `--artifact /path/to/file-x` 指定。支持环境变量覆盖路径：

```bash
APP_DIR=/opt/file-x \
DATA_DIR=/var/lib/file-x \
STORAGE_DIR=/var/lib/file-x/files \
ENV_FILE=/etc/file-x/file-x.env \
./install.sh --system
```

安装脚本会：

1. 把 `file-x` 可执行文件复制到 `APP_DIR`。
2. 首次安装时把 `file-x.env.example` 复制为配置文件（用户级 `~/.config/file-x/file-x.env`，系统级 `/etc/file-x/file-x.env`）。
3. 渲染并启用 `file-x.service`（`ExecStart=<APP_DIR>/file-x`），立即启动；用户级同时开启 linger。

默认监听 `127.0.0.1:8000`，健康检查 `curl http://127.0.0.1:8000/healthz`。

## 配置

编辑配置文件后重启服务：

```bash
systemctl --user restart file-x.service
# 或
sudo systemctl restart file-x.service
```

所有配置项及默认值见 `file-x.env.example` 和 `docs/config-spec.md`。

## 更新版本

开发机重新打包后，把新的 `file-x` 拷到目标机（或覆盖 `dist/file-x`）并重新执行 `install.sh`，再重启服务：

```bash
./deploy/systemd/build.sh
# 拷贝 deploy/systemd/dist/file-x 到目标机后：
./install.sh --user
systemctl --user restart file-x.service
```

旧版本解压出的 `.file-x-<旧 build-id>` 目录可手动删除。数据与配置不受影响。

## 卸载

```bash
./uninstall.sh --user
# 系统级：sudo ./uninstall.sh --system
```

默认只停止并移除服务单元，保留数据目录、配置文件与 `APP_DIR`（含 `file-x`）。可选参数：

- `--purge-config`：同时删除 env 配置文件。
- `--purge-data`：同时删除 `DATA_DIR`/`STORAGE_DIR`（交互终端需输入 `yes` 确认；非交互需加 `-y`）。
- `--all`：完全卸载，等效于同时删除配置、数据与 `APP_DIR`（需确认，非交互需 `-y`）。

## 运维

```bash
systemctl --user status file-x.service
journalctl --user -u file-x.service -f
```

页面 `http://127.0.0.1:8000/`，API 文档 `http://127.0.0.1:8000/docs`。

备份与恢复使用仓库根目录的 `scripts/backup.sh`、`scripts/restore.sh`（恢复前先停服务）。

过期文件清理（通常由进程内定时任务完成）：

```bash
cd "$APP_DIR" && FILEX_EXTRACT_DIR="$APP_DIR/.file-x" ./file-x ...
# 或直接对解压后的运行时执行：
"$APP_DIR"/.file-x-*/python/bin/python3.13 -m app.cleanup
```
