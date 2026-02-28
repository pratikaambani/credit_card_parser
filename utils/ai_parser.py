"""
AI-based extraction of credit card transactions from statement text.

Free option (no API key): use Ollama locally.
  - Install: https://ollama.com  then run: ollama pull llama3.2
  - Set: USE_OLLAMA=1  (or OLLAMA_BASE_URL=http://localhost:11434/v1)
  - Run: python main.py --ai

Paid option: set OPENAI_API_KEY and use --ai (uses gpt-4o-mini by default).
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Optional

from parser.base_parser import ParsedTransaction

logger = logging.getLogger(__name__)

# Max chars to send to the model (avoid token limits; ~12k chars is safe for 4k context)
MAX_TEXT_CHARS = 14_000

SYSTEM_PROMPT = """You are a precise assistant that extracts credit card transactions from statement text.
Output only valid JSON, no markdown or explanation. Use this exact structure:
{"card_name": "Bank or card name if visible", "statement_month": "e.g. Jan 2025 or statement period if visible", "transactions": [{"transaction_date": "DD/MM/YYYY", "description": "transaction description", "amount": number (no quotes), "debit_credit": "Debit" or "Credit"}]}
- transaction_date: use DD/MM/YYYY format.
- amount: numeric only (e.g. 1234.56). Use positive numbers; debit_credit indicates type.
- debit_credit: exactly "Debit" or "Credit".
- Include every transaction row; skip header lines and totals. If there are no transactions, return {"card_name": "", "statement_month": "", "transactions": []}."""

USER_PROMPT_TEMPLATE = """Extract all credit card transactions from this statement text. Return only the JSON object.

Statement text:
---
{text}
---"""


def _get_ollama_base_url() -> Optional[str]:
    """Return Ollama base URL if configured (free, local, no API key)."""
    url = os.environ.get("OLLAMA_BASE_URL", "").strip()
    if url:
        return url.rstrip("/") if url.endswith("/") else url
    if os.environ.get("USE_OLLAMA", "").strip().lower() in ("1", "true", "yes"):
        return "http://localhost:11434/v1"
    return None


def _call_llm(text: str, api_key: str, base_url: Optional[str] = None) -> Optional[str]:
    """Call OpenAI-compatible API (OpenAI or Ollama) and return the assistant message content."""
    try:
        from openai import OpenAI
    except ImportError:
        logger.error("openai package not installed. Run: pip install openai")
        return None
    kwargs = {"api_key": api_key or "ollama"}
    if base_url:
        kwargs["base_url"] = base_url
    client = OpenAI(**kwargs)
    model = os.environ.get("OPENAI_MODEL") or os.environ.get("OLLAMA_MODEL") or (
        "llama3.2" if base_url else "gpt-4o-mini"
    )
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS] + "\n\n[... text truncated ...]"
    user_content = USER_PROMPT_TEMPLATE.format(text=text)
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.1,
        )
        return response.choices[0].message.content if response.choices else None
    except Exception as e:
        logger.warning("AI API call failed: %s", e)
        return None


def _parse_json_from_response(content: str) -> Optional[dict]:
    """Extract JSON object from model response (may be wrapped in markdown)."""
    if not content or not content.strip():
        return None
    content = content.strip()
    # Strip markdown code block if present
    if "```" in content:
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", content)
        if match:
            content = match.group(1).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None


def extract_transactions_with_ai(
    text: str,
    filepath: Optional[Path] = None,
) -> tuple[str, str, list[ParsedTransaction]]:
    """
    Use AI to extract (card_name, statement_month, transactions) from statement text.
    Returns ("", "", []) on failure.
    Uses Ollama (free, local) if USE_OLLAMA=1 or OLLAMA_BASE_URL is set;
    otherwise uses OpenAI if OPENAI_API_KEY is set.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    base_url = _get_ollama_base_url()

    if base_url:
        raw = _call_llm(text, api_key="ollama", base_url=base_url)
    elif api_key:
        raw = _call_llm(text, api_key=api_key)
    else:
        logger.warning(
            "No AI configured. Set USE_OLLAMA=1 for free local (Ollama) or OPENAI_API_KEY for OpenAI."
        )
        return "", "", []

    if not raw:
        return "", "", []

    data = _parse_json_from_response(raw)
    if not data or not isinstance(data, dict):
        logger.warning("AI did not return valid JSON.")
        return "", "", []

    card_name = str(data.get("card_name") or "").strip()
    statement_month = str(data.get("statement_month") or "").strip()
    txns_raw = data.get("transactions")
    if not isinstance(txns_raw, list):
        return card_name, statement_month, []

    transactions: list[ParsedTransaction] = []
    for i, t in enumerate(txns_raw):
        if not isinstance(t, dict):
            continue
        try:
            date_str = str(t.get("transaction_date") or "").strip()
            desc = str(t.get("description") or "").strip()
            amt = t.get("amount")
            if amt is None:
                continue
            amount = float(amt) if not isinstance(amt, (int, float)) else float(amt)
            dc = str(t.get("debit_credit") or "Debit").strip()
            if dc.lower() not in ("debit", "credit"):
                dc = "Debit"
            debit_credit = "Credit" if dc.lower() == "credit" else "Debit"
            raw_line = f"{date_str} {desc} {amount} {debit_credit}"
            transactions.append(
                ParsedTransaction(
                    transaction_date=date_str,
                    description=desc,
                    amount=abs(amount),
                    debit_credit=debit_credit,
                    raw_line=raw_line,
                    card_name=card_name,
                    statement_month=statement_month,
                    reference="",
                )
            )
        except (TypeError, ValueError) as e:
            logger.debug("Skip invalid AI transaction row %s: %s", i, e)
            continue

    return card_name, statement_month, transactions


def is_ai_available() -> bool:
    """Return True if AI parsing can be used (Ollama or OpenAI configured, openai installed)."""
    if _get_ollama_base_url():
        try:
            from openai import OpenAI
            return True
        except ImportError:
            return False
    if os.environ.get("OPENAI_API_KEY", "").strip():
        try:
            from openai import OpenAI
            return True
        except ImportError:
            return False
    return False
