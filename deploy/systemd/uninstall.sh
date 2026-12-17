#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODE="user"
PURGE_DATA=0
PURGE_CONFIG=0
PURGE_APP=0
ASSUME_YES=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --user) MODE="user" ;;
    --system) MODE="system" ;;
    --purge-data) PURGE_DATA=1 ;;
    --purge-config) PURGE_CONFIG=1 ;;
    --all)
      PURGE_DATA=1
      PURGE_CONFIG=1
      PURGE_APP=1
      ;;
    -y|--yes) ASSUME_YES=1 ;;
    -h|--help)
      echo "Usage: $0 [--user|--system] [--purge-config] [--purge-data] [--all] [-y]"
      echo "  --purge-config  Also remove the env file"
      echo "  --purge-data    Also remove DATA_DIR/STORAGE_DIR (requires -y when not on a TTY)"
      echo "  --all           Complete uninstall: remove env file, DATA_DIR/STORAGE_DIR and APP_DIR"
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

echo "Mode: $MODE"
echo "Unit: $UNIT_DEST"
echo "Env file: $ENV_FILE"
echo "Data dir: $DATA_DIR"
echo "Storage dir: $STORAGE_DIR"
echo "App dir: $APP_DIR$([ "$PURGE_APP" -eq 1 ] || echo " (kept)")"

if "${SYSTEMCTL[@]}" disable --now file-x.service 2>/dev/null; then
  echo "Service stopped and disabled"
else
  echo "Skip stopping service (not installed or systemd unavailable)"
fi

if [ -f "$UNIT_DEST" ]; then
  rm -f "$UNIT_DEST"
  echo "Removed $UNIT_DEST"
fi
"${SYSTEMCTL[@]}" daemon-reload 2>/dev/null || true

purge_dir() {
  local dir="$1"
  case "$dir" in
    ""|"/"|"/usr"|"/etc"|"/var"|"/home"|"$HOME")
      echo "Refusing to delete unsafe path: $dir" >&2
      return 1
      ;;
  esac
  if [ ! -d "$dir" ]; then
    echo "Not found: $dir"
    return 0
  fi
  rm -rf -- "$dir"
  echo "Removed $dir"
}

if [ "$PURGE_DATA" -eq 1 ] || [ "$PURGE_APP" -eq 1 ]; then
  if [ "$ASSUME_YES" -ne 1 ] && [ ! -t 0 ]; then
    echo "Destructive purge requires -y when stdin is not a TTY" >&2
    exit 1
  fi
  if [ "$ASSUME_YES" -ne 1 ]; then
    targets=""
    if [ "$PURGE_DATA" -eq 1 ]; then
      targets="data ($DATA_DIR, $STORAGE_DIR)"
    fi
    if [ "$PURGE_CONFIG" -eq 1 ]; then
      targets="${targets:+$targets, }config ($ENV_FILE)"
    fi
    if [ "$PURGE_APP" -eq 1 ]; then
      targets="${targets:+$targets, }app ($APP_DIR)"
    fi
    printf "Delete %s? Type 'yes' to confirm: " "$targets"
    read -r reply
    if [ "$reply" != "yes" ]; then
      echo "Aborted, nothing deleted"
      exit 1
    fi
  fi
fi

if [ "$PURGE_CONFIG" -eq 1 ]; then
  if [ -f "$ENV_FILE" ]; then
    rm -f "$ENV_FILE"
    rmdir "$(dirname "$ENV_FILE")" 2>/dev/null || true
    echo "Removed $ENV_FILE"
  else
    echo "Env file not found: $ENV_FILE"
  fi
fi

if [ "$PURGE_DATA" -eq 1 ]; then
  purge_dir "$DATA_DIR"
  if [ "$STORAGE_DIR" != "$DATA_DIR/files" ] && [ "$STORAGE_DIR" != "$DATA_DIR" ]; then
    purge_dir "$STORAGE_DIR"
  fi
fi

if [ "$PURGE_APP" -eq 1 ]; then
  if [ "$(cd "$SCRIPT_DIR" && pwd -P)" = "$(cd "$APP_DIR" 2>/dev/null && pwd -P || echo "$APP_DIR")" ] && [ "$APP_DIR" != "/" ]; then
    echo "Removing installed bundle at $APP_DIR"
  fi
  purge_dir "$APP_DIR"
fi

kept=()
[ "$PURGE_APP" -eq 1 ] || kept+=("app ($APP_DIR)")
[ "$PURGE_DATA" -eq 1 ] || kept+=("data ($DATA_DIR)")
[ "$PURGE_CONFIG" -eq 1 ] || kept+=("config ($ENV_FILE)")
if [ "${#kept[@]}" -eq 0 ]; then
  echo "Done. All service files removed"
else
  kept_str=""
  for item in "${kept[@]}"; do
    kept_str="${kept_str:+$kept_str, }$item"
  done
  echo "Done. Kept: $kept_str"
fi
if [ "$MODE" = "user" ] && command -v loginctl >/dev/null 2>&1; then
  echo "Linger kept (other user services may rely on it); disable with: loginctl disable-linger $(id -un)"
fi
