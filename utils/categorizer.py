"""
Rule-based transaction categorizer.

Loads rules from YAML config and assigns category based on
description_contains and description_regex.
"""

from __future__ import annotations

import re
import logging
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class Categorizer:
    """Assigns category to transaction description using config rules."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self._rules: list[dict[str, Any]] = []
        self._default_category = "Uncategorized"
        if config_path and config_path.is_file():
            self._load_config(config_path)

    def _load_config(self, path: Path) -> None:
        """Load categories from YAML."""
        try:
            import yaml
        except ImportError:
            logger.warning("PyYAML not installed; categories will use defaults.")
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            self._rules = data.get("categories", [])
            self._default_category = data.get("default_category", "Uncategorized")
        except Exception as e:
            logger.warning("Could not load category config %s: %s", path, e)

    def categorize(self, description: str) -> str:
        """Return category name for the given transaction description."""
        desc_lower = (description or "").lower().strip()
        for rule in self._rules:
            name = rule.get("name", "")
            for sub in rule.get("description_contains", []):
                if (sub or "").lower() in desc_lower:
                    return name
            for pattern in rule.get("description_regex", []):
                if not pattern:
                    continue
                try:
                    if re.search(pattern, description or "", re.IGNORECASE):
                        return name
                except re.error:
                    continue
        return self._default_category
