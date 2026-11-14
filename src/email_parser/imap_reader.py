"""
IMAP Email reader for the AI Support Email Analysis System.

Connects to an IMAP server (e.g. Gmail), fetches UNREAD emails, 
and parses them into a list of dictionaries matching the JSON format.
"""

import email
import imaplib
import re
from email.header import decode_header
from typing import Any, Dict, List

from src.email_parser.base import BaseEmailSource
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ImapEmailReader(BaseEmailSource):
    """Reads unread emails from an IMAP server.

    Args:
        config: Dict with keys: imap_server, imap_port, username, password.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        self._server = config.get("imap_server", "imap.gmail.com")
        self._port = int(config.get("imap_port", 993))
        self._username = config.get("username", "")
        self._password = config.get("password", "")

        if not self._username or not self._password:
            raise ValueError("IMAP username and password must be provided in config (or .env).")

    def test_connection(self) -> bool:
        """Test IMAP server connectivity and authentication."""
        try:
            mail = imaplib.IMAP4_SSL(self._server, self._port)
            mail.login(self._username, self._password)
            mail.logout()
            return True
        except Exception as exc:
            logger.warning("IMAP test_connection failed: %s", exc)
            return False

    def _decode_string(self, value: str) -> str:
        """Decode email header strings."""
        decoded_parts = decode_header(value)
        result = ""
        for part, encoding in decoded_parts:
            if isinstance(part, bytes):
                try:
                    result += part.decode(encoding or "utf-8", errors="replace")
                except LookupError:
                    # Fallback if email specifies an invalid encoding like 'unknown-8bit'
                    result += part.decode("utf-8", errors="replace")
            else:
                result += part
        return result

    def _get_email_body(self, msg: Any) -> str:
        """Extract plain text body from the email message, falling back to HTML."""
        body = ""
        html_body = ""
        
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get("Content-Disposition"))

                if content_type == "text/plain" and "attachment" not in content_disposition:
                    try:
                        body = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                        break
                    except Exception as e:
                        logger.warning("Failed to decode multipart plain text: %s", e)
                elif content_type == "text/html" and "attachment" not in content_disposition:
                    try:
                        html_body = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                    except Exception as e:
                        logger.warning("Failed to decode multipart HTML text: %s", e)
        else:
            if msg.get_content_type() == "text/plain":
                try:
                    body = msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="replace")
                except Exception as e:
                    logger.warning("Failed to decode plain text: %s", e)
            elif msg.get_content_type() == "text/html":
                try:
                    html_body = msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="replace")
                except Exception as e:
                    logger.warning("Failed to decode HTML text: %s", e)
        
        # Fallback: if no plain text was found, strip tags from HTML
        if not body and html_body:
            body = re.sub(r'<[^>]+>', ' ', html_body)
            # Unescape common HTML entities
            body = body.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
        
        # Clean up excessive whitespace
        return re.sub(r'\n{3,}', '\n\n', body).strip()

    def read_emails(self) -> List[Dict[str, Any]]:
        """Connect to IMAP, fetch UNSEEN emails, and return parsed list.

        Returns:
            List of raw email dicts: id, sender, subject, body.
        """
        logger.info("Connecting to IMAP server %s...", self._server)
        
        try:
            # Connect
            mail = imaplib.IMAP4_SSL(self._server, self._port)
            mail.login(self._username, self._password)
            
            # Select inbox
            status, messages = mail.select("INBOX")
            if status != "OK":
                logger.error("Failed to select INBOX: %s", status)
                return []

            # Search for UNSEEN emails
            status, search_data = mail.search(None, "UNSEEN")
            if status != "OK":
                logger.error("Failed to search emails: %s", status)
                return []

            # Limit to the 10 most recent unread emails to prevent overloading the AI
            email_ids = search_data[0].split()[-10:]
            logger.info("Found %d unread email(s) in inbox, fetching top 10 most recent...", len(search_data[0].split()))

            results = []

            for e_id in email_ids:
                status, msg_data = mail.fetch(e_id, "(RFC822)")
                if status != "OK":
                    logger.warning("Failed to fetch email ID %s", e_id)
                    continue

                for response_part in msg_data:
                    if isinstance(response_part, tuple):
                        msg = email.message_from_bytes(response_part[1])
                        
                        subject = self._decode_string(msg.get("Subject", ""))
                        sender = self._decode_string(msg.get("From", ""))
                        body = self._get_email_body(msg)
                        
                        # Level 1: Promotional / Automated Filter
                        is_promotional = False
                        sender_lower = sender.lower()
                        if any(kw in sender_lower for kw in ["noreply", "no-reply", "donotreply", "do-not-reply", "newsletter", "marketing", "bot@", "automated"]):
                            is_promotional = True
                        if msg.get("List-Unsubscribe"):
                            is_promotional = True
                        
                        # Generate a clean ID (we prepend imap- to distinguish from mock data)
                        clean_id = f"imap-{e_id.decode('utf-8')}"
                        
                        results.append({
                            "id": clean_id,
                            "sender": sender,
                            "subject": subject,
                            "body": body,
                            "is_promotional": is_promotional
                        })
            
            mail.logout()
            return results

        except Exception as e:
            logger.error("IMAP error occurred: %s", e, exc_info=True)
            return []
