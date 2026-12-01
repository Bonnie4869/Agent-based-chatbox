#!/bin/sh
cd "$(dirname "$0")" || exit 1
exec python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

