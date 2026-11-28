#!/bin/bash
# Fitora.app/Contents/MacOS/Fitora
# Creates (once) a private Python environment with the window component, then hands over to desktop/main.py,
# which shows the setup assistant on first launch and the Fitora window afterwards.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
RES="$HERE/../Resources"
APP_SRC="$RES/app"
export FITORA_UV="$RES/bin/uv"
export FITORA_APP_HOME="${FITORA_APP_HOME:-$HOME/Library/Application Support/Fitora}"
mkdir -p "$FITORA_APP_HOME/logs"
LOG="$FITORA_APP_HOME/logs/launcher.log"
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') launching Fitora from $HERE"

# Everything Fitora downloads stays in its own folder: deleting it removes Fitora completely.
export UV_PYTHON_INSTALL_DIR="$FITORA_APP_HOME/python"
export UV_CACHE_DIR="$FITORA_APP_HOME/cache"
export HF_HOME="$FITORA_APP_HOME/models"
export UV_PYTHON_PREFERENCE=only-managed
export UV_NO_PROGRESS=1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"   # Finder gives apps a minimal PATH; find ollama

VENV="$FITORA_APP_HOME/venv"
PY="$VENV/bin/python"

fail() {
  osascript -e "display alert \"Fitora couldn't start\" message \"$1\n\nDetails are in: $LOG\" as critical" >/dev/null
  exit 1
}

if ! "$PY" -c "import webview" >/dev/null 2>&1; then
  osascript -e 'display notification "Preparing Fitora for first use. This takes about a minute…" with title "Fitora"' >/dev/null
  if [ ! -x "$PY" ]; then
    "$FITORA_UV" venv --python 3.12 "$VENV" || fail "Couldn't download Python. Check your internet connection, then open Fitora again."
  fi
  "$FITORA_UV" pip install --python "$PY" -c "$APP_SRC/requirements.lock" pywebview \
    || fail "Couldn't download the app window component. Check your internet connection, then open Fitora again."
fi

exec "$PY" "$APP_SRC/desktop/main.py"
