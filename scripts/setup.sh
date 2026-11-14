#!/usr/bin/env bash
# ==============================================================================
# AI Support Email Analysis System - Setup Script
# ==============================================================================
# Usage: chmod +x scripts/setup.sh && ./scripts/setup.sh
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "=============================================="
echo "  Open Support Desk - Setup"
echo "=============================================="

# ----------------------------------------------------------
# 1. Create Python virtual environment
# ----------------------------------------------------------
echo ""
echo "[1/4] Creating Python virtual environment..."
if [ ! -d "$PROJECT_ROOT/venv" ]; then
    python3 -m venv "$PROJECT_ROOT/venv"
    echo "  ✓ Virtual environment created at venv/"
else
    echo "  ✓ Virtual environment already exists."
fi

# ----------------------------------------------------------
# 2. Install dependencies
# ----------------------------------------------------------
echo ""
echo "[2/4] Installing dependencies..."
source "$PROJECT_ROOT/venv/bin/activate"
pip install --upgrade pip --quiet
pip install -r "$PROJECT_ROOT/requirements.txt" --quiet
echo "  ✓ All dependencies installed."

# ----------------------------------------------------------
# 3. Create required directories
# ----------------------------------------------------------
echo ""
echo "[3/4] Creating project directories..."
mkdir -p "$PROJECT_ROOT/data/chroma_db"
mkdir -p "$PROJECT_ROOT/logs"
mkdir -p "$PROJECT_ROOT/reports"
echo "  ✓ data/chroma_db/"
echo "  ✓ logs/"
echo "  ✓ reports/"

# ----------------------------------------------------------
# 4. Copy .env.example to .env if not exists
# ----------------------------------------------------------
echo ""
echo "[4/4] Checking environment configuration..."
if [ ! -f "$PROJECT_ROOT/config/.env" ]; then
    cp "$PROJECT_ROOT/config/.env.example" "$PROJECT_ROOT/config/.env"
    echo "  ✓ Created config/.env from .env.example"
    echo "  ⚠ IMPORTANT: Edit config/.env with your actual credentials!"
else
    echo "  ✓ config/.env already exists. Skipping."
fi

# ----------------------------------------------------------
# Done
# ----------------------------------------------------------
echo ""
echo "=============================================="
echo "  Setup complete!"
echo "=============================================="
echo ""
echo "Next steps:"
echo "  1. Edit config/.env with your email credentials"
echo "  2. Ensure Ollama is running: ollama serve"
echo "  3. Pull the LLM model: ollama pull llama2"
echo "  4. Run the app: make run"
echo ""
