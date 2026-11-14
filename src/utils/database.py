"""
SQLite database manager for Orbit Mailroom.

Single source of truth for support tickets, review status, conversation threads,
and audit history with WAL mode and sensible indexing.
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
    """SQLite manager for storing and managing support tickets and review queues."""

    def __init__(self, db_path: str = "data/emails.db") -> None:
        self._path = Path(db_path)
        os.makedirs(self._path.parent, exist_ok=True)

    def init(self) -> None:
        """Create the database schema and indexes if they do not already exist."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS processed_emails (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    email_id            TEXT UNIQUE NOT NULL,
                    thread_id           TEXT,
                    message_id          TEXT,
                    in_reply_to         TEXT,
                    references_header   TEXT,
                    sender              TEXT,
                    recipient           TEXT,
                    subject             TEXT,
                    company_name        TEXT,
                    contact             TEXT,
                    requirement         TEXT,
                    product             TEXT,
                    priority            TEXT,
                    email_type          TEXT,
                    status              TEXT DEFAULT 'NEEDS_REVIEW',
                    citations           TEXT,
                    solution            TEXT,
                    response_draft      TEXT,
                    is_sent             INTEGER DEFAULT 0,
                    created_at          TEXT,
                    processed_at        TEXT NOT NULL
                )
            """)

            # Schema migration: check and add any missing columns safely
            cursor = conn.execute("PRAGMA table_info(processed_emails)")
            columns = {col[1] for col in cursor.fetchall()}
            
            missing_cols = {
                "thread_id": "TEXT",
                "message_id": "TEXT",
                "in_reply_to": "TEXT",
                "references_header": "TEXT",
                "recipient": "TEXT",
                "status": "TEXT DEFAULT 'NEEDS_REVIEW'",
                "citations": "TEXT DEFAULT ''",
                "email_type": "TEXT DEFAULT 'Other'",
                "is_sent": "INTEGER DEFAULT 0",
                "created_at": "TEXT",
            }
            for col, col_type in missing_cols.items():
                if col not in columns:
                    conn.execute(f"ALTER TABLE processed_emails ADD COLUMN {col} {col_type}")

            # Create performance indexes
            conn.execute("CREATE INDEX IF NOT EXISTS idx_email_id ON processed_emails(email_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_thread_id ON processed_emails(thread_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_status ON processed_emails(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_product ON processed_emails(product)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_message_id ON processed_emails(message_id)")

        logger.info("Database initialised at %s (WAL mode & indexes active)", self._path)

    def save(
        self,
        email_id: str,
        email: Any,
        extracted: Dict[str, Any],
        solution: str,
        response_draft: str,
        status: str = "NEEDS_REVIEW",
        citations: str = "",
        is_sent: bool = False,
        thread_id: Optional[str] = None,
        message_id: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references_header: Optional[str] = None,
    ) -> None:
        """Persist a support ticket into SQLite."""
        now = datetime.now().isoformat()
        created_at_val = getattr(email, "received_at", now)
        if hasattr(created_at_val, "isoformat"):
            created_at_val = created_at_val.isoformat()

        row = {
            "email_id": email_id,
            "thread_id": thread_id or getattr(email, "thread_id", email_id),
            "message_id": message_id or getattr(email, "message_id", ""),
            "in_reply_to": in_reply_to or getattr(email, "in_reply_to", ""),
            "references_header": references_header or getattr(email, "references_header", ""),
            "sender": getattr(email, "sender", ""),
            "recipient": getattr(email, "recipient", ""),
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
            "is_sent": 1 if is_sent else 0,
            "created_at": str(created_at_val),
            "processed_at": str(now),
        }

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO processed_emails
                    (email_id, thread_id, message_id, in_reply_to, references_header,
                     sender, recipient, subject, company_name, contact,
                     requirement, product, priority, email_type, status, citations,
                     solution, response_draft, is_sent, created_at, processed_at)
                VALUES
                    (:email_id, :thread_id, :message_id, :in_reply_to, :references_header,
                     :sender, :recipient, :subject, :company_name, :contact,
                     :requirement, :product, :priority, :email_type, :status, :citations,
                     :solution, :response_draft, :is_sent, :created_at, :processed_at)
                """,
                row,
            )
        logger.debug("Saved ticket email_id=%s [Status: %s]", email_id, status)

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

    def get_thread_messages(self, thread_id: str) -> List[Dict[str, Any]]:
        """Retrieve all messages in a conversation thread in chronological order."""
        if not thread_id:
            return []
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT * FROM processed_emails WHERE thread_id = ? ORDER BY id ASC",
                (thread_id,)
            )
            cols = [d[0] for d in cursor.description]
            return [dict(zip(cols, row)) for row in cursor.fetchall()]

    def find_parent_thread(self, message_id: str, in_reply_to: str, references: str, subject: str, sender: str) -> Optional[str]:
        """Find an existing thread ID based on headers or fallback fuzzy match."""
        with self._connect() as conn:
            # 1. Match by in_reply_to matching message_id
            if in_reply_to:
                row = conn.execute(
                    "SELECT thread_id FROM processed_emails WHERE message_id = ? AND message_id != '' LIMIT 1",
                    (in_reply_to,)
                ).fetchone()
                if row and row[0]:
                    return row[0]

            # 2. Match by references header
            if references:
                ref_list = references.split()
                for ref in ref_list:
                    row = conn.execute(
                        "SELECT thread_id FROM processed_emails WHERE message_id = ? AND message_id != '' LIMIT 1",
                        (ref,)
                    ).fetchone()
                    if row and row[0]:
                        return row[0]

            # 3. Fallback: match by normalized subject + sender
            clean_subject = subject.lower().replace("re:", "").replace("fwd:", "").strip()
            if clean_subject and sender:
                row = conn.execute(
                    """
                    SELECT thread_id FROM processed_emails 
                    WHERE sender = ? AND LOWER(REPLACE(REPLACE(subject, 'Re: ', ''), 're: ', '')) = ?
                    LIMIT 1
                    """,
                    (sender, clean_subject)
                ).fetchone()
                if row and row[0]:
                    return row[0]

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
        """Update ticket status and draft."""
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

    def ping(self) -> bool:
        """Lightweight check to verify SQLite connectivity and table access."""
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT 1").fetchone()
                return bool(row and row[0] == 1)
        except Exception as exc:
            logger.warning("DatabaseManager ping failed: %s", exc)
            return False

    def is_reply_sent(self, email_id: str) -> bool:
        """Check if an email response was already dispatched for email_id."""
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT is_sent FROM processed_emails WHERE email_id = ?",
                (email_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return False
            return bool(row["is_sent"] == 1 or row["is_sent"])

    def mark_reply_sent(self, email_id: str) -> bool:
        """Atomically record that an email response was dispatched."""
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE processed_emails
                SET is_sent = 1, status = 'SENT', processed_at = ?
                WHERE email_id = ?
                """,
                (datetime.now().isoformat(), email_id),
            )
            conn.commit()
            return cursor.rowcount > 0

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn
