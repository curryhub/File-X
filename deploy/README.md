# 部署

## systemd --user

```bash
mkdir -p ~/.config/systemd/user
cp deploy/file-x.service ~/.config/systemd/user/file-x.service
systemctl --user daemon-reload
systemctl --user enable --now file-x.service
journalctl --user -u file-x.service -f
```

日志由 journald 管理（`journalctl --user -u file-x.service`）；访问日志中的分享 token 已由应用过滤为 `/s/<redacted>`。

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
