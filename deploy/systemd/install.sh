#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODE="user"
ARTIFACT="$SCRIPT_DIR/dist/file-x"
while [ "$#" -gt 0 ]; do
  case "$1" in
    --user) MODE="user" ;;
    --system) MODE="system" ;;
    --artifact)
      shift
      ARTIFACT="${1:-}"
      ;;
    -h|--help)
      echo "Usage: $0 [--user|--system] [--artifact /path/to/file-x]"
      echo "Environment overrides: APP_DIR, DATA_DIR, STORAGE_DIR, ENV_FILE"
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
  DEFAULT_APP_DIR="/opt/file-x"
  DEFAULT_DATA_DIR="/var/lib/file-x"
  UNIT_DIR="/etc/systemd/system"
  DEFAULT_ENV_FILE="/etc/file-x/file-x.env"
  SYSTEMCTL=(systemctl)
else
  DEFAULT_APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/file-x"
  DEFAULT_DATA_DIR="$DEFAULT_APP_DIR/data"
  UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  DEFAULT_ENV_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/file-x/file-x.env"
  SYSTEMCTL=(systemctl --user)
fi

APP_DIR="${APP_DIR:-$DEFAULT_APP_DIR}"
DATA_DIR="${DATA_DIR:-$DEFAULT_DATA_DIR}"
STORAGE_DIR="${STORAGE_DIR:-$DATA_DIR/files}"
ENV_FILE="${ENV_FILE:-$DEFAULT_ENV_FILE}"
UNIT_DEST="$UNIT_DIR/file-x.service"

if [ ! -f "$ARTIFACT" ]; then
  echo "Artifact not found: $ARTIFACT (run ./deploy/systemd/build.sh first)" >&2
  exit 1
fi

mkdir -p "$APP_DIR" "$DATA_DIR" "$STORAGE_DIR"
if [ "$(cd "$(dirname "$ARTIFACT")" && pwd -P)/$(basename "$ARTIFACT")" != "$(cd "$APP_DIR" && pwd -P)/file-x" ]; then
  cp -a "$ARTIFACT" "$APP_DIR/file-x.tmp"
  mv "$APP_DIR/file-x.tmp" "$APP_DIR/file-x"
fi
chmod 755 "$APP_DIR/file-x"
for f in file-x.service file-x.env.example install.sh uninstall.sh build.sh README.md; do
  [ -f "$SCRIPT_DIR/$f" ] && cp -a "$SCRIPT_DIR/$f" "$APP_DIR/$f"
done

mkdir -p "$(dirname "$ENV_FILE")"
if [ ! -f "$ENV_FILE" ]; then
  cp -a "$SCRIPT_DIR/file-x.env.example" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
fi

mkdir -p "$UNIT_DIR"
content="$(<"$APP_DIR/file-x.service")"
content="${content//__APP_DIR__/$APP_DIR}"
content="${content//__DATA_DIR__/$DATA_DIR}"
content="${content//__STORAGE_DIR__/$STORAGE_DIR}"
content="${content//__ENV_FILE__/$ENV_FILE}"
printf '%s\n' "$content" > "$UNIT_DEST"

"${SYSTEMCTL[@]}" daemon-reload
"${SYSTEMCTL[@]}" enable --now file-x.service

if [ "$MODE" = "user" ] && command -v loginctl >/dev/null 2>&1; then
  loginctl enable-linger "$(id -un)" 2>/dev/null || true
fi

echo "Installed $UNIT_DEST"
echo "App: $APP_DIR/file-x"
echo "Data: $DATA_DIR"
echo "Config: $ENV_FILE"
echo "Logs: ${SYSTEMCTL[*]} status file-x.service"
