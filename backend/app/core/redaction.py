"""Redaction of personal, financial, health and credential data before logs or audit writes."""

from __future__ import annotations

import re
from typing import Any

SENSITIVE_KEYS = re.compile(
    r"(password|secret|token|api[_-]?key|authorization|card|pan|cvv|iban|passport|ssn|"
    r"national[_-]?id|diagnosis|health|medical|dob|date[_-]?of[_-]?birth|email|phone)",
    re.IGNORECASE,
)
PAN_PATTERN = re.compile(r"\b(?:\d[ -]?){13,19}\b")
REDACTED = "[REDACTED]"


def redact_text(value: str) -> str:
    return PAN_PATTERN.sub(REDACTED, value)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: (REDACTED if SENSITIVE_KEYS.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
