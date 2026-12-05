"""Split residual prose into scheme-scoped chunks.

Facts already live in ``facts.jsonl`` and are not re-embedded. This module
cleans leftover prose (drop holdings, return ladders, related-fund lists,
UI chrome), then splits heading-bounded sections. Windows target ~150–250
words with a small overlap; there is no 300-word minimum.

Groww scheme pages are not chunked: after fact extraction their residual is
almost entirely holdings/returns chrome. AMC factsheet and process pages are.

One document in → chunks out. A chunk has that document's scheme_id, or
scheme_id null and topic process. Two schemes are never joined.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from src.ingest.parse import ParsedDocument
from src.models import ChunkRecord, ChunkTopic, FactRecord

# Section-first packer. Words are whitespace tokens.
SECTION_KEEP_WORDS = 250
TARGET_WORDS = 200
HARD_CEILING = 400
OVERLAP_WORDS = 30
MIN_SCHEME_WORDS = 40
MIN_PROCESS_WORDS = 15

# Back-compat aliases used by older tests / callers.
MAX_TOKENS = HARD_CEILING
MIN_TOKENS = MIN_SCHEME_WORDS
OVERLAP_TOKENS = OVERLAP_WORDS
TARGET_TOKENS = TARGET_WORDS

_NOISE_HEADING = re.compile(
    r"(?:"
    r"holdings?\s*\(|"
    r"^holdings$|"
    r"portfolio\s+allocation|"
    r"top\s+holdings|"
    r"return\s+calculator|"
    r"returns?\s+and\s+rankings|"
    r"^returns?$|"
    r"annualised\s+returns|"
    r"absolute\s+returns|"
    r"historical\s+performance|"
    r"nav\s+and\s+historical|"
    r"benchmark\s+performance|"
    r"fund\s+returns|"
    r"understand\s+terms|"
    r"similar\s+funds|"
    r"other\s+funds|"
    r"explore\s+funds|"
    r"people\s+also\s+viewed|"
    r"minimum\s+investments|"
    r"returns?\s+since\s+inception|"
    r"^since inception$|"
    r"fund\s+managers?|"
    r"downloads$|"
    r"who\s+should\s+invest|"
    r"can\s+beginners\s+invest|"
    r"sip\s+or\s+lump\s+sum"
    r")",
    re.IGNORECASE,
)

_USEFUL_HEADING = re.compile(
    r"(?:"
    r"\babout\b|"
    r"investment\s+objective|"
    r"what\s+is\b|"
    r"why\s+invest|"
    r"how\s+to|"
    r"how\s+is\b|"
    r"who\s+should|"
    r"ideal\s+investment|"
    r"product\s+suitability|"
    r"\bfaqs?\b|"
    r"download\s+statement|"
    r"request\s+statement|"
    r"account\s+statement|"
    r"capital\s+gains|"
    r"exit\s+load"
    r")",
    re.IGNORECASE,
)

_HOLDINGS_ROW = re.compile(
    r"(?:"
    r".*\b(?:Equity|Debt|Repo|ETF|Net Payables)\b.*\d+(?:\.\d+)?%\s*$|"
    r"^Name\s+Sector\s+Instruments\s+Assets\b|"
    r"^All Holdings\b|"
    r"^\d+(?:\.\d+)?%$|"
    r"^(?:Equity|Debt|Repo|Financial|Healthcare|Technology|Materials|"
    r"Industrials|Consumer|Energy|Utilities|Diversified|Unspecified)$"
    r")",
    re.IGNORECASE,
)

_RETURNS_LINE = re.compile(
    r"(?:"
    r"\b1M\b.*\b6M\b.*\b1Y\b|"
    r"^(?:1M|6M|1Y|3Y|5Y|All)$|"
    r"\b3Y\s+annualised\b|"
    r"\bFund returns\b|"
    r"\bReturns since inception\b|"
    r"^since inception$|"
    r"^3 Years and above$|"
    r"^NAV$|"
    r"Net Asset Value|"
    r"Scheme Returns|"
    r"Benchmark Returns|"
    r"Value of Investment|"
    r"No data available|"
    r"^NA$"
    r")",
    re.IGNORECASE,
)

_UI_CHROME = re.compile(
    r"(?:"
    r"\bINVEST NOW\b|"
    r"\bPAN OR Folio\b|"
    r"\bSend OTP\b|"
    r"\bSEND EMAIL\b|"
    r"\bDIRECT\s+REGULAR\b|"
    r"^Duration$|"
    r"^REGULAR$|"
    r"^DIRECT$|"
    r"^Equity$|"
    r"^Fund of Funds$"
    r")",
    re.IGNORECASE,
)

_RELATED_FUND = re.compile(
    r"\bHDFC\b.{0,80}\b(?:Fund|ETF|FoF)\b.{0,40}\bDirect\s+Growth\b",
    re.IGNORECASE,
)

_FACT_LABEL_LINE = re.compile(
    r"^(?:"
    r"expense\s+ratio|ter|exit\s+load|min(?:imum)?\s+sip|riskometer|benchmark|"
    r"lock[\s-]?in"
    r")\b",
    re.IGNORECASE,
)

_PERIOD_TOKEN = re.compile(r"^(?:1M|6M|1Y|3Y|5Y|All|\d+)$", re.IGNORECASE)


def clean_prose(
    document: ParsedDocument,
    *,
    facts: list[FactRecord] | None = None,
) -> str:
    """Drop noise and already-extracted fact lines. May return empty string."""

    is_process = document.scheme_id is None
    lines = [line.strip() for line in document.prose.splitlines()]
    lines = [line for line in lines if line]
    if not lines and document.prose.strip():
        lines = [document.prose.strip()]

    fact_values = {
        row.value_text.strip().casefold()
        for row in (facts or [])
        if row.scheme_id == document.scheme_id and row.value_text.strip()
    }

    kept: list[str] = []
    skipping = False
    for line in lines:
        if _NOISE_HEADING.search(line) and not (is_process and _USEFUL_HEADING.search(line)):
            skipping = True
            continue
        if _USEFUL_HEADING.search(line):
            skipping = False

        if skipping and not is_process:
            continue
        if _PERIOD_TOKEN.match(line):
            continue
        if _HOLDINGS_ROW.match(line) or _RETURNS_LINE.search(line):
            continue
        if _UI_CHROME.search(line):
            continue
        if not is_process and _is_related_funds_line(line, document.scheme_id):
            continue
        if not is_process and _is_extracted_fact_line(line, fact_values):
            continue
        kept.append(line)

    text = _collapse(" ".join(kept))
    if not is_process and _is_mostly_numeric(text):
        return ""
    return text


def chunk_text(text: str, scheme_id: str | None) -> list[str]:
    """Split one cleaned document's prose. scheme_id is not mixed into the text."""

    _check_scheme_id(scheme_id)
    words = _tokens(text)
    if not words:
        return []
    minimum = MIN_PROCESS_WORDS if scheme_id is None else MIN_SCHEME_WORDS
    pieces = [" ".join(part) for part in _pack(words)]
    return [
        piece
        for piece in pieces
        if len(piece.split()) >= minimum and not _is_mostly_numeric(piece)
    ]


def chunk_document(
    document: ParsedDocument,
    *,
    fetched_at: datetime,
    facts: list[FactRecord] | None = None,
) -> list[ChunkRecord]:
    """Chunk one parsed document after noise stripping.

    Groww scheme pages yield no chunks (facts already extracted). Process pages
    keep ``topic=process``.
    """

    moment = _as_utc(fetched_at)
    topic = ChunkTopic.process if document.scheme_id is None else ChunkTopic.general

    # Groww residual is holdings/returns chrome; skip embedding entirely.
    if document.scheme_id is not None and _is_groww(document.source_url):
        return []

    cleaned = clean_prose(document, facts=facts)
    sections = _heading_sections(cleaned, document.headings)
    pieces: list[str] = []
    for section in sections:
        pieces.extend(chunk_text(section, document.scheme_id))
    if not pieces and cleaned:
        pieces = chunk_text(cleaned, document.scheme_id)
    if not pieces:
        return []

    records: list[ChunkRecord] = []
    for index, text in enumerate(pieces):
        records.append(
            ChunkRecord(
                chunk_id=_chunk_id(document.scheme_id, document.source_url, index),
                scheme_id=document.scheme_id,
                topic=topic,
                source_url=document.source_url,
                source_date=document.source_date,
                fetched_at=moment,
                text=text,
            )
        )
    return records


def chunk_documents(
    documents: list[ParsedDocument],
    *,
    fetched_at: datetime,
    facts: list[FactRecord] | None = None,
) -> list[ChunkRecord]:
    """Chunk each document on its own. Texts are not concatenated."""

    records: list[ChunkRecord] = []
    for document in documents:
        records.extend(chunk_document(document, fetched_at=fetched_at, facts=facts))
    return records


def _is_groww(source_url: str) -> bool:
    host = urlparse(source_url).netloc.casefold()
    return host == "groww.in" or host.endswith(".groww.in")


def _heading_sections(text: str, headings: list[str]) -> list[str]:
    if not text.strip():
        return []
    usable = [
        heading.strip()
        for heading in headings
        if heading.strip() and len(heading.strip()) >= 4 and _USEFUL_HEADING.search(heading)
    ]
    if not usable:
        return [text]

    spans: list[tuple[int, str]] = []
    lower = text.casefold()
    cursor = 0
    for heading in usable:
        needle = heading.casefold()
        pos = lower.find(needle, cursor)
        if pos < 0:
            pos = lower.find(needle)
        if pos < 0:
            continue
        spans.append((pos, heading))
        cursor = pos + len(needle)
    if len(spans) < 2:
        return [text]

    spans.sort(key=lambda item: item[0])
    sections: list[str] = []
    for index, (start, _heading) in enumerate(spans):
        end = spans[index + 1][0] if index + 1 < len(spans) else len(text)
        part = text[start:end].strip()
        if part:
            sections.append(part)
    prefix = text[: spans[0][0]].strip()
    if prefix:
        sections.insert(0, prefix)
    return sections or [text]


def _pack(words: list[str]) -> list[list[str]]:
    if not words:
        return []
    if len(words) <= SECTION_KEEP_WORDS:
        return [words[:HARD_CEILING]]

    chunks: list[list[str]] = []
    start = 0
    while start < len(words):
        end = min(start + TARGET_WORDS, len(words))
        if end < len(words):
            end = _sentence_end(words, start, end)
        end = min(end, start + HARD_CEILING, len(words))
        chunks.append(words[start:end])
        if end >= len(words):
            break
        start = max(end - OVERLAP_WORDS, start + 1)
    return chunks


def _sentence_end(words: list[str], start: int, end: int) -> int:
    floor = min(end, start + max(MIN_SCHEME_WORDS, TARGET_WORDS // 2))
    for index in range(end - 1, floor - 1, -1):
        if words[index][-1] in ".!?":
            return index + 1
    return min(end, start + HARD_CEILING)


def _tokens(text: str) -> list[str]:
    return text.split()


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _is_related_funds_line(line: str, scheme_id: str | None) -> bool:
    hits = _RELATED_FUND.findall(line)
    if len(hits) < 2:
        return False
    if not scheme_id:
        return True
    slug = scheme_id.replace("-direct-growth", "").replace("-", " ")
    own = sum(1 for hit in hits if slug.casefold() in hit.casefold())
    return own < len(hits)


def _is_extracted_fact_line(line: str, fact_values: set[str]) -> bool:
    folded = line.casefold().strip()
    if folded in fact_values:
        return True
    if _FACT_LABEL_LINE.match(line) and any(value in folded for value in fact_values):
        return True
    return False


def _is_mostly_numeric(text: str) -> bool:
    words = text.split()
    if not words:
        return True
    noisy = 0
    for word in words:
        if re.search(r"\d", word) or word.casefold() in {
            "%",
            "equity",
            "debt",
            "repo",
            "financial",
            "healthcare",
            "technology",
        }:
            noisy += 1
    return (noisy / len(words)) >= 0.45


def _chunk_id(scheme_id: str | None, source_url: str, index: int) -> str:
    raw = f"{scheme_id or ''}|{source_url}|{index}".encode()
    return hashlib.sha256(raw).hexdigest()[:24]


def _check_scheme_id(scheme_id: str | None) -> None:
    if scheme_id is None:
        return
    if not scheme_id.strip() or scheme_id in {".", ".."} or "/" in scheme_id or "\\" in scheme_id:
        raise ValueError("scheme_id must be a single path segment")


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("fetched_at must be timezone-aware")
    return value.astimezone(timezone.utc)
