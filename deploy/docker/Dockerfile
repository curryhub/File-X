FROM node:22-alpine AS frontend

WORKDIR /src/frontend

COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN corepack enable \
  && corepack prepare pnpm@12.4.2 --activate \
  && pnpm install --frozen-lockfile --child-concurrency=4

COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src ./src
COPY frontend/public ./public
RUN pnpm build


FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY deploy/docker/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY --from=frontend /src/app/static/dist ./app/static/dist

RUN groupadd --system --gid 10001 filex \
  && useradd --system --uid 10001 --gid filex --home-dir /app --shell /usr/sbin/nologin filex \
  && mkdir -p /data/files \
  && chown -R filex:filex /app /data

USER filex

ENV DATA_DIR=/data \
    STORAGE_DIR=/data/files \
    HOST=0.0.0.0 \
    PORT=8000

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3).status == 200 else 1)"

CMD ["python", "-m", "app.main"]
