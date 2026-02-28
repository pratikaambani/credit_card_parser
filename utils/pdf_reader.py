"""Extract text from PDF files using pdfplumber."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Union

logger = logging.getLogger(__name__)


def extract_text_from_pdf(
    filepath: Path,
    password: Optional[Union[str, list[str]]] = None,
) -> Optional[str]:
    """
    Extract all text from a text-based PDF using pdfplumber.
    If the PDF is password-protected, pass a single password or a list of
    passwords; each will be tried in order until one succeeds.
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

    passwords: list[Optional[str]] = []
    if password is None:
        passwords = [None]
    elif isinstance(password, str):
        passwords = [password]
    else:
        passwords = [None] + list(password)  # try unencrypted first, then each

    last_error: Optional[Exception] = None
    for pwd in passwords:
        try:
            with pdfplumber.open(filepath, password=pwd) as pdf:
                parts = []
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        parts.append(text)
                result = "\n".join(parts) if parts else None
                if result and pwd:
                    logger.debug("Opened %s with password", filepath.name)
                return result
        except Exception as e:
            last_error = e
            continue

    err_msg = str(last_error).lower() if last_error else ""
    err_display = str(last_error).strip() if last_error else "Unknown error"
    if not err_display and last_error:
        err_display = f"{type(last_error).__name__} (no message)"
    logger.warning("Failed to extract text from %s: %s", filepath.name, err_display)
    if "password" in err_msg or "encrypted" in err_msg or "decrypt" in err_msg:
        logger.warning(
            "The PDF may be password-protected. Try: python main.py --input ... --password PASS1 PASS2 ..."
        )
    return None
