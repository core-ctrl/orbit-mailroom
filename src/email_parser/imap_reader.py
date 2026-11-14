"""
IMAP Email reader for Open Support Desk.

Connects to an IMAP server (e.g. Gmail, Outlook, Exchange), fetches UNREAD emails,
and parses them into normalized dictionaries. Supports persistent connections,
automatic reconnection on drop, and RFC 2177 IMAP IDLE with polling fallback.
"""

from __future__ import annotations
import email
import imaplib
import re
import socket
import time
from email.header import decode_header
from typing import Any, Dict, List, Optional

from src.email_parser.base import BaseEmailSource
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ImapEmailReader(BaseEmailSource):
    """Reads unread emails from an IMAP server with persistent connection and IDLE support.

    Args:
        config: Dict with keys: imap_server, imap_port, username, password.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        self._server = config.get("imap_server", "imap.gmail.com")
        self._port = int(config.get("imap_port", 993))
        self._username = config.get("username", "")
        self._password = config.get("password", "")
        self._mail: Optional[imaplib.IMAP4_SSL] = None

        if not self._username or not self._password:
            raise ValueError("IMAP username and password must be provided in config (or .env).")

    def connect(self) -> imaplib.IMAP4_SSL:
        """Establish or return an active IMAP SSL connection."""
        if self._mail is not None:
            try:
                status, _ = self._mail.noop()
                if status == "OK":
                    return self._mail
            except Exception:
                logger.debug("IMAP connection was dropped; reconnecting...")
                self._disconnect_silent()

        logger.info("Connecting to IMAP server %s:%d...", self._server, self._port)
        mail = imaplib.IMAP4_SSL(self._server, self._port)
        mail.login(self._username, self._password)
        self._mail = mail
        return self._mail

    def _disconnect_silent(self) -> None:
        if self._mail is not None:
            try:
                self._mail.close()
            except Exception:
                pass
            try:
                self._mail.logout()
            except Exception:
                pass
            self._mail = None

    def close(self) -> None:
        """Close and logout the active IMAP connection."""
        self._disconnect_silent()

    def test_connection(self) -> bool:
        """Test IMAP server connectivity and authentication."""
        try:
            mail = self.connect()
            status, _ = mail.noop()
            return status == "OK"
        except Exception as exc:
            logger.warning("IMAP test_connection failed: %s", exc)
            return False

    def supports_idle(self) -> bool:
        """Check if connected IMAP server advertises the IDLE capability."""
        try:
            mail = self.connect()
            status, caps = mail.capability()
            if status == "OK":
                capabilities = " ".join(part.decode("utf-8", errors="ignore") for part in caps).upper()
                return "IDLE" in capabilities
        except Exception as exc:
            logger.warning("Failed to check IMAP capabilities: %s", exc)
        return False

    def idle_wait(self, timeout_s: int = 30) -> bool:
        """Wait for new incoming emails using RFC 2177 IDLE.

        Falls back to time.sleep(timeout_s) if server does not support IDLE.
        Returns True if activity was detected, False on timeout or fallback.
        """
        if not self.supports_idle():
            logger.debug("Server does not support IDLE; falling back to polling interval (%ds).", timeout_s)
            time.sleep(timeout_s)
            return False

        try:
            mail = self.connect()
            mail.select("INBOX")
            tag = mail._new_tag()
            mail.send(tag + b" IDLE\r\n")
            line = mail.readline()
            if not line.startswith(b"+"):
                logger.warning("IMAP server rejected IDLE command: %r", line)
                return False

            sock = mail.sock
            sock.settimeout(timeout_s)
            has_activity = False
            try:
                resp = mail.readline()
                if resp:
                    has_activity = True
            except (TimeoutError, socket.timeout):
                has_activity = False
            finally:
                sock.settimeout(None)
                mail.send(b"DONE\r\n")
                mail.readline()

            return has_activity
        except Exception as exc:
            logger.warning("IMAP IDLE encountered error: %s; reconnecting next cycle.", exc)
            self._disconnect_silent()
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

        if not body and html_body:
            body = re.sub(r'<[^>]+>', ' ', html_body)
            body = body.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')

        return re.sub(r'\n{3,}', '\n\n', body).strip()

    def read_emails(self) -> List[Dict[str, Any]]:
        """Fetch UNSEEN emails on persistent connection and return parsed list.

        Returns:
            List of raw email dicts: id, sender, subject, body, message_id, in_reply_to, references.
        """
        try:
            mail = self.connect()
            status, messages = mail.select("INBOX")
            if status != "OK":
                logger.error("Failed to select INBOX: %s", status)
                return []

            status, search_data = mail.search(None, "UNSEEN")
            if status != "OK":
                logger.error("Failed to search emails: %s", status)
                return []

            email_ids = search_data[0].split()[-10:]
            logger.info("Found %d unread email(s) in inbox, fetching up to 10...", len(search_data[0].split()))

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
                        message_id = self._decode_string(msg.get("Message-ID", ""))
                        in_reply_to = self._decode_string(msg.get("In-Reply-To", ""))
                        references = self._decode_string(msg.get("References", ""))
                        thread_index = self._decode_string(msg.get("Thread-Index", ""))

                        is_promotional = False
                        sender_lower = sender.lower()
                        if any(kw in sender_lower for kw in ["noreply", "no-reply", "donotreply", "do-not-reply", "newsletter", "marketing", "bot@", "automated"]):
                            is_promotional = True
                        if msg.get("List-Unsubscribe"):
                            is_promotional = True

                        clean_id = f"imap-{e_id.decode('utf-8')}"

                        results.append({
                            "id": clean_id,
                            "sender": sender,
                            "subject": subject,
                            "body": body,
                            "message_id": message_id,
                            "in_reply_to": in_reply_to,
                            "references": references,
                            "thread_index": thread_index,
                            "is_promotional": is_promotional,
                        })

            return results
        except Exception as e:
            logger.error("IMAP error occurred: %s", e, exc_info=True)
            self._disconnect_silent()
            return []
