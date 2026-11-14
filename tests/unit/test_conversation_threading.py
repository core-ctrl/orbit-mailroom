import pytest
from src.email_parser.email_processor import EmailProcessor
from src.utils.database import DatabaseManager


def test_thread_headers_parsing():
    processor = EmailProcessor()
    raw = {
        "id": "email-001",
        "sender": "sarah@acme.com",
        "subject": "Setup problem",
        "body": "I cannot install the CLI package.",
        "message_id": "<msg-001@acme.com>",
        "in_reply_to": "<parent-000@acme.com>",
        "references": "<parent-000@acme.com>",
    }
    email = processor.process(raw)
    assert email is not None
    assert email.message_id == "<msg-001@acme.com>"
    assert email.in_reply_to == "<parent-000@acme.com>"
    assert email.references_header == "<parent-000@acme.com>"


def test_follow_up_links_to_parent_thread(tmp_path):
    db_path = str(tmp_path / "test_threads.db")
    db = DatabaseManager(db_path)
    db.init()

    processor = EmailProcessor()

    # 1. First email arrives
    email1_raw = {
        "id": "msg-1",
        "message_id": "<msg-1@corp.io>",
        "sender": "bob@corp.io",
        "subject": "Cannot login to dashboard",
        "body": "Getting 403 Forbidden on dashboard.",
    }
    email1 = processor.process(email1_raw, db=db)
    assert email1.thread_id == "<msg-1@corp.io>"

    # Store ticket 1 in DB
    extracted1 = {
        "company_name": "Corp", "contact": "Bob",
        "requirement": "403 Forbidden error on dashboard",
        "product": "Dashboard", "priority": "high", "email_type": "Technical Issue"
    }
    db.save(
        email_id="msg-1",
        email=email1,
        extracted=extracted1,
        solution="Try clearing cookies or resetting API token in step 2.",
        response_draft="Please reset your token in step 2.",
        thread_id=email1.thread_id,
        message_id=email1.message_id,
    )

    # 2. Customer replies: "step 2 gave me error 500, what next?"
    reply_raw = {
        "id": "msg-2",
        "message_id": "<msg-2@corp.io>",
        "in_reply_to": "<msg-1@corp.io>",
        "references": "<msg-1@corp.io>",
        "sender": "bob@corp.io",
        "subject": "Re: Cannot login to dashboard",
        "body": "Step 2 gave me error 500, what next?",
    }
    reply_email = processor.process(reply_raw, db=db)

    # Must link to the exact same thread!
    assert reply_email.thread_id == "<msg-1@corp.io>"

    # Verify database can fetch full thread history
    thread_history = db.get_thread_messages(reply_email.thread_id)
    assert len(thread_history) == 1
    assert "403 Forbidden" in thread_history[0]["requirement"]


def test_fallback_subject_sender_thread_matching(tmp_path):
    """When In-Reply-To header is missing, match by normalized subject + sender."""
    db_path = str(tmp_path / "test_fuzzy.db")
    db = DatabaseManager(db_path)
    db.init()

    processor = EmailProcessor()

    # Original email
    orig_raw = {
        "id": "msg-orig",
        "message_id": "<orig-999@client.com>",
        "sender": "claire@client.com",
        "subject": "Billing cycle question",
        "body": "When will my card be charged?",
    }
    orig_email = processor.process(orig_raw, db=db)
    db.save(
        email_id="msg-orig",
        email=orig_email,
        extracted={"company_name": "", "contact": "Claire", "requirement": "Billing cycle", "product": "Billing", "priority": "medium", "email_type": "Billing"},
        solution="Cards are charged on the 1st of every month.",
        response_draft="Your card will be charged on the 1st.",
        thread_id=orig_email.thread_id,
        message_id=orig_email.message_id,
    )

    # Reply with subject "Re: Billing cycle question" but NO in_reply_to header
    reply_raw = {
        "id": "msg-reply",
        "message_id": "<reply-111@client.com>",
        "in_reply_to": "",
        "references": "",
        "sender": "claire@client.com",
        "subject": "Re: Billing cycle question",
        "body": "Can I change that date to the 15th?",
    }
    reply_email = processor.process(reply_raw, db=db)

    # Fallback matches parent thread
    assert reply_email.thread_id == orig_email.thread_id

