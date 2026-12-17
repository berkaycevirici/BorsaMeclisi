#!/usr/bin/env bash
# BorsaMeclisi — macOS / Linux başlatıcı (Windows için start.bat).
# Gerekirse venv'i Python 3.12 ile kurar, bağımlılıkları yükler,
# backend (8000) ve frontend'i (5174) birlikte başlatır.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

if [ ! -f "$BACKEND/.env" ]; then
  echo "HATA: backend/.env bulunamadı. backend/.env.example dosyasını kopyalayıp anahtarları doldurun."
  exit 1
fi

# --- Backend venv (Python 3.11/3.12; 3.13+ ile pandas 2.2.3 kurulmuyor) ---
if ! "$BACKEND/venv/bin/python" -c "import fastapi" >/dev/null 2>&1; then
  echo "Backend ortamı hazırlanıyor (ilk çalıştırmada birkaç dakika sürebilir)..."
  rm -rf "$BACKEND/venv"
  if command -v python3.12 >/dev/null 2>&1; then
    python3.12 -m venv "$BACKEND/venv"
    "$BACKEND/venv/bin/pip" install -q -r "$BACKEND/requirements.txt"
  elif command -v python3.11 >/dev/null 2>&1; then
    python3.11 -m venv "$BACKEND/venv"
    "$BACKEND/venv/bin/pip" install -q -r "$BACKEND/requirements.txt"
  elif command -v uv >/dev/null 2>&1; then
    uv venv -p 3.12 "$BACKEND/venv"
    VIRTUAL_ENV="$BACKEND/venv" uv pip install -q -r "$BACKEND/requirements.txt"
  else
    echo "HATA: Python 3.12 (veya 3.11) ya da uv bulunamadı. https://www.python.org/downloads/ adresinden Python 3.12 kurun."
    exit 1
  fi
fi

# --- Frontend bağımlılıkları ---
if [ ! -d "$FRONTEND/node_modules" ]; then
  echo "Frontend bağımlılıkları kuruluyor..."
  (cd "$FRONTEND" && npm install --no-audit --no-fund)
fi

cleanup() {
  echo
  echo "Kapatılıyor..."
  kill "${BACK_PID:-}" "${FRONT_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(cd "$BACKEND" && ./venv/bin/uvicorn app.main:app --port 8000) &
BACK_PID=$!
(cd "$FRONTEND" && npm run dev) &
FRONT_PID=$!

echo
echo "Backend  : http://localhost:8000"
echo "Frontend : http://localhost:5174"
echo "Durdurmak için Ctrl+C"

sleep 4
if command -v open >/dev/null 2>&1; then open "http://localhost:5174"; fi

wait
