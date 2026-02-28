"""
Axis Bank credit card statement parser.

Handles Axis statement layout: DATE TRANSACTION DETAILS MERCHANT CATEGORY
AMOUNT (Rs.) Dr/Cr with optional CASHBACK EARNED (amount Cr) at end.
Example: 26/01/2026 FLIPKART PAYMENTS,BANGALORE MISC STORE 1,526.00 Dr 76.00 Cr
"""

from __future__ import annotations

import re
import logging
from pathlib import Path
from typing import Any, Optional

from .base_parser import BaseParser, ParsedTransaction
from .bank_registry import register_parser

logger = logging.getLogger(__name__)


class AxisParser(BaseParser):
    """Parser for Axis Bank credit card statement PDFs."""

    bank_code = "AXIS"
    display_name = "Axis Bank"

    # Axis format: DATE DESC AMOUNT Dr|Cr [optional: CASHBACK amount Cr]
    # e.g. 26/01/2026 FLIPKART PAYMENTS,BANGALORE MISC STORE 1,526.00 Dr 76.00 Cr
    DATE_PART = r"\d{1,2}/\d{1,2}/\d{2,4}"
    AMOUNT_PART = r"[\d,]+\.\d{2}"
    TRANSACTION_PATTERN = re.compile(
        rf"^({DATE_PART})\s+(.+?)\s+({AMOUNT_PART})\s+(Dr|Cr)(?:\s+{AMOUNT_PART}\s+Cr)?\s*$",
        re.IGNORECASE,
    )

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        super().__init__(config)
        self._transaction_pattern = self.TRANSACTION_PATTERN

    def can_parse(self, text: str, filepath: Optional[Path] = None) -> bool:
        """Detect Axis by keywords in first 2000 chars."""
        sample = (text or "")[:2000].lower()
        keywords = ["axis bank", "axis card"]
        return any(kw in sample for kw in keywords)

    def get_statement_month(self, text: str) -> str:
        """Try to find statement period from Axis statement."""
        patterns = [
            r"statement\s+period[:\s]+(\d{1,2}[-/]\w{3}[-/]\d{2,4})\s+to\s+(\d{1,2}[-/]\w{3}[-/]\d{2,4})",
            r"billing\s+period[:\s]+(\d{1,2}[-/]\w{3}[-/]\d{2,4})",
            r"(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})",
            r"(\w{3}\s+\d{4})",
        ]
        for pat in patterns:
            match = re.search(pat, text or "", re.IGNORECASE)
            if match:
                return match.group(1).strip() if match.lastindex else match.group(0).strip()
        return ""

    def _extract_transaction_lines(self, lines: list[str]) -> list[str]:
        """Skip header lines; keep only lines matching Axis transaction pattern."""
        out: list[str] = []
        skip_headers = {
            "date", "transaction details", "merchant category", "amount (rs.)",
            "cashback earned", "card no:",
        }
        for line in lines:
            lower = line.lower().strip()
            if len(lower) < 10:
                continue
            if any(lower.startswith(h) for h in skip_headers):
                continue
            if self._transaction_pattern.search(line):
                out.append(line)
        return out


register_parser(AxisParser.bank_code, AxisParser)
