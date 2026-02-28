"""
Export parsed transactions to Excel with multiple sheets:
All Transactions, Monthly Summary, Category Summary.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from parser.base_parser import ParsedTransaction

logger = logging.getLogger(__name__)

SHEET_ALL = "All Transactions"
SHEET_MONTHLY = "Monthly Summary"
SHEET_CATEGORY = "Category Summary"


class ExcelWriter:
    """Write transaction data and summaries to a single Excel file."""

    def __init__(
        self,
        output_path: Path,
        high_value_threshold: Optional[float] = None,
    ) -> None:
        self.output_path = Path(output_path)
        self.high_value_threshold = high_value_threshold

    def write(
        self,
        transactions: list[ParsedTransaction],
        include_insights: bool = True,
        append: bool = False,
    ) -> None:
        """
        Write all sheets: All Transactions, Monthly Summary, Category Summary.
        If append=True and output file exists, new transactions are appended to
        existing data (existing + new), then summaries are recomputed.
        """
        df_new = self._transactions_to_dataframe(transactions) if transactions else pd.DataFrame()
        if append and self.output_path.is_file():
            df = self._load_and_append(df_new)
            if df_new.empty:
                logger.info("No new transactions; existing file unchanged.")
                return
        else:
            df = df_new
        if df.empty:
            logger.warning("No transactions to write.")
            self._write_empty_workbook()
            return
        if include_insights and self.high_value_threshold is not None:
            df["High Value"] = df["Amount"] >= self.high_value_threshold
        monthly = self._build_monthly_summary(df)
        category = self._build_category_summary(df)
        with pd.ExcelWriter(self.output_path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name=SHEET_ALL, index=False)
            monthly.to_excel(writer, sheet_name=SHEET_MONTHLY, index=False)
            category.to_excel(writer, sheet_name=SHEET_CATEGORY, index=False)
        logger.info("Wrote Excel to %s", self.output_path)

    def _load_and_append(self, df_new: pd.DataFrame) -> pd.DataFrame:
        """Load existing All Transactions sheet and append df_new; return combined DataFrame."""
        required = [
            "Card Name", "Statement Month", "Transaction Date", "Description",
            "Amount", "Debit/Credit", "Category", "Raw Line", "Reference",
        ]
        try:
            existing = pd.read_excel(self.output_path, sheet_name=SHEET_ALL)
        except Exception as e:
            logger.warning("Could not read existing Excel for append: %s. Overwriting.", e)
            return df_new
        if existing.empty:
            return df_new
        for col in required:
            if col not in existing.columns:
                existing[col] = ""
        existing = existing.drop(columns=["High Value"], errors="ignore")
        existing = existing[required]
        if df_new.empty:
            return existing
        for col in required:
            if col not in df_new.columns:
                df_new[col] = ""
        df_new = df_new[required]
        return pd.concat([existing, df_new], ignore_index=True)

    def _transactions_to_dataframe(
        self,
        transactions: list[ParsedTransaction],
    ) -> pd.DataFrame:
        """Convert list of ParsedTransaction to DataFrame with required columns."""
        rows = [t.to_row() for t in transactions]
        df = pd.DataFrame(rows)
        required = [
            "Card Name",
            "Statement Month",
            "Transaction Date",
            "Description",
            "Amount",
            "Debit/Credit",
            "Category",
            "Raw Line",
            "Reference",
        ]
        for col in required:
            if col not in df.columns:
                df[col] = ""
        return df

    def _build_monthly_summary(self, df: pd.DataFrame) -> pd.DataFrame:
        """Aggregate by Statement Month: count, total debits, credits, net."""
        if "Statement Month" not in df.columns:
            return pd.DataFrame()
        by_month = df.groupby("Statement Month", as_index=False).agg(
            Transaction_Count=("Amount", "count"),
            Card_Name=("Card Name", "first"),
        )
        debits = (
            df[df["Debit/Credit"] == "Debit"]
            .groupby("Statement Month", as_index=False)["Amount"]
            .sum()
            .rename(columns={"Amount": "Total_Debits"})
        )
        credits = (
            df[df["Debit/Credit"] == "Credit"]
            .groupby("Statement Month", as_index=False)["Amount"]
            .sum()
            .rename(columns={"Amount": "Total_Credits"})
        )
        by_month = by_month.merge(debits, on="Statement Month", how="left")
        by_month = by_month.merge(credits, on="Statement Month", how="left")
        by_month["Total_Debits"] = by_month["Total_Debits"].fillna(0)
        by_month["Total_Credits"] = by_month["Total_Credits"].fillna(0)
        by_month["Net"] = by_month["Total_Credits"] - by_month["Total_Debits"]
        return by_month

    def _build_category_summary(self, df: pd.DataFrame) -> pd.DataFrame:
        """Aggregate by Category: count and total amount (debits)."""
        if "Category" not in df.columns or "Amount" not in df.columns:
            return pd.DataFrame()
        debits = df[df["Debit/Credit"] == "Debit"]
        by_cat = debits.groupby("Category", as_index=False).agg(
            Transaction_Count=("Amount", "count"),
            Total_Amount=("Amount", "sum"),
        )
        return by_cat.sort_values("Total_Amount", ascending=False)

    def _write_empty_workbook(self) -> None:
        """Write workbook with empty sheets."""
        with pd.ExcelWriter(self.output_path, engine="openpyxl") as writer:
            pd.DataFrame().to_excel(writer, sheet_name=SHEET_ALL, index=False)
            pd.DataFrame().to_excel(writer, sheet_name=SHEET_MONTHLY, index=False)
            pd.DataFrame().to_excel(writer, sheet_name=SHEET_CATEGORY, index=False)
        logger.info("Wrote empty Excel to %s", self.output_path)
