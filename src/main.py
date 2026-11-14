"""
Orbit Mailroom - Main Pipeline Entry Point (Decoupled Worker Queue Architecture)

Usage:
    python src/main.py [--config config/config.yaml] [--workers N] [--enqueue-only]
                       [--test-connections] [--dry-run] [--init] [--seed] [--dashboard] [--stats]

Architecture:
    1. Ingestion: Fetches emails from IMAP / JSON and atomically enqueues into SQLite JobQueue.
    2. Worker Pool: N concurrent background workers process jobs idempotently without blocking ingestion.
    3. Thread Tracking: Evaluates conversation history and links follow-up tickets.
    4. Guardrails: PII redaction, loop protection, and sensitive ticket escalation.
    5. Single/Dual Call Optimization: Bypasses LLM solution generation for spam, promos, and acknowledgments.
    6. SQLite is the single source of truth during processing (Excel is on-demand).
"""

from __future__ import annotations
import sys
import os
import json
import argparse
from pathlib import Path
from typing import Any, Dict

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
from src.queue.job_queue import JobQueue
from src.queue.worker_pool import WorkerPool
from src.utils.shutdown import shutdown_coordinator

logger = get_logger(__name__)


def process_single_email(
    raw_email: Dict[str, Any],
    config: Dict[str, Any],
    db: DatabaseManager,
    llm_provider: Any,
    retriever: Any,
    composer: Any,
    sender: Any,
    safety: SafetyEngine,
    state: StateManager,
    dry_run: bool = False,
    job_queue: Optional[JobQueue] = None,
) -> bool:
    """Process a single email job through classification, RAG retrieval, and response drafting."""
    email_processor = EmailProcessor()
    email_id = str(raw_email.get("id") or raw_email.get("message_id") or "unknown")

    # Step 1: Parse and link thread
    email = email_processor.process(raw_email, db=db if not dry_run else None)
    if not email:
        logger.warning("Email %s failed basic validation, skipping.", email_id)
        return False

    thread_id = getattr(email, "thread_id", email_id)

    # Step 2: Loop / Bot / Promotional Filter
    sender_addr = getattr(email, "sender", "")
    if raw_email.get("is_promotional") or safety.is_loop_or_bot({}, sender_addr):
        logger.info("Level 1 Filter: Flagged as Promotional, Bot, or Mailing List. Skipping AI reply.")
        extracted = {
            "company_name": "", "contact": "", "requirement": "Promotional / Automated email",
            "product": "Promotional", "priority": "low", "email_type": "Junk / Spam", "needs_solution": False
        }
        if not dry_run:
            db.save(email_id, email, extracted, "Skipped (Promotional / Loop Guard)", "", status="IGNORED", thread_id=thread_id)
            state.mark_processed(email_id)
        return True

    # Step 3: PII Redaction
    if config.get("safety", {}).get("pii_redaction", True):
        email.body = safety.redact_pii(email.body)

    # Step 4: Merged Extraction + Classification (Single LLM call)
    ai_cfg = config.get("ai") or config.get("ollama", {})
    logger.info("Extracting requirements via LLM (%s)...", ai_cfg.get("provider", "ollama"))
    extracted = llm_provider.extract_requirement(email)

    # Step 5: Check if grounded solution is needed (Single call optimization)
    email_type = extracted.get("email_type", "").lower()
    needs_solution = extracted.get("needs_solution", True)
    if "junk" in email_type or "spam" in email_type or not needs_solution:
        logger.info("Single LLM Call Optimization: Skipping solution generation for %s.", extracted.get("email_type"))
        ticket_status = "IGNORED" if ("junk" in email_type or "spam" in email_type) else "NEEDS_REVIEW"
        if not dry_run:
            db.save(email_id, email, extracted, "Skipped (No solution needed)", "", status=ticket_status, thread_id=thread_id)
            state.mark_processed(email_id)
        return True

    # Step 6: Safety Escalation Check (Legal, refund, breach, critical)
    is_escalated, esc_reason = safety.check_escalation(
        subject=getattr(email, "subject", ""),
        body=getattr(email, "body", ""),
        priority=extracted.get("priority", "medium"),
    )
    ticket_status = "ESCALATED" if is_escalated else "NEEDS_REVIEW"
    if is_escalated:
        logger.warning("SAFETY GUARD: Ticket %s automatically ESCALATED: %s", email_id, esc_reason)

    # Step 7: Context Retrieval (Catalog or RAG)
    citations = ""
    business_cfg = config.get("business", {})
    catalog_cfg = config.get("catalog", {})
    catalog_path = catalog_cfg.get("path", "data/product_catalog.json")

    if ("sales" in email_type or "product" in email_type) and catalog_cfg.get("enabled", True) and Path(catalog_path).exists():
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
        query = f"{extracted.get('requirement', '')} {extracted.get('product', '')}".strip()
        chunks = retriever.search(query, top_k=config.get("chroma", {}).get("max_results", 4))
        if chunks:
            context_text = "\n\n".join(chunks)
            citations = f"Knowledge Base ({len(chunks)} relevant excerpt{'s' if len(chunks) != 1 else ''})"
        else:
            context_text = "No relevant documentation found."
            citations = "None (Escalation recommended)"

    # Step 8: Thread Conversation Context
    if not dry_run and thread_id:
        prior_msgs = db.get_thread_messages(thread_id)
        if prior_msgs:
            logger.info("Thread %s: Found %d prior message(s). Appending context.", thread_id, len(prior_msgs))
            history_lines = ["\n--- PRIOR CONVERSATION THREAD ---"]
            for m in prior_msgs[-3:]:
                history_lines.append(f"Customer: {m.get('requirement', '')}")
                if m.get('response_draft'):
                    history_lines.append(f"Support Reply: {m.get('response_draft', '')[:250]}...")
            context_text = f"{context_text}\n" + "\n".join(history_lines)

    # Step 9: Generate solution recommendation (Call 2)
    logger.info("Generating solution recommendation via LLM...")
    solution = llm_provider.generate_solution(extracted, context_text)

    # Step 10: Generate response draft
    response_draft = composer.generate(email, extracted, solution, citations=citations)

    # Step 11: Send or Draft Email (SAFE BY DEFAULT)
    auto_send = config.get("safety", {}).get("auto_send", False)
    subject = getattr(email, "subject", "Support Inquiry")
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    recipient = getattr(email, "sender", "")
    if not dry_run:
        # Step 12: Persist ticket draft to SQLite first (prevents loss if interrupted)
        db.save(
            email_id=email_id,
            email=email,
            extracted=extracted,
            solution=solution,
            response_draft=response_draft,
            status=ticket_status,
            citations=citations,
            is_sent=False,
            thread_id=thread_id,
            message_id=getattr(email, "message_id", ""),
            in_reply_to=getattr(email, "in_reply_to", ""),
            references_header=getattr(email, "references_header", ""),
        )

        already_sent = db.is_reply_sent(email_id) or (job_queue.is_reply_sent(email_id) if job_queue else False)

        if auto_send and not is_escalated:
            if already_sent:
                logger.warning("Duplicate send prevented: reply already recorded as sent for %s", email_id)
                ticket_status = "SENT"
                db.mark_reply_sent(email_id)
            else:
                logger.info("Auto-send enabled: Dispatched to %s", recipient)
                sent_ok = sender.send_email(
                    recipient,
                    subject,
                    response_draft,
                    in_reply_to=getattr(email, "message_id", ""),
                    references=getattr(email, "references_header", "") or getattr(email, "message_id", ""),
                )
                if sent_ok is not False:
                    ticket_status = "SENT"
                    # Atomically mark reply sent immediately to prevent duplicate sends on restart
                    if job_queue:
                        job_queue.mark_reply_sent(email_id)
                    db.mark_reply_sent(email_id)
                else:
                    logger.warning("Dispatch failed for %s, ticket retained in review queue.", email_id)
        else:
            logger.info("Draft Mode (Safe by default): Ticket saved with status: %s", ticket_status)

        state.mark_processed(email_id)

    logger.info("✓ Processed email %s [Status: %s]", email_id, ticket_status)
    return True


def run_pipeline(
    config_path: str = "config/config.yaml",
    dry_run: bool = False,
    worker_count: Optional[int] = None,
    enqueue_only: bool = False,
) -> None:
    """Run the decoupled email pipeline with persistent queue and worker pool."""
    config = ConfigLoader(config_path).config
    setup_logging(
        level=config.get("logging", {}).get("level", "INFO"),
        log_file=config.get("logging", {}).get("file", "logs/app.log"),
    )
    logger.info("=" * 60)
    logger.info("Orbit Mailroom — Decoupled Pipeline %s", "(DRY RUN)" if dry_run else "")
    logger.info("=" * 60)

    db_path = config["output"]["database_path"]
    db = DatabaseManager(db_path)
    if not dry_run:
        db.init()

    state = StateManager(config["output"]["state_file"])
    safety = SafetyEngine(config.get("safety", {}))
    queue = JobQueue(db_path)

    # Ingestion Layer
    email_source = get_email_source(config.get("email", {}))
    emails = email_source.read_emails()
    logger.info("Ingestion: Fetched %d email(s) from source.", len(emails))

    # Atomically enqueue all fetched emails in < 50ms
    new_jobs = queue.enqueue_batch(emails)
    logger.info("Queue: %d new job(s) enqueued. Queue stats: %s", new_jobs, queue.get_queue_stats())

    if enqueue_only:
        logger.info("Enqueue-only mode: Exiting without processing.")
        return

    # Processing Layer (Workers)
    ai_cfg = config.get("ai") or config.get("ollama", {})
    llm_provider = get_llm_provider(ai_cfg)

    kb = KnowledgeBase(config["chroma"])
    kb.initialize()
    retriever = Retriever(kb, config["chroma"])

    business_cfg = config.get("business", {})
    composer = EmailComposer(
        templates_path="config/response_templates.yaml",
        business_config=business_cfg,
    )
    sender = get_email_sender(config.get("email", {}), config.get("safety", {}))

    # Determine worker count (configurable, defaults to 2)
    workers = worker_count or config.get("queue", {}).get("workers", 2)
    logger.info("WorkerPool: Launching %d concurrent worker thread(s)...", workers)

    def process_job(payload: Dict[str, Any]) -> None:
        process_single_email(
            raw_email=payload,
            config=config,
            db=db,
            llm_provider=llm_provider,
            retriever=retriever,
            composer=composer,
            sender=sender,
            safety=safety,
            state=state,
            dry_run=dry_run,
            job_queue=queue,
        )

    grace_period = float(config.get("queue", {}).get("shutdown_grace_period_s", 25.0))
    pool = WorkerPool(
        job_queue=queue,
        worker_count=workers,
        process_fn=process_job,
        shutdown_grace_period_s=grace_period,
    )

    # Register worker pool with centralized shutdown coordinator
    shutdown_coordinator.register(lambda: pool.stop(), name="WorkerPool")
    shutdown_coordinator.install_signal_handlers()

    pool.start()
    pool.run_until_empty(max_wait=300.0)
    pool.stop()

    logger.info("=" * 60)
    logger.info("Pipeline Complete. Final Queue Stats: %s", queue.get_queue_stats())
    logger.info("=" * 60)


def print_stats(config_path: str = "config/config.yaml") -> None:
    """Print support desk metrics."""
    config = ConfigLoader(config_path).config
    db = DatabaseManager(config["output"]["database_path"])
    db.init()
    queue = JobQueue(config["output"]["database_path"])
    stats = db.get_stats()
    q_stats = queue.get_queue_stats()

    print("\n" + "=" * 50)
    print("📊 Orbit Mailroom — Performance Analytics")
    print("=" * 50)
    print(f"Total Processed Tickets:   {stats.get('total_tickets', 0)}")
    print(f"Needs Review (In Queue):   {stats.get('needs_review', 0)}")
    print(f"Approved by Human:         {stats.get('approved', 0)}")
    print(f"Auto-Dispatched / Sent:    {stats.get('sent', 0)}")
    print(f"Escalated (Sensitive):     {stats.get('escalated', 0)}")
    print("\nQueue Status:")
    print(f"  • Pending Jobs:    {q_stats.get('pending', 0)}")
    print(f"  • Processing Jobs: {q_stats.get('processing', 0)}")
    print(f"  • Completed Jobs:  {q_stats.get('done', 0)}")
    print(f"  • Failed Jobs:     {q_stats.get('failed', 0)}")
    print(f"  • Dead Letter:     {q_stats.get('dead_letter', 0)}")
    print("\nCategory Breakdown:")
    for cat, count in stats.get("categories", {}).items():
        print(f"  • {cat}: {count}")
    print("=" * 50 + "\n")


def main() -> None:
    """CLI entry point for pipeline."""
    parser = argparse.ArgumentParser(description="Orbit Mailroom - AI-Powered Email Automation Framework")
    parser.add_argument("--config", default="config/config.yaml", help="Path to configuration file")
    parser.add_argument("--workers", type=int, default=None, help="Number of concurrent worker threads")
    parser.add_argument("--enqueue-only", action="store_true", help="Enqueue fetched emails without running worker processing")
    parser.add_argument("--test-connections", action="store_true", help="Run diagnostic health checks on all layers")
    parser.add_argument("--dry-run", action="store_true", help="Process emails without saving state or sending emails")
    parser.add_argument("--init", action="store_true", help="Run interactive setup wizard to generate configuration")
    parser.add_argument("--seed", action="store_true", help="Re-index all documents in data/docs into knowledge base")
    parser.add_argument("--dashboard", action="store_true", help="Launch the Web Review Queue Dashboard")
    parser.add_argument("--port", type=int, default=8080, help="Web Dashboard port (default: 8080)")
    parser.add_argument("--stats", action="store_true", help="Display support desk analytics and metrics")
    parser.add_argument("--export", choices=["excel", "csv"], help="Export all SQLite tickets to Excel or CSV on demand")

    args = parser.parse_args()

    if args.export:
        config = ConfigLoader(args.config).config
        db = DatabaseManager(config["output"]["database_path"])
        db.init()
        excel = ExcelManager(config["output"]["excel_path"])
        if args.export == "excel":
            out = excel.export_from_db(db)
            print(f"✅ Excel snapshot exported successfully to: {out}")
        else:
            out = excel.export_to_csv(db)
            print(f"✅ CSV exported successfully to: {out}")
    elif args.init:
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
        run_pipeline(
            config_path=args.config,
            dry_run=args.dry_run,
            worker_count=args.workers,
            enqueue_only=args.enqueue_only,
        )


if __name__ == "__main__":
    main()
