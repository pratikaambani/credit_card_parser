"""
SBI (State Bank of India) credit card statement parser.

Handles SBI Card statement layout: date, particulars/description, amount with Cr/Dr.
Uses standard pattern: DD/MM/YYYY or DD-MM-YYYY, description, amount, Cr|Dr.
"""

from __future__ import annotations

import re
import logging
from pathlib import Path
from typing import Any, Optional

from .base_parser import BaseParser, ParsedTransaction
from .bank_registry import register_parser

logger = logging.getLogger(__name__)


class SBIParser(BaseParser):
    """Parser for SBI credit card statement PDFs."""

    bank_code = "SBI"
    display_name = "State Bank of India"

    DATE_PART = r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    AMOUNT_PART = r"[\d,]+\.?\d{2}"
    TRANSACTION_PATTERN = re.compile(
        rf"^({DATE_PART})\s+(.+?)\s+({AMOUNT_PART})\s*(Cr|Dr)?\s*$",
        re.IGNORECASE,
    )

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        super().__init__(config)
        self._transaction_pattern = self.TRANSACTION_PATTERN

    def can_parse(self, text: str, filepath: Optional[Path] = None) -> bool:
        sample = (text or "")[:2000].lower()
        keywords = ["state bank of india", "sbi card", "sbi credit", "sbi"]
        return any(kw in sample for kw in keywords)

    def get_statement_month(self, text: str) -> str:
        patterns = [
            r"statement\s+period[:\s]+(\d{1,2}[-/]\w{3}[-/]\d{2,4})",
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
        skip_headers = {"date", "description", "particulars", "transaction", "amount"}
        out: list[str] = []
        for line in lines:
            lower = line.lower().strip()
            if len(lower) < 12:
                continue
            if any(lower.startswith(h) for h in skip_headers) and "cr" not in lower and "dr" not in lower:
                continue
            if self._transaction_pattern.search(line):
                out.append(line)
        return out


register_parser(SBIParser.bank_code, SBIParser)
