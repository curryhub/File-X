# Docker 部署

目录内容：

- `Dockerfile`：多阶段构建，Node 22 构建 Vue 前端，Python 3.13 运行后端；以非 root 用户 `filex` 运行，内置 `/healthz` 健康检查。
- `docker-compose.yml`：单服务编排，数据存放在命名卷 `file-x-data`。
- `.env.example`：应用配置示例，复制为 `.env` 后按需修改。
- `requirements.txt`：后端运行时依赖。

## 使用 docker compose

```bash
cd deploy/docker
cp .env.example .env
docker compose up -d --build
```

访问 `http://127.0.0.1:8000/`，健康检查：`curl http://127.0.0.1:8000/healthz`。

修改 `.env` 后重新创建容器：

```bash
docker compose up -d --force-recreate
```

查看日志与停止：

```bash
docker compose logs -f
docker compose down
```

数据位于命名卷 `file-x-data`（`down` 不会删除，`down -v` 会删除数据）。

## 不使用 compose

在仓库根目录执行：

```bash
docker build -f deploy/docker/Dockerfile -t file-x:latest .
docker run -d --name file-x \
  -p 127.0.0.1:8000:8000 \
  -v file-x-data:/data \
  --env-file deploy/docker/.env \
  file-x:latest
```

容器内默认监听 `0.0.0.0:8000`，数据目录 `/data`、文件目录 `/data/files`；宿主端口通过 `-p 127.0.0.1:<PORT>:8000` 映射。容器以非 root 用户 `filex`（UID 10001）运行；若改用宿主目录挂载 `/data`，需保证该目录对 UID 10001 可写。

## 配置

`.env.example` 列出全部配置项；容器内 `DATA_DIR`、`STORAGE_DIR`、`HOST`、`PORT` 由 compose 固定，其余项（过期时间、上传大小、登录失败清空、Cookie Secure 等）从 `.env` 传入。详见 `docs/config-spec.md`。

## 备份与恢复

`data` 卷内为 `file-x.db` 和 `files/`。备份示例：

```bash
docker run --rm \
  -v docker_file-x-data:/data:ro \
  -v "$PWD:/backup" \
  alpine:3.20 tar -czf /backup/file-x-$(date +%Y%m%d-%H%M%S).tar.gz -C /data .
```

恢复前先 `docker compose down`，解压到卷后再 `docker compose up -d`。命名卷前缀默认是 compose 文件所在目录名 `docker`，实际名称可用 `docker volume ls` 确认。

## 更新版本

```bash
cd deploy/docker
docker compose up -d --build
```

镜像构建包含前端构建（Node 阶段），无需本地预先 `pnpm build`；数据在命名卷 `file-x-data` 中，重建容器不受影响。

## 卸载

```bash
cd deploy/docker
docker compose down                  # 停止并移除容器，数据卷保留
docker compose down --volumes        # 连同数据卷一起删除（不可恢复）
docker rmi file-x:latest             # 可选：删除镜像
```

`down` 不会删除命名卷 `docker_file-x-data`；确认实际卷名用 `docker volume ls`。
