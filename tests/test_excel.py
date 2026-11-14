"""
Unit tests for the Excel manager.
"""

import os
import pytest

from src.excel.excel_manager import ExcelManager, HEADERS


class MockEmail:
    def __init__(self):
        self.id = "email-test-001"
        self.sender = "test@example.com"
        self.subject = "Test subject"
        self.body = "Test body"


class TestExcelManager:
    @pytest.fixture
    def excel_path(self, tmp_path):
        return str(tmp_path / "test_tracking.xlsx")

    def test_creates_workbook_with_headers(self, excel_path):
        manager = ExcelManager(excel_path)
        manager.init_workbook()

        assert os.path.exists(excel_path)

        from openpyxl import load_workbook
        wb = load_workbook(excel_path)
        ws = wb["Email Tracking"]

        # Check all headers are present in row 1
        header_row = [ws.cell(row=1, column=i).value for i in range(1, len(HEADERS) + 1)]
        assert header_row == HEADERS

    def test_append_row(self, excel_path):
        manager = ExcelManager(excel_path)
        manager.init_workbook()

        email = MockEmail()
        extracted = {
            "company_name": "Test Corp",
            "contact": "Alice",
            "requirement": "Need API Gateway assistance",
            "product": "Acme API Gateway",
            "priority": "high",
        }
        solution = "Configure the API Gateway tokens via the admin dashboard."

        row_num = manager.append_row(email, extracted, solution, response_draft="Draft response.")
        assert row_num == 2  # row 1 is header

        from openpyxl import load_workbook
        wb = load_workbook(excel_path)
        ws = wb["Acme API Gateway"]

        assert ws.cell(row=2, column=1).value == "email-test-001"  # Email ID
        assert ws.cell(row=2, column=2).value == "Test Corp"         # Company Name
        assert ws.cell(row=2, column=3).value == "Alice"             # Contact

    def test_append_multiple_rows(self, excel_path):
        manager = ExcelManager(excel_path)
        manager.init_workbook()

        email = MockEmail()
        # Without product specified, it appends to DEFAULT_SHEET ("Email Tracking")
        extracted = {"company_name": "A", "contact": "B", "requirement": "C", "product": "", "priority": "low"}

        manager.append_row(email, extracted, "solution 1")
        manager.append_row(email, extracted, "solution 2")

        from openpyxl import load_workbook
        wb = load_workbook(excel_path)
        ws = wb["Email Tracking"]

        assert ws.max_row == 3  # 1 header + 2 data rows

    def test_init_workbook_idempotent(self, excel_path):
        """Calling init_workbook twice should not raise or duplicate headers."""
        manager = ExcelManager(excel_path)
        manager.init_workbook()
        manager.init_workbook()

        from openpyxl import load_workbook
        wb = load_workbook(excel_path)
        ws = wb["Email Tracking"]
        assert ws.max_row == 1  # only header row
