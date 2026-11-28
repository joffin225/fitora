#!/usr/bin/env bash
# Start Fitora from source on macOS or Linux:  scripts/run_local.sh   →  http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] && { set -a; . ./.env; set +a; }
PY="${PYTHON:-python3}"
PROVIDER="${FITORA_LLM_PROVIDER:-ollama}"
MODEL="${FITORA_LLM_MODEL:-qwen3-vl:8b-instruct}"
TAGGING="${FITORA_TAGGING:-vlm}"

if [ ! -x .venv/bin/python ]; then
  echo "First run: creating the Python environment (downloads ~1 GB of AI libraries)…"
  "$PY" -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
fi

if [ "$PROVIDER" = "ollama" ] && [ "$TAGGING" != "zero-shot" ]; then
  if ! command -v ollama >/dev/null; then
    echo "Ollama is not installed. Install it from https://ollama.com (or: brew install ollama),"
    echo "or run without it:  FITORA_TAGGING=zero-shot scripts/run_local.sh"
    exit 1
  fi
  if ! curl -sf http://localhost:11434/api/tags >/dev/null; then
    echo "Starting Ollama…"
    (brew services start ollama >/dev/null 2>&1) || (nohup ollama serve >/dev/null 2>&1 &)
    for _ in $(seq 1 30); do curl -sf http://localhost:11434/api/tags >/dev/null && break; sleep 1; done
  fi
  ollama list | grep -q "^${MODEL}" || { echo "Downloading ${MODEL} (one time, ~6 GB)…"; ollama pull "${MODEL}"; }
fi

echo "Fitora is starting on http://localhost:${FITORA_PORT:-8000}  (Ctrl+C to stop)"
exec .venv/bin/uvicorn backend.main:app --host "${FITORA_HOST:-127.0.0.1}" --port "${FITORA_PORT:-8000}"
