"""
Email sender module for Open Support Desk.

Connects to an SMTP server (e.g. Gmail, Outlook, SendGrid) to send automated response emails.
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any, Dict

from src.response.base import BaseEmailSender
from src.utils.logger import get_logger

logger = get_logger(__name__)


class EmailSender(BaseEmailSender):
    """Sends outbound emails via SMTP.

    Args:
        config: Dict with keys: smtp_server, smtp_port, username, password.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        self._server = config.get("smtp_server", "smtp.gmail.com")
        self._port = int(config.get("smtp_port", 587))
        self._username = config.get("username", "")
        self._password = config.get("password", "")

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

    def send_email(self, to_address: str, subject: str, body: str) -> bool:
        """Send an email via SMTP.

        Args:
            to_address: The recipient email address.
            subject: The email subject line.
            body: The email body text.

        Returns:
            True if successful, False otherwise.
        """
        if not to_address:
            logger.error("Cannot send email: No recipient address provided.")
            return False

        # Extract just the email address if format is "Name <email@example.com>"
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

            msg.attach(MIMEText(body, 'plain', 'utf-8'))

            logger.info("Connecting to SMTP server %s...", self._server)
            with smtplib.SMTP(self._server, self._port, timeout=30) as server:
                server.starttls()
                server.login(self._username, self._password)
                server.send_message(msg)

            logger.info("Successfully sent response email to: %s", recipient)
            return True

        except Exception as e:
            logger.error("Failed to send email to %s: %s", recipient, e, exc_info=True)
            return False
