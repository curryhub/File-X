#!/usr/bin/env bash
set -euo pipefail

DATA_DIR="${DATA_DIR:-./data}"
STORAGE_DIR="${STORAGE_DIR:-$DATA_DIR/files}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP="${BACKUP_KEEP:-7}"
PYTHON="${PYTHON:-/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python}"

umask 077
mkdir -p "$BACKUP_DIR"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/data"

"$PYTHON" - "$DATA_DIR/file-x.db" "$WORK/data/file-x.db" <<'PY'
import sqlite3
import sys

src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
PY

if [ -d "$STORAGE_DIR" ]; then
  cp -a "$STORAGE_DIR" "$WORK/data/files"
fi
chmod 600 "$WORK/data/file-x.db"
chmod 700 "$WORK/data" "$WORK/data/files" 2>/dev/null || true

TS="$(date +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/file-x-$TS.tar.gz"
tar -czf "$OUT" -C "$WORK" data
chmod 600 "$OUT"

mapfile -t backups < <(ls -1t "$BACKUP_DIR"/file-x-*.tar.gz 2>/dev/null || true)
if [ "${#backups[@]}" -gt "$KEEP" ]; then
  for old in "${backups[@]:$KEEP}"; do
    rm -f -- "$old"
  done
fi
echo "$OUT"
