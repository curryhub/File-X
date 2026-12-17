# 部署

- `systemd/`：systemd 服务单元模板、环境配置示例与安装脚本，见 `systemd/README.md`。
- `docker/`：Dockerfile、docker-compose 与 `.env.example`，见 `docker/README.md`。

## systemd --user

```bash
./deploy/systemd/install.sh --user
systemctl --user status file-x.service
journalctl --user -u file-x.service -f
```

系统级安装用 `sudo ./deploy/systemd/install.sh --system`。

## Docker

```bash
cd deploy/docker
cp .env.example .env
docker compose up -d --build
```

日志由 journald / `docker compose logs` 管理；访问日志中的分享 token 已由应用过滤为 `/s/<redacted>`。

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
