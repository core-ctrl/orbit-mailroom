import os
from unittest.mock import patch
import pytest
from src.excel.excel_manager import ExcelManager
from src.utils.database import DatabaseManager


def test_export_from_db_creates_excel(tmp_path):
    db_path = str(tmp_path / "test_export.db")
    db = DatabaseManager(db_path)
    db.init()

    # Save a mock ticket
    mock_email = type("MockEmail", (), {
        "sender": "alex@acme.com",
        "subject": "API Issue",
        "body": "Need help with API",
        "received_at": "2026-06-10T12:00:00",
        "thread_id": "thread-100",
    })()
    extracted = {
        "company_name": "Acme Corp",
        "contact": "Alex",
        "requirement": "API Issue",
        "product": "Acme API Gateway",
        "priority": "high",
        "email_type": "Technical Issue",
    }
    db.save("email-100", mock_email, extracted, "Solution text", "Draft text")

    excel_path = str(tmp_path / "exported_tracking.xlsx")
    manager = ExcelManager(excel_path)
    out = manager.export_from_db(db)

    assert os.path.exists(out)
    assert out == excel_path


def test_export_to_csv_creates_valid_csv(tmp_path):
    db_path = str(tmp_path / "test_csv.db")
    db = DatabaseManager(db_path)
    db.init()

    mock_email = type("MockEmail", (), {
        "sender": "billing@corp.com",
        "subject": "Invoice Question",
        "body": "Invoice please",
        "received_at": "2026-06-10T12:00:00",
        "thread_id": "thread-101",
    })()
    extracted = {
        "company_name": "Corp",
        "contact": "Bob",
        "requirement": "Invoice",
        "product": "Billing",
        "priority": "medium",
        "email_type": "Billing",
    }
    db.save("email-101", mock_email, extracted, "Solution", "Draft")

    csv_path = str(tmp_path / "exported.csv")
    manager = ExcelManager()
    out = manager.export_to_csv(db, output_path=csv_path)

    assert os.path.exists(out)
    with open(out, "r", encoding="utf-8") as f:
        content = f.read()
        assert "email-101" in content
        assert "billing@corp.com" or "Invoice" in content


def test_export_locked_file_avoids_crash(tmp_path):
    db_path = str(tmp_path / "test_locked.db")
    db = DatabaseManager(db_path)
    db.init()

    excel_path = str(tmp_path / "locked.xlsx")
    manager = ExcelManager(excel_path)

    # Mock openpyxl.Workbook.save to simulate Windows permission error on locked file
    original_save = None
    with patch("openpyxl.Workbook.save") as mock_save:
        # First call raises PermissionError (locked by Excel), second call succeeds (timestamped snapshot)
        mock_save.side_effect = [PermissionError("Locked by Excel"), None]
        out_path = manager.export_from_db(db, output_path=excel_path)
        assert out_path != excel_path
        assert "locked_" in out_path

