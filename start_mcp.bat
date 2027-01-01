@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ============================================================
echo   Circuit AI -- Gemini MCP Server Launcher (Windows)
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH. Install Python 3.10+.
    pause
    exit /b 1
)

if not exist ".venv-mcp" (
    echo [1/4] Creating virtual environment .venv-mcp ...
    python -m venv .venv-mcp
)

call ".venv-mcp\Scripts\activate.bat"

echo [2/4] Installing / verifying MCP dependencies ...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r mcp_requirements.txt

if not exist ".env.mcp" (
    echo [3/4] Generating .env.mcp with a strong random MCP_SECRET_TOKEN ...
    for /f "delims=" %%T in ('python -c "import secrets; print(secrets.token_hex(24))"') do set "GEN_TOKEN=%%T"
    (
        echo MCP_SECRET_TOKEN=!GEN_TOKEN!
        echo MCP_HOST=0.0.0.0
        echo MCP_PORT=8775
        echo MCP_PUBLIC_BASE_URL=
        echo CIRCUIT_MCP_WORKSPACE=%CD%\.circuit_mcp_workspace
    ) > .env.mcp
) else (
    echo [3/4] Using existing .env.mcp
)

echo [4/4] Starting Circuit AI MCP Server ...
python mcp_server.py %*
pause
