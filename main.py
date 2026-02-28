"""
Credit card statement PDF parser — entry point.

Usage:
  python main.py --input ./statements --output report.xlsx
  python main.py -i ./statements -o report.xlsx --password "your-pdf-password"
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

# Register bank parsers so registry can resolve them
from parser.hdfc_parser import HDFCParser  # noqa: F401
from parser.axis_parser import AxisParser  # noqa: F401
from parser.base_parser import ParsedTransaction
from parser.bank_registry import get_parser_for_text
from utils.pdf_reader import extract_text_from_pdf
from utils.categorizer import Categorizer
from utils.excel_writer import ExcelWriter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).resolve().parent / "config"
BANKS_CONFIG = CONFIG_DIR / "banks.yaml"
CATEGORIES_CONFIG = CONFIG_DIR / "categories.yaml"


def _load_yaml(path: Path) -> dict:
    """Load YAML file; return empty dict on error."""
    if not path.is_file():
        logger.warning("Config not found: %s", path)
        return {}
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        logger.warning("Could not load %s: %s", path, e)
        return {}


def _bank_keywords_from_config(config: dict) -> dict[str, list[str]]:
    """Build { bank_code: [keywords] } from banks config."""
    out = {}
    for code, data in (config.get("banks") or {}).items():
        if isinstance(data, dict) and "detect_keywords" in data:
            out[code] = list(data["detect_keywords"])
    return out


def _high_value_threshold(config: dict) -> float | None:
    """Get high_value_threshold from categories config."""
    v = config.get("high_value_threshold")
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def collect_pdfs(input_dir: Path) -> list[Path]:
    """Return list of PDF paths under input_dir (non-recursive by default)."""
    if not input_dir.is_dir():
        logger.error("Input is not a directory: %s", input_dir)
        return []
    return sorted(input_dir.glob("*.pdf"))


def process_pdf(
    filepath: Path,
    bank_keywords: dict[str, list[str]],
    categorizer: Categorizer,
    password: str | None = None,
) -> list[ParsedTransaction]:
    """
    Extract text, detect bank, parse, categorize. Returns list of transactions.
    """
    text = extract_text_from_pdf(filepath, password=password)
    if not text:
        logger.warning("No text extracted from %s", filepath)
        return []
    parser = get_parser_for_text(
        text,
        filepath=filepath,
        bank_keywords=bank_keywords,
    )
    if not parser:
        logger.warning("No parser matched for %s", filepath.name)
        return []
    card_name, statement_month, transactions = parser.parse_full_text(
        text,
        filepath=filepath,
    )
    for t in transactions:
        t.category = categorizer.categorize(t.description)
    logger.info(
        "Parsed %s: %s, %s — %d transactions",
        filepath.name,
        card_name,
        statement_month,
        len(transactions),
    )
    return transactions


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Parse credit card statement PDFs and export to Excel.",
    )
    parser.add_argument(
        "--input",
        "-i",
        type=Path,
        default=Path("./statements"),
        help="Folder containing statement PDFs",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=Path("report.xlsx"),
        help="Output Excel file path",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable debug logging",
    )
    parser.add_argument(
        "--password",
        "-p",
        type=str,
        default=None,
        help="Password for password-protected statement PDFs (or set PDF_PASSWORD env var)",
    )
    args = parser.parse_args()
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    password = args.password
    if password is None:
        password = os.environ.get("PDF_PASSWORD")
    input_dir = args.input.resolve()
    output_path = args.output.resolve()
    banks_cfg = _load_yaml(BANKS_CONFIG)
    categories_cfg = _load_yaml(CATEGORIES_CONFIG)
    bank_keywords = _bank_keywords_from_config(banks_cfg)
    categorizer = Categorizer(CATEGORIES_CONFIG)
    pdfs = collect_pdfs(input_dir)
    if not pdfs:
        logger.error("No PDFs found in %s", input_dir)
        return 1
    all_transactions: list[ParsedTransaction] = []
    for path in pdfs:
        all_transactions.extend(
            process_pdf(path, bank_keywords, categorizer, password=password),
        )
    threshold = _high_value_threshold(categories_cfg)
    writer = ExcelWriter(output_path, high_value_threshold=threshold)
    writer.write(all_transactions, include_insights=True)
    logger.info("Done. Total transactions: %d", len(all_transactions))
    return 0


if __name__ == "__main__":
    sys.exit(main())
