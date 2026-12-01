@echo off
cd /d "%~dp0"
echo Starting BNBU Information Chatbot API...
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
pause

