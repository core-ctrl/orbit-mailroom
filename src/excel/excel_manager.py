"""
Excel & CSV On-Demand Export & Migration Manager for Open Support Desk.

Handles exporting SQLite tickets to styled Excel sheets on-demand without locking
the active processing pipeline. Also provides one-time migration of existing
tracking.xlsx files into SQLite.
"""

from __future__ import annotations
import os
import csv
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.utils.logger import get_logger
from src.utils.exceptions import ExcelError

logger = get_logger(__name__)

HEADERS = [
    "Email ID",
    "Thread ID",
    "Company Name",
    "Contact Person",
    "Requirement",
    "Product",
    "Category",
    "Status",
    "Recommended Solution",
    "Generated Response",
    "Timestamp",
]

COLUMN_WIDTHS = {
    1: 20,   # Email ID
    2: 20,   # Thread ID
    3: 24,   # Company Name
    4: 22,   # Contact Person
    5: 45,   # Requirement
    6: 22,   # Product
    7: 18,   # Category
    8: 16,   # Status
    9: 50,   # Recommended Solution
    10: 50,  # Generated Response
    11: 22,  # Timestamp
}

HEADER_FILL = PatternFill(start_color="2E4057", end_color="2E4057", fill_type="solid")
HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)

ROW_FILL_EVEN = PatternFill(start_color="EAF0FB", end_color="EAF0FB", fill_type="solid")
ROW_FILL_ODD  = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
CELL_ALIGN    = Alignment(vertical="top", wrap_text=True)


class ExcelManager:
    """Manages on-demand spreadsheet exports and one-time migrations."""

    DEFAULT_SHEET = "Email Tracking"

    def __init__(self, excel_path: str = "data/tracking.xlsx") -> None:
        self._path = Path(excel_path)
        self._lock = threading.RLock()

    def export_from_db(self, db: Any, output_path: Optional[str] = None) -> str:
        """Export all tickets from SQLite into a styled Excel workbook with category tabs.

        If the target file is locked by Windows (e.g., opened in Excel), generates
        a timestamped snapshot file instead of crashing.

        Returns:
            The path of the created Excel export file.
        """
        with self._lock:
            tickets = db.get_all_tickets()
            
            # Determine target path
            target_path = Path(output_path) if output_path else self._path
            target_path.parent.mkdir(parents=True, exist_ok=True)

            wb = Workbook()
            if "Sheet" in wb.sheetnames:
                del wb["Sheet"]

            if not tickets:
                ws = wb.create_sheet(self.DEFAULT_SHEET)
                self._write_headers(ws)
            else:
                # Group tickets by product tab
                grouped: Dict[str, List[Dict[str, Any]]] = {}
                for t in tickets:
                    prod = (t.get("product") or "").strip()
                    sheet_name = "".join(c for c in prod if c not in r'[]:*?/\'')[:31] if prod else self.DEFAULT_SHEET
                    grouped.setdefault(sheet_name, []).append(t)

                for sheet_name, sheet_tickets in grouped.items():
                    ws = wb.create_sheet(sheet_name)
                    self._write_headers(ws)
                    
                    for row_idx, t in enumerate(sheet_tickets, start=2):
                        row_data = [
                            t.get("email_id", ""),
                            t.get("thread_id", ""),
                            t.get("company_name", ""),
                            t.get("contact", ""),
                            t.get("requirement", ""),
                            t.get("product", ""),
                            t.get("email_type", ""),
                            t.get("status", "NEEDS_REVIEW"),
                            t.get("solution", ""),
                            t.get("response_draft", ""),
                            t.get("processed_at", ""),
                        ]
                        fill = ROW_FILL_EVEN if row_idx % 2 == 0 else ROW_FILL_ODD
                        for col_idx, val in enumerate(row_data, 1):
                            cell = ws.cell(row=row_idx, column=col_idx, value=val)
                            cell.fill = fill
                            cell.alignment = CELL_ALIGN
                            cell.font = Font(name="Calibri", size=10)

            # Save with lock collision avoidance
            final_path = target_path
            try:
                wb.save(str(final_path))
            except PermissionError:
                # File is currently open in Microsoft Excel! Save to a timestamped snapshot
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                final_path = target_path.parent / f"{target_path.stem}_{timestamp}.xlsx"
                wb.save(str(final_path))
                logger.warning(
                    "Primary Excel file %s was locked by another process. Saved snapshot to: %s",
                    target_path, final_path,
                )

            logger.info("Successfully exported %d tickets to: %s", len(tickets), final_path)
            return str(final_path)

    def export_to_csv(self, db: Any, output_path: Optional[str] = None) -> str:
        """Export tickets from SQLite to a CSV file."""
        tickets = db.get_all_tickets()
        target = Path(output_path) if output_path else Path("data/exports/tickets_export.csv")
        target.parent.mkdir(parents=True, exist_ok=True)

        with open(target, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(HEADERS)
            for t in tickets:
                writer.writerow([
                    t.get("email_id", ""),
                    t.get("thread_id", ""),
                    t.get("company_name", ""),
                    t.get("contact", ""),
                    t.get("requirement", ""),
                    t.get("product", ""),
                    t.get("email_type", ""),
                    t.get("status", "NEEDS_REVIEW"),
                    t.get("solution", ""),
                    t.get("response_draft", ""),
                    t.get("processed_at", ""),
                ])

        logger.info("Exported CSV to: %s", target)
        return str(target)

    def migrate_existing_excel(self, excel_path: str, db: Any) -> int:
        """One-time migration: Import tickets from an existing tracking.xlsx into SQLite."""
        p = Path(excel_path)
        if not p.exists():
            return 0

        imported = 0
        try:
            wb = load_workbook(str(p), data_only=True)
            for sheetname in wb.sheetnames:
                ws = wb[sheetname]
                if ws.max_row <= 1:
                    continue

                for r in range(2, ws.max_row + 1):
                    email_id = ws.cell(row=r, column=1).value
                    if not email_id:
                        continue
                    email_id_str = str(email_id).strip()

                    # Check if already present in DB
                    if db.get(email_id_str):
                        continue

                    company = str(ws.cell(row=r, column=2).value or "")
                    contact = str(ws.cell(row=r, column=3).value or "")
                    requirement = str(ws.cell(row=r, column=4).value or "")
                    product = str(ws.cell(row=r, column=5).value or sheetname)
                    solution = str(ws.cell(row=r, column=6).value or "")
                    draft = str(ws.cell(row=r, column=7).value or "")
                    ts = str(ws.cell(row=r, column=8).value or datetime.now().isoformat())

                    extracted = {
                        "company_name": company,
                        "contact": contact,
                        "requirement": requirement,
                        "product": product,
                        "priority": "medium",
                        "email_type": "Imported",
                    }
                    dummy_email = type("MockEmail", (), {
                        "sender": contact or "imported@example.com",
                        "subject": requirement[:50] or "Imported Ticket",
                        "body": requirement,
                        "received_at": ts,
                    })()

                    db.save(
                        email_id=email_id_str,
                        email=dummy_email,
                        extracted=extracted,
                        solution=solution,
                        response_draft=draft,
                        status="APPROVED",
                        citations="Imported from Excel",
                    )
                    imported += 1

            logger.info("Migrated %d legacy rows from %s into SQLite.", imported, p)
            return imported
        except Exception as exc:
            logger.warning("Migration from %s failed: %s", p, exc)
            return imported

    def init_workbook(self) -> None:
        """Create the workbook with styled headers if it does not exist (for tests/backward-compatibility)."""
        with self._lock:
            if self._path.exists():
                return
            self._path.parent.mkdir(parents=True, exist_ok=True)
            wb = Workbook()
            if "Sheet" in wb.sheetnames:
                del wb["Sheet"]
            ws = wb.create_sheet(self.DEFAULT_SHEET)
            self._write_headers(ws)
            wb.save(str(self._path))

    def append_row(
        self,
        email: Any,
        extracted: Dict[str, str],
        solution: str,
        response_draft: str = "",
    ) -> int:
        """Append one row (kept for backward compatibility and tests)."""
        with self._lock:
            try:
                self.init_workbook()
                wb = load_workbook(str(self._path))
                product_name = extracted.get("product", "").strip()
                target_sheet = product_name if product_name else self.DEFAULT_SHEET
                target_sheet = "".join(c for c in target_sheet if c not in r'[]:*?/\'')[:31]

                if target_sheet not in wb.sheetnames:
                    ws = wb.create_sheet(target_sheet)
                    self._write_headers(ws)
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
                return row_num
            except Exception as exc:
                raise ExcelError(f"Failed to append row: {exc}") from exc

    def _write_headers(self, ws) -> None:
        """Write styled column headers to row 1."""
        for col_idx, header in enumerate(HEADERS, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = HEADER_ALIGN
        for col_idx, width in COLUMN_WIDTHS.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = width
