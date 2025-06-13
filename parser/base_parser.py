"""
Base parser for credit card statement PDFs.

All bank-specific parsers inherit from BaseParser and implement
detection and line parsing using configurable regex patterns.
"""

from __future__ import annotations

import re
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class ParsedTransaction:
    """Single normalized transaction record."""

    transaction_date: str
    description: str
    amount: float
    debit_credit: str  # "Debit" or "Credit"
    raw_line: str
    card_name: str = ""
    statement_month: str = ""
    category: str = ""
    reference: str = ""  # Additional info: ref no, merchant, etc.

    def to_row(self) -> dict[str, Any]:
        """Export as dict for DataFrame/Excel."""
        return {
            "Card Name": self.card_name,
            "Statement Month": self.statement_month,
            "Transaction Date": self.transaction_date,
            "Description": self.description,
            "Amount": self.amount,
            "Debit/Credit": self.debit_credit,
            "Category": self.category,
            "Raw Line": self.raw_line,
            "Reference": self.reference,
        }


class BaseParser(ABC):
    """
    Abstract base for bank statement parsers.

    Subclasses must:
    - Set bank_code and display_name
    - Implement can_parse(text) to detect if this parser applies
    - Implement parse_lines() to turn text lines into ParsedTransaction list
    """

    bank_code: str = ""
    display_name: str = ""

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        self.config = config or {}
        self._transaction_pattern = self._compile_transaction_pattern()
        self._amount_pattern = re.compile(
            self.config.get("amount_pattern", r"[-]?[\d,]+(?:\.\d{2})?")
        )

    def _compile_transaction_pattern(self) -> Optional[re.Pattern[str]]:
        """Compile transaction line regex from config."""
        pattern = self.config.get("transaction_pattern") or self.config.get(
            "default_transaction_pattern"
        )
        if not pattern:
            return None
        cleaned = " ".join(str(pattern).strip().split())
        try:
            return re.compile(cleaned, re.IGNORECASE)
        except re.error as e:
            logger.warning("Invalid transaction regex for %s: %s", self.bank_code, e)
            return None

    @abstractmethod
    def can_parse(self, text: str, filepath: Optional[Path] = None) -> bool:
        """
        Return True if this parser should handle the given statement text.
        Use keywords or structure unique to this bank.
        """
        pass

    @abstractmethod
    def get_statement_month(self, text: str) -> str:
        """Extract statement period/month from full text (e.g. 'Jan 2024')."""
        pass

    def parse_lines(
        self,
        lines: list[str],
        card_name: str = "",
        statement_month: str = "",
    ) -> list[ParsedTransaction]:
        """
        Parse lines of text into list of ParsedTransaction.
        Default implementation uses configurable regex; override for custom logic.
        """
        transactions: list[ParsedTransaction] = []
        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            txn = self._parse_single_line(line, card_name, statement_month)
            if txn:
                transactions.append(txn)
        return transactions

    def _parse_single_line(
        self,
        line: str,
        card_name: str,
        statement_month: str,
    ) -> Optional[ParsedTransaction]:
        """Parse one line into a ParsedTransaction or None if not a transaction line."""
        if not self._transaction_pattern:
            return self._parse_single_line_fallback(line, card_name, statement_month)
        match = self._transaction_pattern.search(line)
        if not match:
            return None
        return self._match_to_transaction(match, line, card_name, statement_month)

    def _match_to_transaction(
        self,
        match: re.Match[str],
        raw_line: str,
        card_name: str,
        statement_month: str,
    ) -> Optional[ParsedTransaction]:
        """Convert regex match to ParsedTransaction. Override if group indices differ."""
        try:
            date_str = match.group(1).strip()
            description = match.group(2).strip()
            amount_str = match.group(3).replace(",", "").strip()
            cr_dr = (match.group(4) or "").strip().upper()
        except (IndexError, AttributeError) as e:
            logger.debug("Regex group mismatch for line: %s (%s)", raw_line[:80], e)
            return None
        amount = self._normalize_amount(amount_str, cr_dr, raw_line)
        if amount is None:
            return None
        debit_credit = "Credit" if (cr_dr == "CR" or amount < 0) else "Debit"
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

    def _parse_single_line_fallback(
        self,
        line: str,
        card_name: str,
        statement_month: str,
    ) -> Optional[ParsedTransaction]:
        """Override in subclass when no regex is used or for custom parsing."""
        return None

    def _normalize_amount(
        self,
        amount_str: str,
        cr_dr: str,
        raw_line: str,
    ) -> Optional[float]:
        """Parse amount string to float; handle commas and Cr/Dr."""
        amount_str = amount_str.replace(",", "").strip()
        if not amount_str:
            return None
        sign = -1 if cr_dr == "CR" else 1
        if amount_str.startswith("(") and amount_str.endswith(")"):
            amount_str = amount_str[1:-1].strip()
            sign = -1
        try:
            value = float(amount_str)
            return value * sign
        except ValueError:
            logger.debug("Could not parse amount '%s' in: %s", amount_str, raw_line[:80])
            return None

    def parse_full_text(
        self,
        text: str,
        filepath: Optional[Path] = None,
    ) -> tuple[str, str, list[ParsedTransaction]]:
        """
        Parse full statement text. Returns (card_name, statement_month, transactions).
        """
        card_name = self.display_name or self.bank_code
        statement_month = self.get_statement_month(text)
        lines = self._text_to_lines(text)
        transaction_lines = self._extract_transaction_lines(lines)
        transactions = self.parse_lines(
            transaction_lines,
            card_name=card_name,
            statement_month=statement_month,
        )
        return card_name, statement_month, transactions

    def _text_to_lines(self, text: str) -> list[str]:
        """Split text into lines, normalizing whitespace."""
        return [ln.strip() for ln in text.splitlines() if ln.strip()]

    def _extract_transaction_lines(self, lines: list[str]) -> list[str]:
        """
        Filter to only lines that look like transaction rows.
        Override to skip headers, footers, or merge multiline descriptions.
        """
        return [
            ln
            for ln in lines
            if self._looks_like_transaction_line(ln)
        ]

    def _looks_like_transaction_line(self, line: str) -> bool:
        """Heuristic: line contains a date-like part and amount-like part."""
        if len(line) < 10:
            return False
        if self._transaction_pattern and self._transaction_pattern.search(line):
            return True
        # Fallback: has digit groups that could be date and amount
        if re.search(r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}", line) and re.search(
            r"[\d,]+\.?\d*", line
        ):
            return True
        return False
