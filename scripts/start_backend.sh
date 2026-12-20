#!/usr/bin/env bash
# scripts/start_backend.sh: Starts MongoDB + ONLYOFFICE (if needed) and runs FastAPI backend in foreground with live logs.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

# 1. Ensure MongoDB is running (Port 27017)
if ! nc -z 127.0.0.1 27017 2>/dev/null && ! (echo > /dev/tcp/127.0.0.1/27017) 2>/dev/null; then
    if command -v mongod >/dev/null 2>&1; then
        echo "[1/3] Starting local MongoDB on port 27017..."
        mkdir -p "$PROJECT_DIR/data/db"
        mongod --dbpath "$PROJECT_DIR/data/db" --port 27017 --bind_ip 127.0.0.1 --logpath "$PROJECT_DIR/data/mongodb.log" --fork
    fi
else
    echo "[1/3] MongoDB already running on port 27017."
fi

# 2. Ensure ONLYOFFICE Document Server is running (Port 9000)
if docker ps --format '{{.Names}}' 2>/dev/null | grep -q "^onlyoffice-document-server$"; then
    echo "[2/3] ONLYOFFICE Document Server already running on port 9000."
else
    echo "[2/3] Starting ONLYOFFICE Document Server..."
    docker start onlyoffice-document-server 2>/dev/null || docker compose up -d
fi

# 3. Check Strata LLM status (Port 8080 or 8085)
if ss -tuln 2>/dev/null | grep -qE ":(8080|8085) "; then
    echo "[3/3] Strata AI server detected."
else
    echo "[3/3] Note: Strata AI server is not running yet. Start it in another terminal with: strata-inkling --vision on --no-api-key (or strata-qwen4 --no-api-key)"
fi

echo "=========================================================="
echo "Starting FastAPI Backend on http://0.0.0.0:8000 (live logs)"
echo "=========================================================="
exec env PYTHONPATH="$PROJECT_DIR/src:$PROJECT_DIR/backend:." "$PROJECT_DIR/.venv/bin/uvicorn" backend.app:app --host 0.0.0.0 --port 8000 --reload
