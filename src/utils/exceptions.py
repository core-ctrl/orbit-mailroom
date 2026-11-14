"""
Simplified exception hierarchy for the AI Support Email Analysis System (MVP).

Includes merged exceptions from the former src/email/exceptions.py.
"""

from typing import Any, Dict, Optional


# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------

class AppError(Exception):
    """Base exception for the AI Support Email Analysis System."""

    def __init__(self, message: str = "An application error occurred.") -> None:
        self.message = message
        super().__init__(self.message)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class ConfigError(AppError):
    """Raised when configuration loading or validation fails."""


# ---------------------------------------------------------------------------
# Email errors (merged from src/email/exceptions.py)
# ---------------------------------------------------------------------------

class EmailReadError(AppError):
    """Raised when email retrieval fails."""


class EmailConnectionError(EmailReadError):
    """Raised when connecting to an IMAP server fails."""

    def __init__(self, message: str = "Failed to connect to IMAP server",
                 host: Optional[str] = None, port: Optional[int] = None) -> None:
        detail = f" ({host}:{port})" if host else ""
        super().__init__(f"{message}{detail}")


class EmailAuthenticationError(EmailReadError):
    """Raised when IMAP authentication fails."""

    def __init__(self, message: str = "IMAP authentication failed",
                 username: Optional[str] = None) -> None:
        detail = f" (user={username})" if username else ""
        super().__init__(f"{message}{detail}")


class EmailFetchError(EmailReadError):
    """Raised when emails cannot be fetched."""

    def __init__(self, message: str = "Failed to fetch email",
                 email_id: Optional[str] = None) -> None:
        detail = f" (id={email_id})" if email_id else ""
        super().__init__(f"{message}{detail}")


class EmailProcessError(AppError):
    """Raised when email processing fails."""


class EmailParseError(EmailProcessError):
    """Raised when email MIME parsing fails."""


class EmailEncodingError(EmailProcessError):
    """Raised when email content cannot be decoded."""


class EmailValidationError(AppError):
    """Raised when an email fails validation."""


class InvalidEmailError(EmailValidationError):
    """Raised when an email fails structural validation."""

    def __init__(self, message: str = "Email failed validation",
                 issues: Optional[list] = None) -> None:
        self.issues = issues or []
        detail = f": {'; '.join(self.issues)}" if self.issues else ""
        super().__init__(f"{message}{detail}")


# ---------------------------------------------------------------------------
# LLM errors
# ---------------------------------------------------------------------------

class LLMError(AppError):
    """Base exception for LLM/Ollama failures."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM request times out."""


class LLMParseError(LLMError):
    """Raised when the LLM response cannot be parsed."""


# ---------------------------------------------------------------------------
# RAG errors
# ---------------------------------------------------------------------------

class RAGError(AppError):
    """Base exception for RAG failures."""


class RAGIndexError(RAGError):
    """Raised when document indexing fails."""


class RAGRetrievalError(RAGError):
    """Raised when document retrieval fails."""


# ---------------------------------------------------------------------------
# Excel errors
# ---------------------------------------------------------------------------

class ExcelError(AppError):
    """Raised when Excel file operations fail."""


# ---------------------------------------------------------------------------
# Database / state errors
# ---------------------------------------------------------------------------

class DatabaseError(AppError):
    """Raised when SQLite database operations fail."""


class StateError(AppError):
    """Raised when state management fails."""
