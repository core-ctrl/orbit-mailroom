#!/usr/bin/env bash
# ==============================================================================
# AI Support Email Analysis System - Local Run Script
# ==============================================================================
# Usage: chmod +x scripts/run_local.sh && ./scripts/run_local.sh
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "=============================================="
echo "  Open Support Desk - Run"
echo "=============================================="

# ----------------------------------------------------------
# 1. Activate virtual environment
# ----------------------------------------------------------
echo ""
echo "[1/3] Activating virtual environment..."
if [ -d "$PROJECT_ROOT/venv" ]; then
    source "$PROJECT_ROOT/venv/bin/activate"
    echo "  ✓ Virtual environment activated."
else
    echo "  ✗ Virtual environment not found. Run scripts/setup.sh first."
    exit 1
fi

# ----------------------------------------------------------
# 2. Check Ollama health
# ----------------------------------------------------------
echo ""
echo "[2/3] Checking Ollama service health..."

OLLAMA_URL="${OLLAMA_BASE_URL:-http://localhost:11434}"

if curl -sf "${OLLAMA_URL}/api/tags" > /dev/null 2>&1; then
    echo "  ✓ Ollama is running at ${OLLAMA_URL}"
else
    echo "  ✗ Ollama is not reachable at ${OLLAMA_URL}"
    echo "    Start Ollama with: ollama serve"
    echo "    Or set OLLAMA_BASE_URL environment variable."
    exit 1
fi

# ----------------------------------------------------------
# 3. Run the application
# ----------------------------------------------------------
echo ""
echo "[3/3] Starting application..."
echo "----------------------------------------------"

cd "$PROJECT_ROOT"
python src/main.py
