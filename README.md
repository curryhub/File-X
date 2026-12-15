# File X

File X — multi-user file manager: upload, download, share links with optional expiry/download limits, delete, and expiration auto-delete.

## Quick start

```bash
uv venv --python python3.13 /opt/kdev/agents/wenhu.shan/venvs/file-ops
uv pip install --python /opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python \
  fastapi uvicorn python-multipart pytest httpx
/opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m app.main
```

Open `http://127.0.0.1:8000/`. Defaults to loopback; see `docs/config-spec.md` for `DATA_DIR`, `STORAGE_DIR`, `DEFAULT_EXPIRE_SECONDS`, `MAX_UPLOAD_SIZE`, `PORT` and others.

Expired files are removed by an in-process background task every `CLEANUP_INTERVAL_SECONDS`; run one pass manually with:

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m app.cleanup
```

## Test

```bash
/opt/kdev/agents/wenhu.shan/venvs/file-ops/bin/python -m pytest -q
```

## Docs

- Design: `docs/superpowers/specs/2026-12-14-file-ops-design.md`
- Plan: `docs/superpowers/plans/2026-12-14-file-ops-plan.md`
- Config: `docs/config-spec.md` · Build: `docs/build-spec.md` · Tests: `docs/test-spec.md` · Log: `docs/dev-log.md`
