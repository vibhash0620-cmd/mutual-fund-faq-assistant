"""Detect identifiers the assistant must not collect.

On a match the policy layer returns a finished PII response and must not
pass the raw message to intent, retrieval, logging, or the LLM.
"""

from __future__ import annotations

import re

# Indian PAN: five letters, four digits, one letter.
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)

# Aadhaar: 12 digits, optional spaces every four.
_AADHAAR = re.compile(r"(?<!\d)(\d{4}[\s-]?\d{4}[\s-]?\d{4})(?!\d)")

# Email addresses.
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)

# Indian mobile: optional +91, then 10 digits starting 6–9.
_PHONE = re.compile(
    r"(?<!\d)(?:\+91[\s-]*)?[6-9]\d{9}(?!\d)",
)

# OTP-like codes near the word otp / one-time password (within a short window).
_OTP = re.compile(
    r"(?:"
    r"\b(?:otp|one[\s-]?time(?:\s+pass(?:word|code))?)\b.{0,20}?\b\d{4,8}\b"
    r"|"
    r"\b\d{4,8}\b.{0,20}?\b(?:otp|one[\s-]?time(?:\s+pass(?:word|code))?)\b"
    r")",
    re.IGNORECASE | re.DOTALL,
)

# Long account- / folio-like digit runs (9–18 digits). Shorter runs are
# handled by Aadhaar / phone / OTP patterns.
_ACCOUNT = re.compile(r"(?<!\d)\d{9,18}(?!\d)")


def contains_pii(message: str) -> bool:
    """Return True when the message looks like it contains a personal identifier."""

    if not message or not message.strip():
        return False
    text = message.strip()
    return any(
        pattern.search(text)
        for pattern in (_PAN, _AADHAAR, _EMAIL, _PHONE, _OTP, _ACCOUNT)
    )


def pii_hit_label(message: str) -> str | None:
    """Return which detector fired, for tests. Never returns the raw token."""

    if not message or not message.strip():
        return None
    text = message.strip()
    checks = (
        ("pan", _PAN),
        ("aadhaar", _AADHAAR),
        ("email", _EMAIL),
        ("phone", _PHONE),
        ("otp", _OTP),
        ("account", _ACCOUNT),
    )
    for label, pattern in checks:
        if pattern.search(text):
            return label
    return None
