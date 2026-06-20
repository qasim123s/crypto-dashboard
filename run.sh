#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
python3 -m venv .venv 2>/dev/null || true
source .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
echo ">> Dashboard starting at http://localhost:8000"
cd backend && uvicorn main:app --host 0.0.0.0 --port 8000
