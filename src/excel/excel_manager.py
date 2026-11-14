"""
Excel manager for the AI Support Email Analysis System (MVP).

Creates and updates data/tracking.xlsx with one row per processed email.

Columns:
  Email ID | Company Name | Contact Person | Requirement | Product |
  Recommended Solution | Generated Response | Timestamp
"""

import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.utils.logger import get_logger
from src.utils.exceptions import ExcelError

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Column definitions matching the target spec
# ---------------------------------------------------------------------------
HEADERS = [
    "Email ID",
    "Company Name",
    "Contact Person",
    "Requirement",
    "Product",
    "Recommended Solution",
    "Generated Response",
    "Timestamp",
]

COLUMN_WIDTHS = {
    1: 22,   # Email ID
    2: 24,   # Company Name
    3: 22,   # Contact Person
    4: 45,   # Requirement
    5: 22,   # Product
    6: 55,   # Recommended Solution
    7: 55,   # Generated Response
    8: 22,   # Timestamp
}

HEADER_FILL = PatternFill(start_color="2E4057", end_color="2E4057", fill_type="solid")
HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)

ROW_FILL_EVEN = PatternFill(start_color="EAF0FB", end_color="EAF0FB", fill_type="solid")
ROW_FILL_ODD  = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
CELL_ALIGN    = Alignment(vertical="top", wrap_text=True)


class ExcelManager:
    """Manages the tracking Excel workbook.

    Args:
        excel_path: Path to tracking.xlsx (will be created if absent).
    """

    DEFAULT_SHEET = "Email Tracking"

    def __init__(self, excel_path: str = "data/tracking.xlsx") -> None:
        self._path = Path(excel_path)
        self._lock = threading.Lock()
        logger.info("ExcelManager initialised: %s", self._path)

    def init_workbook(self) -> None:
        """Create the workbook with styled headers if it does not exist."""
        with self._lock:
            if self._path.exists():
                # Validate that the default sheet exists if no other sheets exist
                wb = load_workbook(str(self._path))
                if len(wb.sheetnames) == 0:
                    ws = wb.create_sheet(self.DEFAULT_SHEET)
                    self._write_headers(ws)
                    wb.save(str(self._path))
                    logger.info("Added default sheet to workbook")
                return

            os.makedirs(self._path.parent, exist_ok=True)
            wb = Workbook()
            # Remove default sheet
            if "Sheet" in wb.sheetnames:
                del wb["Sheet"]
            ws = wb.create_sheet(self.DEFAULT_SHEET)
            self._write_headers(ws)
            wb.save(str(self._path))
            logger.info("Created tracking workbook: %s", self._path)

    def append_row(
        self,
        email: Any,
        extracted: Dict[str, str],
        solution: str,
        response_draft: str = "",
    ) -> int:
        """Append one row to the tracking sheet.

        Args:
            email: Processed Email object (has id, sender, subject, body attrs).
            extracted: Dict from OllamaClient.extract_requirement().
            solution: Generated solution text.
            response_draft: Generated response email text (optional).

        Returns:
            The row number that was written.

        Raises:
            ExcelError: If writing fails.
        """
        with self._lock:
            try:
                wb = load_workbook(str(self._path))
                
                # Determine sheet name based on product
                product_name = extracted.get("product", "").strip()
                target_sheet = product_name if product_name else self.DEFAULT_SHEET
                
                # Truncate sheet name to 31 chars (Excel limit) and clean invalid chars
                target_sheet = "".join(c for c in target_sheet if c not in r'[]:*?/\'')[:31]
                
                if target_sheet not in wb.sheetnames:
                    ws = wb.create_sheet(target_sheet)
                    self._write_headers(ws)
                    logger.info("Created new Excel category tab: %s", target_sheet)
                else:
                    ws = wb[target_sheet]

                row_num = ws.max_row + 1

                row_data = [
                    getattr(email, "id", ""),
                    extracted.get("company_name", ""),
                    extracted.get("contact", ""),
                    extracted.get("requirement", ""),
                    extracted.get("product", ""),
                    solution,
                    response_draft,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ]

                fill = ROW_FILL_EVEN if row_num % 2 == 0 else ROW_FILL_ODD

                for col_idx, value in enumerate(row_data, 1):
                    cell = ws.cell(row=row_num, column=col_idx, value=value)
                    cell.fill = fill
                    cell.alignment = CELL_ALIGN
                    cell.font = Font(name="Calibri", size=10)

                wb.save(str(self._path))
                logger.info("Appended row %d for email_id=%s", row_num, getattr(email, "id", "?"))
                return row_num

            except ExcelError:
                raise
            except Exception as exc:
                raise ExcelError(f"Failed to append Excel row: {exc}") from exc

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _write_headers(self, ws) -> None:
        """Write styled column headers to row 1."""
        for col_idx, header in enumerate(HEADERS, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = HEADER_ALIGN

        for col_idx, width in COLUMN_WIDTHS.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}1"
        ws.freeze_panes = "A2"
        ws.row_dimensions[1].height = 30
