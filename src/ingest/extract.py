"""Extract scheme facts from parsed pages.

Labels are matched to a fixed set: expense ratio, exit load, minimum SIP,
ELSS lock-in, riskometer, and benchmark. Table cells and definition-list
rows win over a labeled line in prose. A labeled line wins over a sentence.
If the value is missing, no row is written.

``value_num`` is filled only when the published value is a single quantity
(a percent, a rupee amount, or a lock-in in years). It is not a return and
nothing here computes one.

A Groww page and an official AMC document for the same field both produce
rows. Each row cites its own ``source_url``. Official rows are ordered first.
"""

import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict

from src.config_loader import load_config
from src.ingest.parse import ParsedDocument
from src.models import FactField, FactRecord

# Longest phrase first is not required; exact lookup uses the full label.
_ALIASES: tuple[tuple[str, FactField], ...] = (
    ("total expense ratio", FactField.expense_ratio),
    ("net expense ratio", FactField.expense_ratio),
    ("direct expense ratio", FactField.expense_ratio),
    ("expense ratio", FactField.expense_ratio),
    ("ter", FactField.expense_ratio),
    ("exit load", FactField.exit_load),
    ("minimum sip amount", FactField.min_sip),
    ("minimum systematic investment", FactField.min_sip),
    ("minimum sip", FactField.min_sip),
    ("sip minimum", FactField.min_sip),
    ("min sip", FactField.min_sip),
    ("min for sip", FactField.min_sip),
    ("elss lock in period", FactField.elss_lockin),
    ("elss lock in", FactField.elss_lockin),
    ("lock in period", FactField.elss_lockin),
    ("minimum lock in", FactField.elss_lockin),
    ("lock in", FactField.elss_lockin),
    ("riskometer classification", FactField.riskometer),
    ("scheme riskometer", FactField.riskometer),
    ("risk o meter", FactField.riskometer),
    ("riskometer", FactField.riskometer),
    ("fund benchmark", FactField.benchmark),
    ("benchmark index", FactField.benchmark),
    ("scheme benchmark", FactField.benchmark),
    ("tier 1 benchmark", FactField.benchmark),
    ("benchmark", FactField.benchmark),
)
_EXACT: dict[str, FactField] = {phrase: field for phrase, field in _ALIASES}

_REJECT_LABEL = re.compile(r"\b(?:returns?|cagr|performance|yield)\b")
_SEPARATED = re.compile(
    r"^(?P<label>[A-Za-z][^:|\n]{0,80}?)\s*[:|]\s*(?P<value>\S.*?)\s*$"
)
_DASHED = re.compile(
    r"^(?P<label>[A-Za-z].{0,80}?)\s+[-–—]\s+(?P<value>\S.*?)\s*$"
)
_PERCENT = re.compile(r"^(\d+(?:\.\d+)?)\s*%$")
_NUMBER = re.compile(r"^(\d+(?:\.\d+)?)$")
_INR = re.compile(
    r"^(?:(?:rs\.?|inr)\s*|₹\s*)(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$",
    re.IGNORECASE,
)
_YEARS = re.compile(r"^(\d+(?:\.\d+)?)\s+years?$", re.IGNORECASE)
_PROSE_START = {"is", "are", "of", "for", "to", "that", "which", "was", "were"}
_RISK_VALUES = {
    "low",
    "low to moderate",
    "moderate",
    "moderately low",
    "moderately high",
    "high",
    "very high",
}
_MISSING = {
    "na",
    "n/a",
    "n.a",
    "n.a.",
    "-",
    "--",
    "—",
    "–",
    "not available",
    "not applicable",
}
_MAX_EXTRA_WORDS = 4
_MAX_VALUE_WORDS = 120
_MAX_SPACED_WORDS = 16


class FactSource(BaseModel):
    """One parsed document and the time it was fetched."""

    model_config = ConfigDict(extra="forbid")

    document: ParsedDocument
    fetched_at: datetime


class _Hit:
    def __init__(self, field: FactField, value_text: str, confidence: float) -> None:
        self.field = field
        self.value_text = value_text
        self.confidence = confidence


def extract_facts(
    document: ParsedDocument,
    *,
    fetched_at: datetime,
    threshold: float | None = None,
) -> list[FactRecord]:
    """Extract facts from one document. Missing labels and empty values are skipped."""

    if document.scheme_id is None:
        return []
    moment = _as_utc(fetched_at)
    minimum = _threshold(threshold)
    hits: dict[FactField, _Hit] = {}
    for label, value in ((pair.label, pair.value) for pair in document.pairs):
        _consider(hits, label, value, kind="table")
    table_fields = set(hits)
    for label, value, kind in _labeled_lines(document.prose):
        matched = _match_label(label)
        if matched is None or matched[0] in table_fields:
            continue
        _consider(hits, label, value, kind=kind)
    rows = [
        _record(document, hit, moment)
        for hit in hits.values()
        if hit.confidence >= minimum
    ]
    rows.sort(key=lambda row: list(FactField).index(row.field))
    return rows


def extract_scheme_facts(
    sources: list[FactSource],
    *,
    threshold: float | None = None,
) -> list[FactRecord]:
    """Keep every source's row. Official ``source_url`` values are ordered first.

    A later row with the same scheme, field, and source URL replaces the
    earlier one. A Groww row and an AMC row for the same field both stay.
    """

    by_key: dict[tuple[str, str, str], FactRecord] = {}
    for source in sources:
        for row in extract_facts(source.document, fetched_at=source.fetched_at, threshold=threshold):
            by_key[(row.scheme_id, row.field.value, str(row.source_url))] = row
    rows = list(by_key.values())
    rows.sort(
        key=lambda row: (
            row.scheme_id,
            list(FactField).index(row.field),
            0 if _is_official(str(row.source_url)) else 1,
            str(row.source_url),
        )
    )
    return rows


def _consider(hits: dict[FactField, _Hit], label: str, value: str, *, kind: str) -> None:
    matched = _match_label(label)
    if matched is None:
        return
    field, exact = matched
    cleaned = _clean(value)
    if not _value_ok(cleaned):
        return
    if kind == "spaced" and not _spaced_value_ok(cleaned):
        return
    confidence = _confidence(exact=exact, kind=kind)
    incoming = _Hit(field, cleaned, confidence)
    current = hits.get(field)
    if current is not None and not _prefer(current, incoming):
        return
    hits[field] = incoming


def _match_label(label: str) -> tuple[FactField, bool] | None:
    folded = _fold(label)
    if not folded or _REJECT_LABEL.search(folded):
        return None
    exact = _EXACT.get(folded)
    if exact is not None:
        return exact, True
    best_alias = ""
    best_field: FactField | None = None
    for alias, field in _ALIASES:
        if len(alias) <= len(best_alias):
            continue
        if _contains_phrase(folded, alias):
            best_alias = alias
            best_field = field
    if best_field is None:
        return None
    extra = len(folded.split()) - len(best_alias.split())
    if extra > _MAX_EXTRA_WORDS:
        return None
    return best_field, False


def _labeled_lines(text: str) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    for raw in text.splitlines():
        line = _clean(raw)
        if not line:
            continue
        separated = _SEPARATED.match(line) or _DASHED.match(line)
        if separated is not None:
            found.append((separated.group("label"), separated.group("value"), "labeled"))
            continue
        spaced = _split_leading_alias(line)
        if spaced is not None:
            found.append((spaced[0], spaced[1], "spaced"))
    return found


def _split_leading_alias(line: str) -> tuple[str, str] | None:
    folded_line = _fold(line)
    best_alias = ""
    for alias in _EXACT:
        if len(alias) > len(best_alias) and folded_line.startswith(alias + " "):
            best_alias = alias
    if not best_alias:
        return None
    tokens = line.split()
    for index in range(len(tokens) - 1):
        if _fold(" ".join(tokens[: index + 1])) == best_alias:
            return " ".join(tokens[: index + 1]), " ".join(tokens[index + 1 :])
    return None


def _confidence(*, exact: bool, kind: str) -> float:
    if kind == "table":
        return 1.0 if exact else 0.9
    if kind == "labeled":
        return 0.9 if exact else 0.85
    return 0.85 if exact else 0.8


def _record(document: ParsedDocument, hit: _Hit, fetched_at: datetime) -> FactRecord:
    if document.scheme_id is None:
        raise ValueError("scheme_id is required")
    value_num, unit = _quantity(hit.field, hit.value_text)
    return FactRecord(
        scheme_id=document.scheme_id,
        field=hit.field,
        value_text=hit.value_text,
        value_num=value_num,
        unit=unit,
        source_url=document.source_url,
        source_date=document.source_date,
        fetched_at=fetched_at,
        confidence=hit.confidence,
    )


def _quantity(field: FactField, value: str) -> tuple[float | None, str | None]:
    """Parse a single published quantity. Slabs and names stay text-only."""

    if field == FactField.expense_ratio:
        percent = _PERCENT.fullmatch(value)
        if percent:
            return float(percent.group(1)), "%"
        number = _NUMBER.fullmatch(value)
        if number:
            return float(number.group(1)), None
        return None, None
    if field == FactField.min_sip:
        amount = _INR.fullmatch(value)
        if amount:
            return float(amount.group(1).replace(",", "")), "INR"
        number = _NUMBER.fullmatch(value)
        if number:
            return float(number.group(1)), "INR"
        return None, None
    if field == FactField.elss_lockin:
        years = _YEARS.fullmatch(value)
        if years:
            return float(years.group(1)), "years"
        return None, None
    return None, None


def _prefer(current: _Hit, incoming: _Hit) -> bool:
    """True when the incoming hit should replace the one already kept."""

    if incoming.confidence != current.confidence:
        return incoming.confidence > current.confidence
    return _specificity(incoming.value_text) > _specificity(current.value_text)


def _specificity(value: str) -> int:
    score = 0
    if re.search(r"\d", value):
        score += 2
    if len(value.split()) <= 6:
        score += 1
    return score


def _value_ok(value: str) -> bool:
    if not value or _is_missing(value):
        return False
    if len(value) > 900 or len(value.split()) > _MAX_VALUE_WORDS:
        return False
    return True


def _spaced_value_ok(value: str) -> bool:
    words = _fold(value).split()
    if not words or words[0] in _PROSE_START or len(value.split()) > _MAX_SPACED_WORDS:
        return False
    if _fold(value) in _RISK_VALUES or _fold(value) == "nil":
        return True
    return bool(re.search(r"\d", value))


def _is_missing(value: str) -> bool:
    raw = _clean(value).lower()
    if raw in _MISSING:
        return True
    return _fold(value) in {"na", "n a", "not available", "not applicable"}


def _is_official(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    domains = load_config().policy.citation_allowlist.domains
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def _threshold(value: float | None) -> float:
    if value is None:
        return load_config().policy.thresholds.fact_confidence
    if not 0 < value <= 1:
        raise ValueError("threshold must be between 0 and 1")
    return value


def _contains_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def _fold(text: str) -> str:
    cleaned = text.lower().replace("–", "-").replace("—", "-").replace("-", " ")
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("fetched_at must be timezone-aware")
    return value.astimezone(timezone.utc)
