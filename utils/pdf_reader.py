"""Extract text from PDF files using pdfplumber."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def extract_text_from_pdf(
    filepath: Path,
    password: Optional[str] = None,
) -> Optional[str]:
    """
    Extract all text from a text-based PDF using pdfplumber.
    If the PDF is password-protected, pass the password.
    Returns None on failure.
    """
    try:
        import pdfplumber
    except ImportError:
        logger.error("pdfplumber is not installed. Install with: pip install pdfplumber")
        return None
    if not filepath.is_file():
        logger.warning("Not a file: %s", filepath)
        return None
    try:
        with pdfplumber.open(filepath, password=password) as pdf:
            parts = []
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    parts.append(text)
            return "\n".join(parts) if parts else None
    except Exception as e:
        logger.exception("Failed to extract text from %s: %s", filepath, e)
        return None
