#!/usr/bin/env bash
# scripts/start_frontend.sh: Runs the React Vite frontend dev server in foreground with live logs.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_DIR/frontend"
echo "=========================================================="
echo "Starting React Vite Frontend on http://localhost:5173 (live logs)"
echo "=========================================================="
exec npm run dev
