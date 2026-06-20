@echo off
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\activate
pip install -q -r requirements.txt
if not exist .env ( copy .env.example .env )
echo Dashboard starting at http://localhost:8000
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000
