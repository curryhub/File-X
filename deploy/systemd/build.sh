#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
OUT="${OUT:-$SCRIPT_DIR/dist/file-x}"

PY="${PYTHON_HOME:-}"
if [ -z "$PY" ]; then
  for candidate in \
    "${FILEX_PYTHON:-}" \
    "$ROOT_DIR/.venv/bin/python" \
    "/opt/kdev/agents/wenhu.shan/venvs/file-x/bin/python" \
    "$(command -v python3.13 || true)" \
    "$(command -v python3 || true)"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then PY="$candidate"; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "No Python interpreter found; set PYTHON_HOME=/path/to/python or FILEX_PYTHON" >&2
  exit 1
fi
BASE_PREFIX="$("$PY" -c 'import sys; print(sys.base_prefix)')"
VENV_SITE="$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
if [ ! -d "$BASE_PREFIX/lib" ] || [ ! -d "$VENV_SITE" ]; then
  echo "Invalid Python installation: $BASE_PREFIX / $VENV_SITE" >&2
  exit 1
fi

if [ ! -f "$ROOT_DIR/app/static/dist/index.html" ]; then
  if command -v pnpm >/dev/null 2>&1; then
    echo "Frontend not built, building..."
    pnpm --dir "$ROOT_DIR/frontend" install --child-concurrency=4
    pnpm --dir "$ROOT_DIR/frontend" build
  else
    echo "Frontend not built: $ROOT_DIR/app/static/dist/index.html (run pnpm --dir frontend build first)" >&2
    exit 1
  fi
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STAGE="$WORK/stage"
mkdir -p "$STAGE/app" "$STAGE/python"

echo "Staging backend + frontend..."
cp -a "$ROOT_DIR/app/." "$STAGE/app/"
find "$STAGE/app" -name "__pycache__" -type d -prune -exec rm -rf {} +

echo "Staging portable Python runtime from $BASE_PREFIX..."
cp -a "$BASE_PREFIX/." "$STAGE/python/"
rm -rf \
  "$STAGE/python/include" "$STAGE/python/share" "$STAGE/python/BUILD" \
  "$STAGE/python/lib/tcl"* "$STAGE/python/lib/tk"* "$STAGE/python/lib/itcl"* \
  "$STAGE/python/lib/pkgconfig" "$STAGE/python/lib/libncursesw"* \
  "$STAGE/python/lib/python3.13/test" "$STAGE/python/lib/python3.13/idlelib" \
  "$STAGE/python/lib/python3.13/tkinter" "$STAGE/python/lib/python3.13/turtledemo" \
  "$STAGE/python/lib/python3.13/ensurepip" "$STAGE/python/lib/python3.13/pydoc_data" \
  "$STAGE/python/lib/python3.13/lib2to3" \
  "$STAGE/python/lib/python3.13/site-packages/pip"* \
  "$STAGE/python/bin/pip"* "$STAGE/python/bin/idle"* "$STAGE/python/bin/pydoc"* \
  "$STAGE/python/bin/python"*-config

SP="$STAGE/python/lib/python3.13/site-packages"
echo "Staging runtime dependencies..."
for item in "$VENV_SITE"/*; do
  name="$(basename "$item")"
  case "$name" in
    pytest*|_pytest*|pluggy*|iniconfig*|httpx*|httpcore*|certifi*|packaging*|pygments*|py.py|__pycache__) continue ;;
  esac
  cp -a "$item" "$SP/"
done
rm -rf "$SP"/pip* "$SP"/*/__pycache__ "$SP"/__pycache__
find "$STAGE/python" -name "__pycache__" -type d -prune -exec rm -rf {} +

echo "Verifying staged runtime..."
(cd "$STAGE" && ./python/bin/python3.13 -c "import app.main, fastapi, uvicorn; print('runtime ok:', fastapi.__version__, uvicorn.__version__)")

PAYLOAD="$WORK/payload.tar.gz"
tar -czf "$PAYLOAD" -C "$STAGE" .
BUILD_ID="$(sha256sum "$PAYLOAD" | cut -c1-16)"

HEADER="$WORK/header.sh"
cat > "$HEADER" <<LAUNCHER
#!/usr/bin/env bash
set -euo pipefail

BUILD_ID="$BUILD_ID"

if [ "\${1:-}" = "-h" ] || [ "\${1:-}" = "--help" ]; then
  echo "File X self-contained application (build \$BUILD_ID)"
  echo "Usage: \$0   (environment variables: DATA_DIR, STORAGE_DIR, HOST, PORT, ...)"
  exit 0
fi

SELF="\${BASH_SOURCE[0]}"
SELF_DIR="\$(cd "\$(dirname "\$SELF")" && pwd -P)"
SELF="\$SELF_DIR/\$(basename "\$SELF")"

dir_writable() {
  [ -d "\$1" ] && [ -w "\$1" ]
}

if [ -n "\${FILEX_EXTRACT_DIR:-}" ]; then
  TARGET="\$FILEX_EXTRACT_DIR"
else
  BESIDE="\$SELF_DIR/.file-x-\$BUILD_ID"
  CACHE="\${XDG_CACHE_HOME:-\${HOME:-/tmp}/.cache}/file-x/\$BUILD_ID"
  if dir_writable "\$SELF_DIR" || [ -d "\$BESIDE" ]; then
    TARGET="\$BESIDE"
  else
    mkdir -p "\$CACHE" 2>/dev/null || CACHE="\${TMPDIR:-/tmp}/file-x-\$(id -u)-\$BUILD_ID"
    TARGET="\$CACHE"
  fi
fi

if [ ! -f "\$TARGET/app/main.py" ] || [ ! -x "\$TARGET/python/bin/python3.13" ]; then
  mkdir -p "\$(dirname "\$TARGET")"
  TMP="\$TARGET.tmp.\$\$"
  rm -rf "\$TMP"
  mkdir -p "\$TMP"
  LINE="\$(awk '/^__FILE_X_ARCHIVE_BELOW__\$/{print NR+1; exit}' "\$SELF")"
  tail -n +"\$LINE" "\$SELF" | tar -xzf - -C "\$TMP"
  rm -rf "\$TARGET"
  mv "\$TMP" "\$TARGET"
fi

export PYTHONPATH="\$TARGET\${PYTHONPATH:+:\$PYTHONPATH}"
exec "\$TARGET/python/bin/python3.13" -m app.main
__FILE_X_ARCHIVE_BELOW__
LAUNCHER

mkdir -p "$(dirname "$OUT")"
cat "$HEADER" "$PAYLOAD" > "$OUT.tmp"
mv "$OUT.tmp" "$OUT"
chmod +x "$OUT"
echo "Built $OUT ($(du -h "$OUT" | cut -f1), build $BUILD_ID)"
