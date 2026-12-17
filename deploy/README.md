# 部署

- `systemd/`：`build.sh` 打包成单个可执行文件 `file-x`（内置运行时与前端），`install.sh` 以 systemd 服务部署，见 `systemd/README.md`。
- `docker/`：Dockerfile、docker-compose 与 `.env.example`，见 `docker/README.md`。

## systemd

```bash
./deploy/systemd/build.sh                 # 生成 deploy/systemd/dist/file-x（单个可执行文件）
./deploy/systemd/install.sh --user        # 或 sudo ./deploy/systemd/install.sh --system
systemctl --user status file-x.service
journalctl --user -u file-x.service -f
```

目标机不需要安装 Python、Node/pnpm 等任何环境；把 `dist/file-x` 与 `install.sh` 拷过去即可部署。

## Docker

```bash
cd deploy/docker
cp .env.example .env
docker compose up -d --build
```

日志由 journald / `docker compose logs` 管理；访问日志中的分享 token 已由应用过滤为 `/s/<redacted>`。

## 更新版本

```bash
# systemd：开发机重新打包（build.sh 内会执行 pnpm --dir frontend build），拷贝到目标机执行 install.sh 后重启服务
./deploy/systemd/build.sh
./deploy/systemd/install.sh --user && systemctl --user restart file-x.service

# Docker
cd deploy/docker && docker compose up -d --build
```

详细说明见 `systemd/README.md` 与 `docker/README.md` 的"更新版本"一节。

## 卸载

```bash
# systemd：保留数据与配置；--purge-data / --purge-config 连带删除，--all 完全卸载（配置+数据+程序目录，需 -y）
./deploy/systemd/uninstall.sh --user
./deploy/systemd/uninstall.sh --user --all -y

# Docker：down 保留数据卷；--volumes 连数据卷删除
cd deploy/docker && docker compose down
```

详见 `systemd/README.md` 与 `docker/README.md` 的"卸载"一节。

## 备份与恢复

```bash
DATA_DIR=/home/wenhu.shan/file-x-data STORAGE_DIR=/home/wenhu.shan/file-x-data/files \
  ./scripts/backup.sh
# 恢复到现有数据目录前先停服务：
DATA_DIR=/home/wenhu.shan/file-x-data STORAGE_DIR=/home/wenhu.shan/file-x-data/files \
  ./scripts/restore.sh ./backups/file-x-YYYYmmdd-HHMMSS.tar.gz --yes
```

备份使用 SQLite 在线 backup API + 存储目录打包，默认保留最近 7 份（`BACKUP_KEEP`），当前库在恢复前会另存 `.bak-*`。

## API 文档

服务启动后访问 `http://127.0.0.1:8000/docs`（Swagger UI）或 `/openapi.json`。
