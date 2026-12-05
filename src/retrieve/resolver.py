"""Map a question to zero or one scheme id and an optional fact field."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from src.config_loader import load_config
from src.models import AppConfig, FactField

# Longest phrases first so "expense ratio" wins over bare leftovers.
_FIELD_PATTERNS: tuple[tuple[re.Pattern[str], FactField], ...] = (
    (re.compile(r"\b(?:total\s+)?expense\s+ratio\b|\bter\b", re.I), FactField.expense_ratio),
    (re.compile(r"\bexit\s+loads?\b", re.I), FactField.exit_load),
    (
        re.compile(
            r"\b(?:min(?:imum)?\s+)?sip\b|\bminimum\s+(?:investment|amount|sip)\b",
            re.I,
        ),
        FactField.min_sip,
    ),
    (re.compile(r"\briskometer\b|\brisk\s+(?:level|category|o[\s-]?meter)\b", re.I), FactField.riskometer),
    (re.compile(r"\bbenchmark\b", re.I), FactField.benchmark),
    (re.compile(r"\block[\s-]?ins?\b|\belss\b", re.I), FactField.elss_lockin),
)


@dataclass(frozen=True)
class ResolveResult:
    """Scheme ids found in the message plus any detected fact field."""

    scheme_ids: tuple[str, ...]
    field: FactField | None

    @property
    def scheme_id(self) -> str | None:
        if len(self.scheme_ids) == 1:
            return self.scheme_ids[0]
        return None

    @property
    def needs_clarify(self) -> bool:
        """True when a scheme-specific field is present but not exactly one scheme."""

        return self.field is not None and len(self.scheme_ids) != 1


def normalize_text(value: str) -> str:
    """Lowercase, strip punctuation, fold dashes, collapse whitespace."""

    text = unicodedata.normalize("NFKC", value or "")
    text = text.casefold()
    text = text.replace("–", " ").replace("—", " ").replace("-", " ")
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def detect_field(message: str) -> FactField | None:
    """Return the first fact field keyword found in the message."""

    text = message or ""
    for pattern, field in _FIELD_PATTERNS:
        if pattern.search(text):
            return field
    return None


def resolve(message: str, config: AppConfig | None = None) -> ResolveResult:
    """Match scheme aliases and detect the fact field from the same keyword table."""

    config = config or load_config()
    normalized = normalize_text(message)
    matched: list[str] = []
    seen: set[str] = set()

    # Longest alias first so "hdfc mid cap fund" beats "mid cap fund".
    alias_rows: list[tuple[str, str, str]] = []
    for scheme in config.schemes:
        for alias in scheme.aliases:
            folded = normalize_text(alias)
            if folded:
                alias_rows.append((folded, scheme.scheme_id, alias))
    alias_rows.sort(key=lambda row: len(row[0]), reverse=True)

    for folded, scheme_id, _alias in alias_rows:
        if scheme_id in seen:
            continue
        if _alias_in_text(folded, normalized):
            matched.append(scheme_id)
            seen.add(scheme_id)

    return ResolveResult(scheme_ids=tuple(matched), field=detect_field(message))


def resolve_scheme(message: str, config: AppConfig | None = None) -> str | None:
    """Return the single matched scheme id, or None when zero or many match."""

    return resolve(message, config).scheme_id


def _alias_in_text(alias: str, text: str) -> bool:
    if not alias or not text:
        return False
    if " " in alias:
        return alias in text
    return bool(re.search(rf"\b{re.escape(alias)}\b", text))
