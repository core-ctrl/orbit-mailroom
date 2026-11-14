"""
SQLite database manager for Open Support Desk.

Stores full pipeline results and review status per email for audit, tracking, and web dashboard.
"""

from __future__ import annotations
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.utils.logger import get_logger

logger = get_logger(__name__)


class DatabaseManager:
    """SQLite manager for storing and managing support tickets and review queues.

    Args:
        db_path: Path to the SQLite database file.
    """

    def __init__(self, db_path: str = "data/emails.db") -> None:
        self._path = Path(db_path)
        os.makedirs(self._path.parent, exist_ok=True)

    def init(self) -> None:
        """Create the database schema if it does not already exist."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS processed_emails (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    email_id        TEXT UNIQUE NOT NULL,
                    sender          TEXT,
                    subject         TEXT,
                    company_name    TEXT,
                    contact         TEXT,
                    requirement     TEXT,
                    product         TEXT,
                    priority        TEXT,
                    email_type      TEXT,
                    status          TEXT DEFAULT 'NEEDS_REVIEW',
                    citations       TEXT,
                    solution        TEXT,
                    response_draft  TEXT,
                    processed_at    TEXT NOT NULL
                )
            """)
            # Schema migration: check if status, citations, or email_type columns exist
            cursor = conn.execute("PRAGMA table_info(processed_emails)")
            columns = [col[1] for col in cursor.fetchall()]
            if "status" not in columns:
                conn.execute("ALTER TABLE processed_emails ADD COLUMN status TEXT DEFAULT 'NEEDS_REVIEW'")
            if "citations" not in columns:
                conn.execute("ALTER TABLE processed_emails ADD COLUMN citations TEXT DEFAULT ''")
            if "email_type" not in columns:
                conn.execute("ALTER TABLE processed_emails ADD COLUMN email_type TEXT DEFAULT 'Other'")
        logger.info("Database initialised at %s", self._path)

    def save(
        self,
        email_id: str,
        email: Any,
        extracted: Dict[str, Any],
        solution: str,
        response_draft: str,
        status: str = "NEEDS_REVIEW",
        citations: str = "",
    ) -> None:
        """Persist a support ticket."""
        row = {
            "email_id": email_id,
            "sender": getattr(email, "sender", ""),
            "subject": getattr(email, "subject", ""),
            "company_name": extracted.get("company_name", ""),
            "contact": extracted.get("contact", ""),
            "requirement": extracted.get("requirement", ""),
            "product": extracted.get("product", ""),
            "priority": extracted.get("priority", "medium"),
            "email_type": extracted.get("email_type", "Other"),
            "status": status,
            "citations": citations,
            "solution": solution,
            "response_draft": response_draft,
            "processed_at": datetime.now().isoformat(),
        }

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO processed_emails
                    (email_id, sender, subject, company_name, contact,
                     requirement, product, priority, email_type, status, citations,
                     solution, response_draft, processed_at)
                VALUES
                    (:email_id, :sender, :subject, :company_name, :contact,
                     :requirement, :product, :priority, :email_type, :status, :citations,
                     :solution, :response_draft, :processed_at)
                """,
                row,
            )
        logger.debug("Saved ticket email_id=%s with status=%s", email_id, status)

    def get(self, email_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a stored ticket by email ID."""
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT * FROM processed_emails WHERE email_id = ?", (email_id,)
            )
            row = cursor.fetchone()
            if row:
                cols = [d[0] for d in cursor.description]
                return dict(zip(cols, row))
        return None

    def get_all_tickets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve all tickets, optionally filtered by status."""
        with self._connect() as conn:
            if status:
                cursor = conn.execute(
                    "SELECT * FROM processed_emails WHERE status = ? ORDER BY id DESC", (status,)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM processed_emails ORDER BY id DESC"
                )
            cols = [d[0] for d in cursor.description]
            return [dict(zip(cols, row)) for row in cursor.fetchall()]

    def update_ticket_status(self, email_id: str, status: str, draft: Optional[str] = None) -> bool:
        """Update ticket status (e.g. APPROVED, REJECTED, ESCALATED) and optionally the draft text."""
        with self._connect() as conn:
            if draft is not None:
                cursor = conn.execute(
                    "UPDATE processed_emails SET status = ?, response_draft = ? WHERE email_id = ?",
                    (status, draft, email_id),
                )
            else:
                cursor = conn.execute(
                    "UPDATE processed_emails SET status = ? WHERE email_id = ?",
                    (status, email_id),
                )
            return cursor.rowcount > 0

    def get_stats(self) -> Dict[str, Any]:
        """Generate high-level ticket analytics."""
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM processed_emails").fetchone()[0]
            needs_review = conn.execute("SELECT COUNT(*) FROM processed_emails WHERE status = 'NEEDS_REVIEW'").fetchone()[0]
            approved = conn.execute("SELECT COUNT(*) FROM processed_emails WHERE status = 'APPROVED'").fetchone()[0]
            sent = conn.execute("SELECT COUNT(*) FROM processed_emails WHERE status = 'SENT'").fetchone()[0]
            escalated = conn.execute("SELECT COUNT(*) FROM processed_emails WHERE status = 'ESCALATED'").fetchone()[0]

            categories_cursor = conn.execute("SELECT email_type, COUNT(*) FROM processed_emails GROUP BY email_type")
            categories = {row[0] or "Unknown": row[1] for row in categories_cursor.fetchall()}

            return {
                "total_tickets": total,
                "needs_review": needs_review,
                "approved": approved,
                "sent": sent,
                "escalated": escalated,
                "categories": categories,
            }

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        return conn
