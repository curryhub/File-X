#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${APP_DIR:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
VENV_DIR="${VENV_DIR:-/opt/kdev/agents/wenhu.shan/venvs/file-x}"
DATA_DIR="${DATA_DIR:-$APP_DIR/data}"
STORAGE_DIR="${STORAGE_DIR:-$DATA_DIR/files}"

MODE="user"
while [ "$#" -gt 0 ]; do
  case "$1" in
    --user) MODE="user" ;;
    --system) MODE="system" ;;
    -h|--help)
      echo "Usage: $0 [--user|--system]"
      echo "Environment overrides: APP_DIR, VENV_DIR, DATA_DIR, STORAGE_DIR, ENV_FILE"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
  shift
done

if [ "$MODE" = "system" ]; then
  if [ "$(id -u)" -ne 0 ]; then
    echo "--system requires root" >&2
    exit 1
  fi
  UNIT_DIR="/etc/systemd/system"
  DEFAULT_ENV_FILE="/etc/file-x/file-x.env"
  SYSTEMCTL=(systemctl)
else
  UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  DEFAULT_ENV_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/file-x/file-x.env"
  SYSTEMCTL=(systemctl --user)
fi
ENV_FILE="${ENV_FILE:-$DEFAULT_ENV_FILE}"

export PATH="$HOME/.local/bin:$PATH"

if [ ! -f "$APP_DIR/app/static/dist/index.html" ]; then
  if ! command -v pnpm >/dev/null 2>&1; then
    echo "Frontend is not built and pnpm is not installed: $APP_DIR/app/static/dist/index.html" >&2
    exit 1
  fi
  pnpm --dir "$APP_DIR/frontend" install --child-concurrency=4
  pnpm --dir "$APP_DIR/frontend" build
fi

if [ ! -x "$VENV_DIR/bin/python" ]; then
  mkdir -p "$(dirname "$VENV_DIR")"
  if command -v uv >/dev/null 2>&1; then
    uv venv --python 3.13 "$VENV_DIR"
  elif command -v python3.13 >/dev/null 2>&1; then
    python3.13 -m venv "$VENV_DIR"
  else
    echo "Need uv or python3.13 to create $VENV_DIR" >&2
    exit 1
  fi
fi

if command -v uv >/dev/null 2>&1; then
  uv pip install --python "$VENV_DIR/bin/python" -r "$SCRIPT_DIR/requirements.txt"
else
  "$VENV_DIR/bin/python" -m pip install -r "$SCRIPT_DIR/requirements.txt"
fi

mkdir -p "$(dirname "$ENV_FILE")"
if [ ! -f "$ENV_FILE" ]; then
  cp "$SCRIPT_DIR/file-x.env.example" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
fi

mkdir -p "$UNIT_DIR"
UNIT_DEST="$UNIT_DIR/file-x.service"
content="$(<"$SCRIPT_DIR/file-x.service")"
content="${content//__APP_DIR__/$APP_DIR}"
content="${content//__DATA_DIR__/$DATA_DIR}"
content="${content//__STORAGE_DIR__/$STORAGE_DIR}"
content="${content//__ENV_FILE__/$ENV_FILE}"
content="${content//__PYTHON__/$VENV_DIR/bin/python}"
printf '%s\n' "$content" > "$UNIT_DEST"

"${SYSTEMCTL[@]}" daemon-reload
"${SYSTEMCTL[@]}" enable --now file-x.service

if [ "$MODE" = "user" ] && command -v loginctl >/dev/null 2>&1; then
  loginctl enable-linger "$(id -un)" 2>/dev/null || true
fi

echo "Installed $UNIT_DEST"
echo "Config: $ENV_FILE"
echo "Logs: ${SYSTEMCTL[*]} status file-x.service"
