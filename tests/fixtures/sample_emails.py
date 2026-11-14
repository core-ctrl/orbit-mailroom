from datetime import datetime

# A sample raw email dictionary mapping that might be returned or used by tests
SAMPLE_RAW_EMAILS = [
    {
        "message_id": "<test-1@example.com>",
        "subject": "App keeps crashing on startup",
        "sender": "John Doe <john@example.com>",
        "body_text": "Hi,\nEvery time I open the app, it crashes immediately. I am using version 2.1 on iOS 16.\nPlease help!\n-John",
        "received_at": datetime.now(),
    },
    {
        "message_id": "<test-2@example.com>",
        "subject": "Billing issue",
        "sender": "Jane Smith <jane@example.com>",
        "body_text": "Hello,\nI was charged twice for my subscription this month. Can you please refund the extra charge?\nThanks,\nJane",
        "received_at": datetime.now(),
    }
]

SAMPLE_PARSED_EMAILS = []
# To be filled during tests or mocked
