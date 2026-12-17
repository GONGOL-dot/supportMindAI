"""Privacy and secret-redaction utilities for SupportMind AI.

Ensures passwords, payment card numbers, CVVs, and API keys/tokens are
redacted before storing messages in SQLite or retaining memories in Hindsight.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SanitizationResult:
    """Result of scanning and redacting sensitive secrets from text."""

    sanitized_text: str
    redacted_categories: list[str]

    @property
    def had_redactions(self) -> bool:
        return bool(self.redacted_categories)


def _passes_luhn(digits: str) -> bool:
    """Validate candidate payment card digits with the Luhn algorithm."""
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        num = int(ch)
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


# Matches candidate 13-19 digit card numbers separated by spaces or dashes.
_CARD_CANDIDATE_RE = re.compile(r"(?<!\w)(?:\d[ -]?){12,18}\d(?!\w)")

# Matches explicit CVV/CVC mentions.
_CVV_RE = re.compile(
    r"(?i)\b(cvv|cvc|security\s*code)\b(\s*(?:is|=|:)\s*)(\d{3,4})\b"
)

# Matches common API key / token formats (Groq, OpenAI, Hindsight, GitHub, AWS, Bearer).
_API_KEY_TOKEN_RE = re.compile(
    r"\b(?:gsk_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9_-]{16,}|hsk_[A-Za-z0-9_-]{12,}|"
    r"ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"
)
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9._\-]{16,})")
_KEY_ASSIGN_RE = re.compile(
    r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token)\b"
    r"(\s*(?:is|=|:)\s*)([^\s,;]{8,})"
)

# Matches explicit password assignments.
_PASSWORD_RE = re.compile(
    r"(?i)\b(password|passcode|passwd|pwd|pin)\b(\s*(?:is|=|:)\s*)([^\s,;]{3,})"
)


def sanitize_sensitive_data(text: str) -> SanitizationResult:
    """Redact payment card numbers, CVVs, passwords, and API keys from text."""
    if not text:
        return SanitizationResult(sanitized_text="", redacted_categories=[])

    categories: list[str] = []
    cleaned = text

    def _replace_card(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"[^0-9]", "", raw)
        if _passes_luhn(digits):
            if "payment_card" not in categories:
                categories.append("payment_card")
            return "[REDACTED_CARD_NUMBER]"
        return raw

    cleaned = _CARD_CANDIDATE_RE.sub(_replace_card, cleaned)

    if _CVV_RE.search(cleaned):
        categories.append("cvv")
        cleaned = _CVV_RE.sub(r"\1\2[REDACTED_CVV]", cleaned)

    if _API_KEY_TOKEN_RE.search(cleaned) or _BEARER_RE.search(cleaned) or _KEY_ASSIGN_RE.search(cleaned):
        categories.append("api_key")
        cleaned = _API_KEY_TOKEN_RE.sub("[REDACTED_API_KEY]", cleaned)
        cleaned = _BEARER_RE.sub(r"\1[REDACTED_TOKEN]", cleaned)
        cleaned = _KEY_ASSIGN_RE.sub(r"\1\2[REDACTED_API_KEY]", cleaned)

    if _PASSWORD_RE.search(cleaned):
        categories.append("password")
        cleaned = _PASSWORD_RE.sub(r"\1\2[REDACTED_PASSWORD]", cleaned)

    return SanitizationResult(sanitized_text=cleaned, redacted_categories=categories)
