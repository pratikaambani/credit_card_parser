"""
HDFC Bank credit card statement parser.

Handles common HDFC statement layouts: transaction table with
Date, Description, Amount (Cr/Dr). Supports configurable regex override.
"""

from __future__ import annotations

import re
import logging
from pathlib import Path
from typing import Any, Optional

from .base_parser import BaseParser, ParsedTransaction
from .bank_registry import register_parser

logger = logging.getLogger(__name__)


class HDFCParser(BaseParser):
    """Parser for HDFC Bank credit card statement PDFs."""

    bank_code = "HDFC"
    display_name = "HDFC Bank"

    # Common HDFC patterns: DD-MM-YYYY or DD/MM/YY, description, amount with Cr/Dr
    DEFAULT_DATE = r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    DEFAULT_AMOUNT = r"[\d,]+\.?\d{2}"
    DEFAULT_PATTERN = (
        rf"^({DEFAULT_DATE})\s+(.+?)\s+({DEFAULT_AMOUNT})\s*(Cr|Dr)?\s*$"
    )
    # Domestic format: "15/01/2026| 00:00 10% Swiggy Cashback + C 135.70 l" or "24/01/2026| 15:20 PYU*Swiggy Food C 213.00"
    ALT_PATTERN = re.compile(
        rf"^({DEFAULT_DATE})(?:\s*\|\s*\d{{1,2}}:\d{{2}})?\s+(.+?)\s+(\+)?\s*(?:C(?:r)?\s*)?({DEFAULT_AMOUNT})\s*(l|Cr|Dr)?\s*$",
        re.IGNORECASE,
    )

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        super().__init__(config)
        pattern = self.config.get("transaction_pattern") or self.DEFAULT_PATTERN
        self._transaction_pattern = re.compile(pattern, re.IGNORECASE)

    def can_parse(self, text: str, filepath: Optional[Path] = None) -> bool:
        """Detect HDFC by keywords in first 2000 chars."""
        sample = (text or "")[:2000].lower()
        keywords = ["hdfc bank", "hdfc credit", "regalia", "diners", "hdfc card"]
        return any(kw in sample for kw in keywords)

    def get_statement_month(self, text: str) -> str:
        """Try to find statement period from header (e.g. 'Statement Period: 01-Dec-2024 to 31-Dec-2024')."""
        patterns = [
            r"statement\s+period[:\s]+(\d{1,2}[-/]\w{3}[-/]\d{2,4})\s+to\s+(\d{1,2}[-/]\w{3}[-/]\d{2,4})",
            r"billing\s+period[:\s]+(\d{1,2}[-/]\w{3}[-/]\d{2,4})",
            r"(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})",
            r"(\w{3}\s+\d{4})",  # Mon YYYY
        ]
        for pat in patterns:
            match = re.search(pat, text or "", re.IGNORECASE)
            if match:
                return match.group(1).strip() if match.lastindex else match.group(0).strip()
        return ""

    def _extract_transaction_lines(self, lines: list[str]) -> list[str]:
        """Skip header lines and take only lines matching transaction pattern."""
        out: list[str] = []
        skip_headers = {"date", "description", "amount", "particulars", "transaction"}
        for line in lines:
            lower = line.lower().strip()
            if len(lower) < 15:
                continue
            if any(lower.startswith(h) for h in skip_headers) and "cr" not in lower and "dr" not in lower:
                continue
            if self._transaction_pattern.search(line) or self.ALT_PATTERN.search(line):
                out.append(line)
        return out

    def _parse_single_line(
        self,
        line: str,
        card_name: str,
        statement_month: str,
    ) -> Optional[ParsedTransaction]:
        """Try domestic 'DATE| TIME DESC + C AMT l' format first, then default pattern."""
        alt_match = self.ALT_PATTERN.match(line.strip())
        if alt_match:
            return self._alt_match_to_transaction(alt_match, line, card_name, statement_month)
        return super()._parse_single_line(line, card_name, statement_month)

    def _alt_match_to_transaction(
        self,
        match: re.Match[str],
        raw_line: str,
        card_name: str,
        statement_month: str,
    ) -> Optional[ParsedTransaction]:
        """Convert 5-group alt format match to ParsedTransaction. Groups: date, desc, plus, amount, l/Cr/Dr."""
        try:
            date_str = match.group(1).strip()
            description = match.group(2).strip()
            plus = (match.group(3) or "").strip()
            amount_str = match.group(4).replace(",", "").strip()
            suffix = (match.group(5) or "").strip().upper()
        except (IndexError, AttributeError) as e:
            logger.debug("Alt regex group mismatch for line: %s (%s)", raw_line[:80], e)
            return None
        amount = self._normalize_amount(amount_str, "CR" if plus or suffix == "CR" else "DR", raw_line)
        if amount is None:
            return None
        debit_credit = "Credit" if (plus == "+" or suffix == "CR" or amount < 0) else "Debit"
        return ParsedTransaction(
            transaction_date=date_str,
            description=description,
            amount=abs(amount),
            debit_credit=debit_credit,
            raw_line=raw_line,
            card_name=card_name,
            statement_month=statement_month,
            reference="",
        )


# Register so get_parser_for_text can resolve HDFC
register_parser(HDFCParser.bank_code, HDFCParser)
