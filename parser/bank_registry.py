"""
Registry to map detected bank (from PDF content) to the appropriate parser.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional, Type

from .base_parser import BaseParser

logger = logging.getLogger(__name__)

_PARSER_REGISTRY: dict[str, Type[BaseParser]] = {}


def register_parser(bank_code: str, parser_class: Type[BaseParser]) -> None:
    """Register a parser for a bank code (e.g. 'HDFC', 'SBI')."""
    _PARSER_REGISTRY[bank_code.upper()] = parser_class


def get_registered_codes() -> set[str]:
    """Return set of registered bank codes."""
    return set(_PARSER_REGISTRY.keys())


def get_parser_for_bank(
    bank_code: str,
    config: Optional[dict[str, Any]] = None,
) -> Optional[BaseParser]:
    """Instantiate and return the parser for the given bank code."""
    code = bank_code.upper()
    cls = _PARSER_REGISTRY.get(code)
    if cls is None:
        return None
    return cls(config=config)


def detect_bank_from_text(
    text: str,
    filepath: Optional[Path] = None,
    bank_keywords: Optional[dict[str, list[str]]] = None,
) -> Optional[str]:
    """
    Detect bank code from statement text using keyword hints.
    bank_keywords: { "HDFC": ["hdfc bank", "regalia"], ... }
    """
    text_lower = text.lower()
    if not bank_keywords:
        # Try registered parsers that implement can_parse
        for code, parser_class in _PARSER_REGISTRY.items():
            parser = parser_class()
            if parser.can_parse(text, filepath):
                return code
        return None
    for code, keywords in bank_keywords.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                return code
    return None


def get_parser_for_text(
    text: str,
    filepath: Optional[Path] = None,
    config: Optional[dict[str, Any]] = None,
    bank_keywords: Optional[dict[str, list[str]]] = None,
) -> Optional[BaseParser]:
    """
    Detect bank from text and return the corresponding parser instance.
    """
    bank_code = detect_bank_from_text(text, filepath, bank_keywords)
    if not bank_code:
        return None
    return get_parser_for_bank(bank_code, config)
