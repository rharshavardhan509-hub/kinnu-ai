#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
ollama serve >/tmp/kinnu-ollama.log 2>&1 &
sleep 3
ollama pull llama3.2:3b
ollama pull qwen2.5vl:3b || true
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
