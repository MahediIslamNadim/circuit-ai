#!/bin/bash
# start_all.sh — Start all Circuit AI services
# Resolve the project root from this script's location so it works anywhere.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$ROOT/backend"
source venv/bin/activate
PYTHONPATH=. nohup python3 main.py > /tmp/circuit_ai_backend.log 2>&1 &
echo "Backend PID: $!"

cd "$ROOT/frontend"
nohup npm run dev > /tmp/circuit_ai_frontend.log 2>&1 &
echo "Frontend PID: $!"
