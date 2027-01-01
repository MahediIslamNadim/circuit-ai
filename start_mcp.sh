#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="$SCRIPT_DIR/.venv-mcp"
ENV_FILE="$SCRIPT_DIR/.env.mcp"

echo "============================================================"
echo "  Circuit AI — Gemini MCP Server Launcher (Ubuntu / macOS)"
echo "============================================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 is not installed. Please install Python 3.10+."
  exit 1
fi

if [ ! -d "$VENV_DIR" ]; then
  echo "[1/4] Creating virtual environment at $VENV_DIR ..."
  python3 -m venv "$VENV_DIR"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

echo "[2/4] Installing / verifying MCP dependencies ..."
pip install --quiet --upgrade pip
pip install --quiet -r "$SCRIPT_DIR/mcp_requirements.txt"

if [ ! -f "$ENV_FILE" ]; then
  echo "[3/4] Generating $ENV_FILE with a strong random MCP_SECRET_TOKEN ..."
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
  cat > "$ENV_FILE" <<EOF
MCP_SECRET_TOKEN=${TOKEN}
MCP_HOST=0.0.0.0
MCP_PORT=8775
MCP_PUBLIC_BASE_URL=
CIRCUIT_MCP_WORKSPACE=${SCRIPT_DIR}/.circuit_mcp_workspace
EOF
  chmod 600 "$ENV_FILE"
else
  echo "[3/4] Using existing $ENV_FILE"
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

PORT="${MCP_PORT:-8775}"
HOST="${MCP_HOST:-0.0.0.0}"
TOKEN="${MCP_SECRET_TOKEN:-}"

if [ -z "$TOKEN" ] || [ "$TOKEN" = "CHANGE_ME_TO_A_STRONG_RANDOM_TOKEN" ]; then
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
  sed -i.bak "s|^MCP_SECRET_TOKEN=.*|MCP_SECRET_TOKEN=${TOKEN}|" "$ENV_FILE" && rm -f "${ENV_FILE}.bak"
  export MCP_SECRET_TOKEN="$TOKEN"
fi

echo "[4/4] Starting Circuit AI MCP Server on http://${HOST}:${PORT} ..."
echo ""
echo "  Gemini Custom Connector URL (local):"
echo "    http://127.0.0.1:${PORT}/mcp/${TOKEN}"
echo "  Web Control Panel (local):"
echo "    http://127.0.0.1:${PORT}/dashboard/${TOKEN}"
if [ -n "${MCP_PUBLIC_BASE_URL:-}" ]; then
  echo "  Public Gemini Connector URL:"
  echo "    ${MCP_PUBLIC_BASE_URL%/}/mcp/${TOKEN}"
  echo "  Public Web Control Panel:"
  echo "    ${MCP_PUBLIC_BASE_URL%/}/dashboard/${TOKEN}"
fi
echo ""

exec python3 "$SCRIPT_DIR/mcp_server.py" "$@"
