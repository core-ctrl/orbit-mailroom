"""
Interactive Setup Wizard for Orbit Mailroom.
"""

from __future__ import annotations
import os
import shutil
from pathlib import Path
import yaml


def run_init_wizard(target_config: str = "config/config.yaml", interactive: bool = True) -> None:
    """Interactively generate a customized config/config.yaml for a new deployment."""
    print("\n" + "=" * 60)
    print("🚀 Welcome to Orbit Mailroom Setup Wizard!")
    print("=" * 60)
    print("This wizard will configure your support inbox in under 2 minutes.\n")

    project_root = Path(__file__).resolve().parents[2]
    starter_kits_dir = project_root / "config" / "starter_kits"

    if interactive:
        # 1. Starter kit selection
        print("Select a starter kit for your business:")
        print("  1) SaaS & Cloud Platform (Default)")
        print("  2) E-Commerce Store")
        print("  3) Internal Enterprise IT Helpdesk")
        print("  4) Freelancer / Creative Agency")
        choice = input("Enter choice [1-4] (default: 1): ").strip() or "1"
        kit_map = {
            "1": "saas.yaml",
            "2": "ecommerce.yaml",
            "3": "it_helpdesk.yaml",
            "4": "agency.yaml",
        }
        kit_file = kit_map.get(choice, "saas.yaml")

        # 2. Business details
        kit_path = starter_kits_dir / kit_file
        with open(kit_path, "r", encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)

        def_name = cfg.get("business", {}).get("name", "My Company")
        b_name = input(f"Business Name (default: '{def_name}'): ").strip() or def_name
        cfg["business"]["name"] = b_name

        def_email = cfg.get("business", {}).get("support_email", "support@example.com")
        b_email = input(f"Support Email Address (default: '{def_email}'): ").strip() or def_email
        cfg["business"]["support_email"] = b_email
        cfg["business"]["signature"] = f"Best regards,\n{b_name} Support Team\n{b_email}"

        # 3. AI provider
        print("\nSelect your AI Provider:")
        print("  1) Local Ollama (100% Free & Offline) (Default)")
        print("  2) OpenAI / Groq / OpenAI-compatible Cloud")
        print("  3) Mock Provider (Testing / Zero Setup)")
        ai_choice = input("Enter choice [1-3] (default: 1): ").strip() or "1"
        if ai_choice == "2":
            cfg["ai"]["provider"] = "openai"
            cfg["ai"]["model"] = "gpt-4o-mini"
            api_key = input("Enter API Key (or leave blank to load from .env): ").strip()
            if api_key:
                cfg["ai"]["api_key"] = api_key
        elif ai_choice == "3":
            cfg["ai"]["provider"] = "mock"
        else:
            cfg["ai"]["provider"] = "ollama"

        # 4. Safe Mode
        cfg["safety"]["auto_send"] = False
        print("\n🔒 Safety Mode: DRAFT REVIEW is enabled by default.")
        print("   The AI will generate drafts without auto-sending to real customers.")

        # 5. Deployment Intent
        print("\nWhere do you plan to run Orbit Mailroom?")
        print("  1) Just trying it out on my laptop (Local testing / demo)")
        print("  2) Always-on server (24/7 support on VPS / Docker / PaaS)")
        env_choice = input("Enter choice [1-2] (default: 1): ").strip() or "1"

        if env_choice == "2":
            print("\n📌 24/7 Server Deployment Notice:")
            print("   Mailroom only reads and answers email while the engine is running.")
            print("   For 24/7 operation, deploy via Docker Compose on an always-on VPS:")
            print("     docker compose up -d")
            print("   (See docs/deploy/vps.md for VPS setup, and docs/deploy/railway_render.md for PaaS)")
        else:
            print("\n💡 Laptop / Local Testing Notice:")
            print("   Mailroom will process emails while this machine is running and awake.")
            print("   When your laptop sleeps or closes, email processing pauses.")
            print("   Deploy to an always-on server whenever you are ready for 24/7 automation.")

        # Write to target using SettingsService (atomically saves config to YAML and secrets to .env)
        from src.utils.settings_service import SettingsService
        service = SettingsService(config_path=target_config)
        service.save_settings(cfg)

        print("\n" + "=" * 60)
        print(f"✅ Configuration successfully saved to: {target_config}")
        print("You can now run:")
        print("  python src/main.py --test-connections")
        print("  python src/main.py")
        print("  python src/web/server.py")
        print("=" * 60 + "\n")
    else:
        # Non-interactive fallback: copy SaaS starter kit
        shutil.copy(starter_kits_dir / "saas.yaml", project_root / target_config)
        print(f"Applied default SaaS starter kit to {target_config}")


if __name__ == "__main__":
    run_init_wizard()

