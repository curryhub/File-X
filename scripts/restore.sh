#!/usr/bin/env bash
set -euo pipefail

if [ "${1:-}" = "" ] || [ "${2:-}" != "--yes" ]; then
  echo "Usage: $0 <backup.tar.gz> --yes" >&2
  exit 1
fi
BACKUP="$1"
DATA_DIR="${DATA_DIR:-./data}"
STORAGE_DIR="${STORAGE_DIR:-$DATA_DIR/files}"

umask 077
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
tar -xzf "$BACKUP" -C "$WORK"
if [ ! -f "$WORK/data/file-x.db" ]; then
  echo "Invalid backup: missing data/file-x.db" >&2
  exit 1
fi

if [ -f "$DATA_DIR/file-x.db" ]; then
  SAFETY="$DATA_DIR/file-x.db.bak-$(date +%Y%m%d-%H%M%S)"
  cp -a "$DATA_DIR/file-x.db" "$SAFETY"
  chmod 600 "$SAFETY"
  echo "Saved current database to $SAFETY" >&2
fi

mkdir -p "$DATA_DIR" "$STORAGE_DIR"
cp -a "$WORK/data/file-x.db" "$DATA_DIR/file-x.db"
chmod 600 "$DATA_DIR/file-x.db"
if [ -d "$WORK/data/files" ]; then
  rm -rf -- "$STORAGE_DIR"
  cp -a "$WORK/data/files" "$STORAGE_DIR"
  chmod 700 "$STORAGE_DIR"
  find "$STORAGE_DIR" -type f -exec chmod 600 {} +
fi
chmod 700 "$DATA_DIR"
echo "Restored to $DATA_DIR"
