"""
Lightweight SQLite-backed Job Queue for Orbit Mailroom.

Provides persistent, idempotent queuing with states:
'pending', 'processing', 'done', 'failed', 'dead_letter'.
Recovers stale jobs after worker crashes.
"""

from __future__ import annotations
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.utils.logger import get_logger

logger = get_logger(__name__)


class JobQueue:
    """SQLite-backed persistent queue for decoupling email ingestion from AI processing."""

    def __init__(self, db_path: str = "data/emails.db", max_retries: int = 3, stale_timeout_s: int = 300) -> None:
        self._path = Path(db_path)
        self.max_retries = max_retries
        self.stale_timeout_s = stale_timeout_s
        self._init_table()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init_table(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS job_queue (
                    job_id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    email_id        TEXT UNIQUE NOT NULL,
                    payload_json    TEXT NOT NULL,
                    status          TEXT DEFAULT 'pending',
                    worker_id       TEXT,
                    retry_count     INTEGER DEFAULT 0,
                    max_retries     INTEGER DEFAULT 3,
                    error_message   TEXT,
                    locked_at       TEXT,
                    reply_sent      INTEGER DEFAULT 0,
                    sent_at         TEXT,
                    created_at      TEXT NOT NULL,
                    updated_at      TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_job_status ON job_queue(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_job_email_id ON job_queue(email_id)")

            # Safe schema migration for existing databases
            cursor = conn.execute("PRAGMA table_info(job_queue)")
            columns = {col[1] for col in cursor.fetchall()}
            if "reply_sent" not in columns:
                conn.execute("ALTER TABLE job_queue ADD COLUMN reply_sent INTEGER DEFAULT 0")
            if "sent_at" not in columns:
                conn.execute("ALTER TABLE job_queue ADD COLUMN sent_at TEXT")

    def enqueue(self, raw_email: Dict[str, Any]) -> bool:
        """Enqueue an incoming email. Idempotent: duplicates are ignored."""
        email_id = str(raw_email.get("id") or raw_email.get("message_id") or "unknown")
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(raw_email)

        with self._connect() as conn:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO job_queue (email_id, payload_json, status, max_retries, created_at, updated_at)
                    VALUES (?, ?, 'pending', ?, ?, ?)
                    ON CONFLICT(email_id) DO NOTHING
                    """,
                    (email_id, payload, self.max_retries, now, now),
                )
                if cursor.rowcount > 0:
                    logger.debug("Enqueued job for email_id=%s", email_id)
                    return True
                else:
                    logger.debug("Duplicate email_id=%s ignored in queue", email_id)
                    return False
            except sqlite3.IntegrityError:
                return False

    def enqueue_batch(self, emails: List[Dict[str, Any]]) -> int:
        """Enqueue multiple emails in a single transaction."""
        now = datetime.now(timezone.utc).isoformat()
        enqueued = 0
        with self._connect() as conn:
            for raw_email in emails:
                email_id = str(raw_email.get("id") or raw_email.get("message_id") or "unknown")
                payload = json.dumps(raw_email)
                cursor = conn.execute(
                    """
                    INSERT INTO job_queue (email_id, payload_json, status, max_retries, created_at, updated_at)
                    VALUES (?, ?, 'pending', ?, ?, ?)
                    ON CONFLICT(email_id) DO NOTHING
                    """,
                    (email_id, payload, self.max_retries, now, now),
                )
                if cursor.rowcount > 0:
                    enqueued += 1
        logger.info("Batch enqueue: %d new job(s) added to queue.", enqueued)
        return enqueued

    def fetch_next_job(self, worker_id: str) -> Optional[Dict[str, Any]]:
        """Atomically claim the next pending job."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                SELECT job_id, email_id, payload_json, retry_count
                FROM job_queue
                WHERE status = 'pending'
                ORDER BY job_id ASC
                LIMIT 1
                """
            )
            row = cursor.fetchone()
            if not row:
                return None

            job_id, email_id, payload_str, retries = row[0], row[1], row[2], row[3]

            # Atomically lock this job for worker_id
            cursor_update = conn.execute(
                """
                UPDATE job_queue
                SET status = 'processing', worker_id = ?, locked_at = ?, updated_at = ?
                WHERE job_id = ? AND status = 'pending'
                """,
                (worker_id, now, now, job_id),
            )
            if cursor_update.rowcount == 0:
                # Race condition: claimed by another worker
                return None

            return {
                "job_id": job_id,
                "email_id": email_id,
                "payload": json.loads(payload_str),
                "retry_count": retries,
            }

    def mark_done(self, job_id: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE job_queue SET status = 'done', updated_at = ?, locked_at = NULL WHERE job_id = ?",
                (now, job_id),
            )

    def mark_failed(self, job_id: int, error: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            row = conn.execute("SELECT retry_count, max_retries FROM job_queue WHERE job_id = ?", (job_id,)).fetchone()
            if row:
                retries, max_retries = row[0] + 1, row[1]
                new_status = "dead_letter" if retries >= max_retries else "failed"
                conn.execute(
                    """
                    UPDATE job_queue
                    SET status = ?, retry_count = ?, error_message = ?, updated_at = ?, locked_at = NULL
                    WHERE job_id = ?
                    """,
                    (new_status, retries, str(error)[:500], now, job_id),
                )

    def recover_stale_jobs(self) -> int:
        """Recover jobs left in 'processing' state past stale_timeout_s (e.g. after crash)."""
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=self.stale_timeout_s)).isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE job_queue
                SET status = 'pending', worker_id = NULL, locked_at = NULL
                WHERE status = 'processing' AND locked_at < ?
                """,
                (cutoff,),
            )
            recovered = cursor.rowcount
            if recovered > 0:
                logger.warning("Recovered %d stale/abandoned job(s) back to 'pending'.", recovered)
            return recovered

    def requeue_in_flight_jobs(self, worker_ids: Optional[List[str]] = None) -> int:
        """Immediately reset in-flight 'processing' jobs back to 'pending' on graceful shutdown."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            if worker_ids:
                placeholders = ",".join("?" for _ in worker_ids)
                cursor = conn.execute(
                    f"""
                    UPDATE job_queue
                    SET status = 'pending', worker_id = NULL, locked_at = NULL, updated_at = ?
                    WHERE status = 'processing' AND worker_id IN ({placeholders})
                    """,
                    [now] + worker_ids,
                )
            else:
                cursor = conn.execute(
                    """
                    UPDATE job_queue
                    SET status = 'pending', worker_id = NULL, locked_at = NULL, updated_at = ?
                    WHERE status = 'processing'
                    """,
                    (now,),
                )
            requeued = cursor.rowcount
            if requeued > 0:
                logger.info("Safely requeued %d in-flight job(s) back to 'pending' on shutdown.", requeued)
            return requeued

    def retry_all_failed(self) -> int:
        """Reset failed and dead_letter jobs back to 'pending'."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE job_queue
                SET status = 'pending', worker_id = NULL, locked_at = NULL, updated_at = ?
                WHERE status IN ('failed', 'dead_letter')
                """,
                (now,),
            )
            return cursor.rowcount

    def get_queue_stats(self) -> Dict[str, int]:
        """Return counts by status."""
        with self._connect() as conn:
            cursor = conn.execute("SELECT status, COUNT(*) FROM job_queue GROUP BY status")
            stats = {row[0]: row[1] for row in cursor.fetchall()}
            return {
                "pending": stats.get("pending", 0),
                "processing": stats.get("processing", 0),
                "done": stats.get("done", 0),
                "failed": stats.get("failed", 0),
                "dead_letter": stats.get("dead_letter", 0),
            }

    def is_reply_sent(self, email_id: str) -> bool:
        """Check if an email response was dispatched for a given email_id."""
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT reply_sent FROM job_queue WHERE email_id = ?",
                (email_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return False
            return bool(row["reply_sent"] == 1 or row["reply_sent"])

    def mark_reply_sent(self, email_id: str) -> bool:
        """Atomically record in job_queue that the response email was sent."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE job_queue
                SET reply_sent = 1, sent_at = ?, updated_at = ?
                WHERE email_id = ?
                """,
                (now, now, email_id),
            )
            conn.commit()
            return cursor.rowcount > 0
