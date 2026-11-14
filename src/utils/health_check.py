"""
Health check and connection diagnostic utility for Open Support Desk.
"""

from __future__ import annotations
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typing import Any, Dict
from pathlib import Path

from src.utils.config_loader import ConfigLoader
from src.llm.factory import get_llm_provider
from src.email_parser.factory import get_email_source
from src.response.factory import get_email_sender
from src.utils.database import DatabaseManager
from src.utils.logger import get_logger

logger = get_logger(__name__)


def run_health_checks(config_path: str = "config/config.yaml") -> Dict[str, bool]:
    """Test all system components and layers.

    Returns:
        Dict mapping component name to boolean health status.
    """
    config = ConfigLoader(config_path).config
    results: Dict[str, bool] = {}

    print("\n🔍 Running Open Support Desk Diagnostics & Health Checks...\n" + "=" * 60)

    # 1. AI Layer
    ai_cfg = config.get("ai") or config.get("ollama", {})
    provider_name = ai_cfg.get("provider", "ollama")
    model_name = ai_cfg.get("model", "unknown")
    concurrency = ai_cfg.get("max_concurrent_calls", 2)
    try:
        import time
        t0 = time.time()
        ai_provider = get_llm_provider(ai_cfg)
        ai_ok = ai_provider.test_connection()
        latency_ms = (time.time() - t0) * 1000
        results["AI Provider"] = ai_ok
        status = f"✅ CONNECTED (Latency: {latency_ms:.1f}ms, Workers: {concurrency}, Model: {model_name})" if ai_ok else "⚠️ UNREACHABLE (Check if local server is running or API key is set)"
        print(f"[{provider_name.upper()} AI]: {status}")
        if provider_name == "ollama" and any(tag in str(model_name).lower() for tag in ["1b", "2b", "3b", "tiny"]):
            print(f"   ⚠️ Model Warning: '{model_name}' has < 7B parameters. For higher extraction accuracy, 7B+ (e.g. llama3:8b) is advised.")
    except Exception as e:
        results["AI Provider"] = False
        print(f"[{provider_name.upper()} AI]: ❌ ERROR ({e})")

    # 2. Email Source Layer
    email_cfg = config.get("email", {})
    source_type = email_cfg.get("source", "json")
    try:
        email_source = get_email_source(email_cfg)
        source_ok = email_source.test_connection()
        results["Email Source"] = source_ok
        status = "✅ OK" if source_ok else "⚠️ FAILED (Check credentials or file path)"
        print(f"[EMAIL SOURCE ({source_type.upper()})]: {status}")
    except Exception as e:
        results["Email Source"] = False
        print(f"[EMAIL SOURCE ({source_type.upper()})]: ❌ ERROR ({e})")

    # 3. Email Sender Layer
    safety_cfg = config.get("safety", {})
    auto_send = safety_cfg.get("auto_send", False)
    try:
        sender = get_email_sender(email_cfg, safety_cfg)
        sender_ok = sender.test_connection()
        results["Email Sender"] = sender_ok
        mode_str = "SMTP LIVE" if auto_send else "DRAFT REVIEW MODE (Safe by default)"
        status = "✅ OK" if sender_ok else "⚠️ FAILED"
        print(f"[EMAIL SENDER ({mode_str})]: {status}")
    except Exception as e:
        results["Email Sender"] = False
        print(f"[EMAIL SENDER]: ❌ ERROR ({e})")

    # 4. Vector Database / RAG
    chroma_dir = config.get("chroma", {}).get("persist_directory", "data/chroma_db")
    try:
        from src.rag.knowledge_base import KnowledgeBase
        kb = KnowledgeBase(config["chroma"])
        kb.initialize()
        results["Vector Store (ChromaDB)"] = True
        print(f"[VECTOR STORE (ChromaDB)]: ✅ INITIALIZED ({chroma_dir})")
    except Exception as e:
        results["Vector Store (ChromaDB)"] = False
        print(f"[VECTOR STORE (ChromaDB)]: ❌ ERROR ({e})")

    # 5. SQLite Database
    db_path = config.get("output", {}).get("database_path", "data/emails.db")
    try:
        db = DatabaseManager(db_path)
        db.init()
        results["SQLite Database"] = True
        print(f"[DATABASE (SQLite)]: ✅ OK ({db_path})")
    except Exception as e:
        results["SQLite Database"] = False
        print(f"[DATABASE (SQLite)]: ❌ ERROR ({e})")

    # 6. Excel Tracker
    excel_path = config.get("output", {}).get("excel_path", "data/tracking.xlsx")
    try:
        from src.excel.excel_manager import ExcelManager
        excel = ExcelManager(excel_path)
        excel.init_workbook()
        results["Excel Tracker"] = True
        print(f"[EXCEL TRACKER]: ✅ OK ({excel_path})")
    except Exception as e:
        results["Excel Tracker"] = False
        print(f"[EXCEL TRACKER]: ❌ ERROR ({e})")

    print("=" * 60 + "\n")
    return results


if __name__ == "__main__":
    run_health_checks()
