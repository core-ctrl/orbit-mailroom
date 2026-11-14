"""
Open Support Desk - Main Pipeline Entry Point

Usage:
    python src/main.py [--config config/config.yaml] [--test-connections] [--dry-run]
                       [--init] [--seed] [--dashboard] [--stats]

Pipeline Flow:
    1. Ingest unread emails via configured source (IMAP, JSON, etc.)
    2. Check bot/loop protection & apply spam / promotional heuristic filter
    3. Redact PII (optional/configurable) before sending to LLM
    4. Extract structured requirement details via pluggable AI (Ollama, OpenAI, Groq, Mock)
    5. Evaluate confidence & sensitive keywords for automatic escalation (Legal, refund, breach)
    6. Search knowledge base (RAG) or Product Catalog for relevant context
    7. Generate tailored solution recommendation with citations
    8. Record ticket in tracking spreadsheet (Excel) & SQLite audit database with review status
    9. Generate professional email draft (Draft review mode by default, auto-send opt-in)
    10. Mark email as processed in state manager
"""

import sys
import os
import json
import argparse
from pathlib import Path

# Ensure project root is on the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.config_loader import ConfigLoader
from src.utils.logger import setup_logging, get_logger
from src.utils.database import DatabaseManager
from src.utils.state_manager import StateManager
from src.utils.health_check import run_health_checks
from src.utils.safety_engine import SafetyEngine

from src.email_parser.factory import get_email_source
from src.email_parser.email_processor import EmailProcessor
from src.llm.factory import get_llm_provider
from src.rag.knowledge_base import KnowledgeBase
from src.rag.retriever import Retriever
from src.excel.excel_manager import ExcelManager
from src.response.email_composer import EmailComposer
from src.response.factory import get_email_sender


def run_pipeline(config_path: str = "config/config.yaml", dry_run: bool = False) -> None:
    """Run the email analysis pipeline end-to-end."""

    # -----------------------------------------------------------------------
    # Setup
    # -----------------------------------------------------------------------
    config = ConfigLoader(config_path).config
    setup_logging(
        level=config.get("logging", {}).get("level", "INFO"),
        log_file=config.get("logging", {}).get("file", "logs/app.log"),
    )
    logger = get_logger(__name__)
    logger.info("=" * 60)
    logger.info("Open Support Desk — Starting pipeline %s", "(DRY RUN MODE)" if dry_run else "")
    logger.info("=" * 60)

    # -----------------------------------------------------------------------
    # Initialise pluggable components & safety engine
    # -----------------------------------------------------------------------
    db = DatabaseManager(config["output"]["database_path"])
    if not dry_run:
        db.init()

    state = StateManager(config["output"]["state_file"])
    safety = SafetyEngine(config.get("safety", {}))

    # Pluggable Email Source
    email_source = get_email_source(config.get("email", {}))
    email_processor = EmailProcessor()

    # Pluggable AI / LLM Provider
    ai_config = config.get("ai") or config.get("ollama", {})
    llm_provider = get_llm_provider(ai_config)

    # Knowledge Base (RAG)
    kb = KnowledgeBase(config["chroma"])
    kb.initialize()
    retriever = Retriever(kb, config["chroma"])

    # Excel Tracker
    excel = ExcelManager(config["output"]["excel_path"])
    if not dry_run:
        excel.init_workbook()

    # Composer and Pluggable Email Sender
    business_cfg = config.get("business", {})
    composer = EmailComposer(
        templates_path="config/response_templates.yaml",
        business_config=business_cfg,
    )
    sender = get_email_sender(config.get("email", {}), config.get("safety", {}))

    # -----------------------------------------------------------------------
    # Process emails
    # -----------------------------------------------------------------------
    emails = email_source.read_emails()
    logger.info("Found %d email(s) to process", len(emails))

    processed = 0
    skipped = 0
    failed = 0

    for raw_email in emails:
        email_id = raw_email.get("id") or raw_email.get("message_id", "unknown")

        if state.is_processed(email_id) and not dry_run:
            logger.info("Skipping already-processed email: %s", email_id)
            skipped += 1
            continue

        logger.info("--- Processing email: %s ---", email_id)

        try:
            # Step 1: Parse email into structured object
            email = email_processor.process(raw_email)
            if not email:
                logger.warning("Email %s failed basic validation, skipping.", email_id)
                skipped += 1
                continue

            # Loop protection / Promotional filter
            sender_addr = getattr(email, "sender", "")
            if raw_email.get("is_promotional") or safety.is_loop_or_bot({}, sender_addr):
                logger.info("Level 1 Filter: Flagged as Promotional, Bot, or Mailing List. Skipping AI reply.")
                extracted = {
                    "company_name": "", "contact": "", "requirement": "Promotional / Automated email",
                    "product": "Promotional", "priority": "low", "email_type": "Junk / Spam"
                }
                solution = "Skipped (Promotional / Loop Guard)"
                response_draft = ""

                if not dry_run:
                    excel.append_row(email, extracted, solution)
                    db.save(email_id, email, extracted, solution, response_draft, status="IGNORED")
                    state.mark_processed(email_id)
                logger.info("✓ Successfully processed email: %s", email_id)
                processed += 1
                continue

            # Step 2: Privacy / PII Redaction before AI
            if config.get("safety", {}).get("pii_redaction", True):
                email.body = safety.redact_pii(email.body)

            # Step 3: Extract requirement via LLM
            logger.info("Extracting requirements via LLM (%s)...", ai_config.get("provider", "ollama"))
            extracted = llm_provider.extract_requirement(email)
            logger.info(
                "Extracted: type=%s company=%s product=%s priority=%s",
                extracted.get("email_type", "?"),
                extracted.get("company_name", "?"),
                extracted.get("product", "?"),
                extracted.get("priority", "?"),
            )

            # Level 2: AI Support Desk Filter (Junk / Spam detection)
            email_type = extracted.get("email_type", "").lower()
            if "junk" in email_type or "spam" in email_type:
                logger.info("Level 2 Filter: AI flagged as %s. Skipping auto-reply.", extracted.get("email_type"))
                extracted["product"] = "Junk"
                solution = f"Skipped ({extracted.get('email_type')})"
                response_draft = ""

                if not dry_run:
                    excel.append_row(email, extracted, solution)
                    db.save(email_id, email, extracted, solution, response_draft, status="IGNORED")
                    state.mark_processed(email_id)
                logger.info("✓ Successfully processed email: %s", email_id)
                processed += 1
                continue

            # Step 4: Safety Escalation Check (Legal, refund, breach, critical)
            is_escalated, esc_reason = safety.check_escalation(
                subject=getattr(email, "subject", ""),
                body=getattr(email, "body", ""),
                priority=extracted.get("priority", "medium"),
            )
            ticket_status = "ESCALATED" if is_escalated else "NEEDS_REVIEW"
            if is_escalated:
                logger.warning("SAFETY GUARD: Ticket %s automatically ESCALATED: %s", email_id, esc_reason)

            # Step 5: Context Retrieval (RAG or Catalog)
            logger.info("Retrieving reference context...")
            citations = ""
            catalog_cfg = config.get("catalog", {})
            catalog_path = catalog_cfg.get("path", "data/product_catalog.json")

            if ("sales" in email_type or "product" in email_type) and catalog_cfg.get("enabled", True) and Path(catalog_path).exists():
                logger.info("Loading product catalog for sales/product inquiry...")
                try:
                    with open(catalog_path, "r", encoding="utf-8") as f:
                        catalog_data = json.load(f)

                    b_name = business_cfg.get("name", "Product")
                    catalog_text = f"{b_name.upper()} CATALOG:\n\n"
                    for p in catalog_data:
                        desc = p.get('desc', '')
                        if len(desc) > 200:
                            desc = desc[:200] + "..."
                        catalog_text += f"Product: {p.get('name')}\nPrice: {p.get('price')}\nLink: {p.get('link')}\nBasic/Starter: {p.get('is_basic')}\nDescription: {desc}\n\n"

                    context_text = catalog_text
                    citations = "Product Catalog"
                except Exception as e:
                    logger.warning("Could not load product catalog: %s", e)
                    context_text = "Product catalog not found."
            else:
                logger.info("Searching knowledge base for technical context...")
                query = f"{extracted.get('requirement', '')} {extracted.get('product', '')}".strip()
                chunks = retriever.search(query, top_k=config.get("chroma", {}).get("max_results", 4))
                if chunks:
                    context_text = "\n\n".join(chunks)
                    citations = f"Knowledge Base ({len(chunks)} relevant excerpt{'s' if len(chunks) != 1 else ''})"
                else:
                    # Hallucination Guard: No relevant docs found
                    context_text = "No relevant documentation found."
                    citations = "None (Escalation recommended)"
                    if not is_escalated:
                        ticket_status = "NEEDS_REVIEW"

                logger.info("Retrieved %d documentation chunk(s)", len(chunks))

            # Step 6: Generate solution recommendation
            logger.info("Generating solution recommendation...")
            solution = llm_provider.generate_solution(extracted, context_text)

            # Step 7: Update Excel tracking spreadsheet
            if not dry_run:
                logger.info("Updating tracking spreadsheet...")
                excel.append_row(email, extracted, solution)

            # Step 8: Generate response email draft
            logger.info("Generating response email draft...")
            response_draft = composer.generate(email, extracted, solution, citations=citations)

            # Print draft to console / logs
            logger.info("Response Draft:\n%s", response_draft)

            # Step 9: Send or Draft Email (SAFE BY DEFAULT)
            auto_send = config.get("safety", {}).get("auto_send", False)
            subject = getattr(email, "subject", "Support Inquiry")
            if not subject.lower().startswith("re:"):
                subject = f"Re: {subject}"

            recipient = getattr(email, "sender", "")
            if not dry_run:
                # Only auto-send if NOT escalated and auto_send is True
                if auto_send and not is_escalated:
                    logger.info("Auto-send enabled: Dispatched to %s", recipient)
                    sender.send_email(recipient, subject, response_draft)
                    ticket_status = "SENT"
                else:
                    logger.info("Draft Mode (Safe by default): Ticket saved with status: %s", ticket_status)

            # Step 10: Save to SQLite and mark processed
            if not dry_run:
                db.save(email_id, email, extracted, solution, response_draft, status=ticket_status, citations=citations)
                state.mark_processed(email_id)

            logger.info("✓ Successfully processed email: %s [Status: %s]", email_id, ticket_status)
            processed += 1

        except Exception as exc:
            logger.error("✗ Failed to process email %s: %s", email_id, exc, exc_info=True)
            if not dry_run:
                state.mark_failed(email_id, str(exc))
            failed += 1

    # -----------------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------------
    logger.info("=" * 60)
    logger.info(
        "Pipeline complete — Processed: %d | Skipped: %d | Failed: %d",
        processed, skipped, failed,
    )
    if not dry_run:
        logger.info("Results saved to: %s", config["output"]["excel_path"])
    logger.info("=" * 60)


def print_stats(config_path: str = "config/config.yaml") -> None:
    """Print support desk metrics."""
    config = ConfigLoader(config_path).config
    db = DatabaseManager(config["output"]["database_path"])
    db.init()
    stats = db.get_stats()

    print("\n" + "=" * 50)
    print("📊 Open Support Desk — Performance Analytics")
    print("=" * 50)
    print(f"Total Processed Tickets:   {stats.get('total_tickets', 0)}")
    print(f"Needs Review (In Queue):   {stats.get('needs_review', 0)}")
    print(f"Approved by Human:         {stats.get('approved', 0)}")
    print(f"Auto-Dispatched / Sent:    {stats.get('sent', 0)}")
    print(f"Escalated (Sensitive):     {stats.get('escalated', 0)}")
    print("\nCategory Breakdown:")
    for cat, count in stats.get("categories", {}).items():
        print(f"  • {cat}: {count}")
    print("=" * 50 + "\n")


def main() -> None:
    """CLI entry point for pipeline."""
    parser = argparse.ArgumentParser(description="Open Support Desk - AI-Powered Support Assistant")
    parser.add_argument("--config", default="config/config.yaml", help="Path to configuration file")
    parser.add_argument("--test-connections", action="store_true", help="Run diagnostic health checks on all layers")
    parser.add_argument("--dry-run", action="store_true", help="Process emails without saving state or sending emails")
    parser.add_argument("--init", action="store_true", help="Run interactive setup wizard to generate configuration")
    parser.add_argument("--seed", action="store_true", help="Re-index all documents in data/docs into knowledge base")
    parser.add_argument("--dashboard", action="store_true", help="Launch the Web Review Queue Dashboard")
    parser.add_argument("--port", type=int, default=8080, help="Web Dashboard port (default: 8080)")
    parser.add_argument("--stats", action="store_true", help="Display support desk analytics and metrics")

    args = parser.parse_args()

    if args.init:
        from src.cli.init_wizard import run_init_wizard
        run_init_wizard(target_config=args.config)
    elif args.seed:
        from scripts.seed_docs import main as seed_main
        seed_main()
    elif args.test_connections:
        run_health_checks(args.config)
    elif args.dashboard:
        from src.web.server import start_dashboard
        start_dashboard(port=args.port, config_path=args.config)
    elif args.stats:
        print_stats(args.config)
    else:
        run_pipeline(config_path=args.config, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
