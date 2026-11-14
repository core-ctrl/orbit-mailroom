"""
Email sender module for Open Support Desk.

Connects to an SMTP server (e.g. Gmail, Outlook, SendGrid) to send automated response emails.
Enforces send rate limiting (configurable minimum spacing and daily send cap) to prevent
spam flagging and API throttling. Outbound sending remains strictly opt-in.
"""

from __future__ import annotations
import smtplib
import threading
import time
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, Optional

from src.response.base import BaseEmailSender
from src.utils.logger import get_logger

logger = get_logger(__name__)


class EmailSender(BaseEmailSender):
    """Sends outbound emails via SMTP with rate limiting and thread preservation.

    Args:
        config: Dict with keys: smtp_server, smtp_port, username, password, min_send_interval_s.
        safety_config: Optional dict with keys: max_daily_sends, auto_send.
    """

    def __init__(
        self,
        config: Dict[str, Any],
        safety_config: Optional[Dict[str, Any]] = None,
    ) -> None:
        self._server = config.get("smtp_server", "smtp.gmail.com")
        self._port = int(config.get("smtp_port", 587))
        self._username = config.get("username", "")
        self._password = config.get("password", "")

        safety = safety_config or {}
        self.min_send_interval_s = float(
            config.get("min_send_interval_s", safety.get("min_send_interval_s", 2.0))
        )
        self.max_daily_sends = int(safety.get("max_daily_sends", 50))

        self._last_send_time = 0.0
        self._daily_sends_count = 0
        self._current_date = datetime.now().date()
        self._lock = threading.Lock()

        if not self._username or not self._password:
            logger.warning("SMTP username or password missing in configuration.")

    def test_connection(self) -> bool:
        """Test SMTP server connectivity and authentication."""
        if not self._username or not self._password:
            return False
        try:
            with smtplib.SMTP(self._server, self._port, timeout=10) as server:
                server.starttls()
                server.login(self._username, self._password)
            return True
        except Exception as exc:
            logger.warning("SMTP test_connection failed: %s", exc)
            return False

    def get_send_stats(self) -> Dict[str, Any]:
        """Return current send statistics and limits."""
        with self._lock:
            return {
                "daily_sends_count": self._daily_sends_count,
                "max_daily_sends": self.max_daily_sends,
                "min_send_interval_s": self.min_send_interval_s,
            }

    def send_email(
        self,
        to_address: str,
        subject: str,
        body: str,
        in_reply_to: str | None = None,
        references: str | None = None,
    ) -> bool:
        """Send an email via SMTP with RFC-5322 thread headers, honoring rate limits."""
        if not to_address:
            logger.error("Cannot send email: No recipient address provided.")
            return False

        with self._lock:
            # Day rollover
            today = datetime.now().date()
            if today != self._current_date:
                self._current_date = today
                self._daily_sends_count = 0

            # Circuit breaker: daily send limit
            if self._daily_sends_count >= self.max_daily_sends:
                logger.error(
                    "Daily send limit reached (%d/%d). Halting outbound dispatch.",
                    self._daily_sends_count,
                    self.max_daily_sends,
                )
                return False

            # Rate limiting spacing
            elapsed = time.time() - self._last_send_time
            if self._last_send_time > 0 and elapsed < self.min_send_interval_s:
                sleep_needed = self.min_send_interval_s - elapsed
                logger.debug("Rate-limiting active: sleeping for %.2fs...", sleep_needed)
                time.sleep(sleep_needed)

            # Extract recipient email address
            recipient = to_address
            if "<" in to_address and ">" in to_address:
                recipient = to_address.split("<")[1].split(">")[0].strip()

            if not recipient or "@" not in recipient:
                logger.error("Cannot send email: Invalid recipient address format '%s'.", to_address)
                return False

            try:
                msg = MIMEMultipart()
                msg['From'] = self._username
                msg['To'] = recipient
                msg['Subject'] = subject
                if in_reply_to:
                    msg['In-Reply-To'] = in_reply_to
                if references:
                    msg['References'] = references
                elif in_reply_to:
                    msg['References'] = in_reply_to

                msg.attach(MIMEText(body, 'plain', 'utf-8'))

                logger.info("Connecting to SMTP server %s...", self._server)
                with smtplib.SMTP(self._server, self._port, timeout=30) as server:
                    server.starttls()
                    server.login(self._username, self._password)
                    server.send_message(msg)

                self._last_send_time = time.time()
                self._daily_sends_count += 1
                logger.info(
                    "Successfully sent response email to %s (daily total: %d/%d)",
                    recipient,
                    self._daily_sends_count,
                    self.max_daily_sends,
                )
                return True

            except Exception as e:
                logger.error("Failed to send email to %s: %s", recipient, e, exc_info=True)
                return False
