"""Fixed replies for refusal, performance, PII, decline, clarify, and facts.

Every finished template returns a ChatResponse: 1–3 sentences, exactly one
citation URL, a code-built footer, and the policy disclaimer. Sentence text
never includes a URL.
"""

from __future__ import annotations

import re
from datetime import date

from src.config_loader import load_config
from src.models import AppConfig, ChatResponse, FactField, FactRecord, ProcessPage, ResponseKind, SchemeConfig

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")

_FIELD_LABELS: dict[FactField, str] = {
    FactField.expense_ratio: "expense ratio",
    FactField.exit_load: "exit load",
    FactField.min_sip: "minimum SIP amount",
    FactField.elss_lockin: "ELSS lock-in",
    FactField.riskometer: "riskometer classification",
    FactField.benchmark: "benchmark",
    FactField.other: "value",
}


def footer_for(source_date: date) -> str:
    """Appended in code. Never produced by the model."""

    return f"Last updated from sources: {source_date.isoformat()}"


def refusal_response(config: AppConfig | None = None) -> ChatResponse:
    config = config or load_config()
    return _build(
        kind=ResponseKind.refusal,
        sentences=[
            "I can only share factual, source-backed information about these schemes, "
            "not investment advice or fund comparisons.",
            "Please use the official investor education link for general guidance.",
        ],
        citation_url=str(config.policy.educational_url),
        source_date=config.policy.catalog_date,
        config=config,
    )


def performance_response(
    scheme: SchemeConfig,
    *,
    source_date: date | None = None,
    config: AppConfig | None = None,
) -> ChatResponse:
    """Point at the official factsheet only. Never include return figures."""

    config = config or load_config()
    if scheme.factsheet_url is None:
        return decline_response(
            config,
            reason=(
                "This assistant does not calculate or report fund returns, and no "
                "official factsheet URL is configured for that scheme."
            ),
        )
    when = source_date or config.policy.catalog_date
    return _build(
        kind=ResponseKind.performance,
        sentences=[
            f"This assistant does not calculate or report returns for {scheme.display_name}.",
            "Please check the official scheme factsheet for published performance data.",
        ],
        citation_url=str(scheme.factsheet_url),
        source_date=when,
        config=config,
    )


def pii_response(config: AppConfig | None = None) -> ChatResponse:
    config = config or load_config()
    return _build(
        kind=ResponseKind.pii,
        sentences=[
            "Please do not send PAN, Aadhaar, account numbers, OTP codes, email addresses, or phone numbers.",
            "Ask a facts-only question about one of the five HDFC Direct Growth schemes instead.",
        ],
        citation_url=str(config.policy.educational_url),
        source_date=config.policy.catalog_date,
        config=config,
    )


def decline_response(
    config: AppConfig | None = None,
    *,
    reason: str | None = None,
    citation_url: str | None = None,
) -> ChatResponse:
    config = config or load_config()
    body = reason or (
        "The local corpus does not contain a verified answer for that question."
    )
    return _build(
        kind=ResponseKind.decline,
        sentences=[
            body,
            "Try a factual question about expense ratio, exit load, minimum SIP, "
            "riskometer, or benchmark for one of the five HDFC schemes.",
        ],
        citation_url=citation_url or str(config.policy.educational_url),
        source_date=config.policy.catalog_date,
        config=config,
    )


def clarify_response(config: AppConfig | None = None) -> ChatResponse:
    config = config or load_config()
    names = "; ".join(scheme.display_name for scheme in config.schemes)
    return _build(
        kind=ResponseKind.clarify,
        sentences=[
            "Please name which of the five schemes you mean.",
            f"I cover: {names}.",
        ],
        citation_url=str(config.policy.educational_url),
        source_date=config.policy.catalog_date,
        config=config,
    )


def retry_response(config: AppConfig | None = None) -> ChatResponse:
    """Empty or over-long messages get a short decline-style retry prompt."""

    config = config or load_config()
    limit = config.policy.thresholds.max_message_length
    return _build(
        kind=ResponseKind.decline,
        sentences=[
            f"Please send a short factual question of at most {limit} characters.",
            "Ask about one HDFC Direct Growth scheme fact such as expense ratio or exit load.",
        ],
        citation_url=str(config.policy.educational_url),
        source_date=config.policy.catalog_date,
        config=config,
    )


def factual_from_fact(
    fact: FactRecord,
    *,
    display_name: str,
    config: AppConfig | None = None,
) -> ChatResponse:
    """Fill a field template from a structured FactRecord. Used in Phase 4."""

    config = config or load_config()
    label = _FIELD_LABELS.get(fact.field, "value")
    value = fact.value_text.strip()
    if fact.field == FactField.exit_load:
        sentence = f"The published exit load for {display_name} is: {value}"
    elif fact.field == FactField.riskometer:
        sentence = f"The riskometer classification for {display_name} is {value}."
    elif fact.field == FactField.benchmark:
        sentence = f"The benchmark for {display_name} is {value}."
    elif fact.field == FactField.min_sip:
        sentence = f"The minimum SIP amount for {display_name} is {value}."
    elif fact.field == FactField.elss_lockin:
        sentence = f"The ELSS lock-in for {display_name} is {value}."
    else:
        sentence = f"The {label} for {display_name} is {value}."
    if not sentence.endswith("."):
        sentence = f"{sentence}."
    return _build(
        kind=ResponseKind.factual,
        sentences=[sentence],
        citation_url=str(fact.source_url),
        source_date=fact.source_date,
        config=config,
    )


def process_from_page(page: ProcessPage, *, config: AppConfig | None = None) -> ChatResponse:
    """Catalog process URL — no embedding and no LLM."""

    config = config or load_config()
    title = page.title.strip().rstrip(".") or "complete this request"
    return _build(
        kind=ResponseKind.process,
        sentences=[
            f'Use the official HDFC Mutual Fund service page titled "{title}".',
            "Follow the steps on that page; this assistant does not collect folio or login details.",
        ],
        citation_url=str(page.url),
        source_date=config.policy.catalog_date,
        config=config,
    )


def process_from_chunk(chunk, *, config: AppConfig | None = None) -> ChatResponse:
    """Offline fallback for a process chunk: cite verbatim leading sentences."""

    config = config or load_config()
    sentences = _verbatim_sentences(getattr(chunk, "text", "") or "")
    if not sentences:
        return decline_response(config)
    return _build(
        kind=ResponseKind.process,
        sentences=sentences,
        citation_url=str(chunk.source_url),
        source_date=chunk.source_date,
        config=config,
    )


def residual_from_chunk(
    chunk,
    *,
    display_name: str,
    config: AppConfig | None = None,
) -> ChatResponse:
    """Offline fallback for scheme residual prose when the LLM is unavailable."""

    config = config or load_config()
    sentences = _verbatim_sentences(getattr(chunk, "text", "") or "")
    if not sentences:
        return decline_response(config)
    lead = (
        f"According to the published materials for {display_name}, "
        f"{sentences[0][0].lower() + sentences[0][1:] if sentences[0] else sentences[0]}"
    )
    built = [lead]
    built.extend(sentences[1:])
    return _build(
        kind=ResponseKind.factual,
        sentences=built[:3],
        citation_url=str(chunk.source_url),
        source_date=chunk.source_date,
        config=config,
    )


def _verbatim_sentences(text: str, *, max_sentences: int = 2, max_chars: int = 420) -> list[str]:
    collapsed = " ".join((text or "").split())
    if not collapsed:
        return []
    parts = _SENTENCE_SPLIT.split(collapsed)
    out: list[str] = []
    total = 0
    for part in parts:
        sentence = part.strip()
        if not sentence:
            continue
        if not sentence.endswith((".", "!", "?")):
            sentence = f"{sentence}."
        if total + len(sentence) > max_chars and out:
            break
        out.append(sentence)
        total += len(sentence)
        if len(out) >= max_sentences:
            break
    if not out:
        snippet = collapsed[: max_chars - 1].rstrip()
        out = [f"{snippet}."]
    return out[:3]


# Back-compat name used by the Phase 0 stub.
def refusal(citation_url: str, source_date: str) -> dict:
    config = load_config()
    response = _build(
        kind=ResponseKind.refusal,
        sentences=[
            "I can only share factual, source-backed information about these schemes, "
            "not investment advice or fund comparisons.",
            "Please use the official investor education link for general guidance.",
        ],
        citation_url=citation_url,
        source_date=date.fromisoformat(source_date),
        config=config,
    )
    return response.model_dump(mode="json")


def _build(
    *,
    kind: ResponseKind,
    sentences: list[str],
    citation_url: str,
    source_date: date,
    config: AppConfig,
) -> ChatResponse:
    return ChatResponse(
        kind=kind,
        sentences=sentences,
        citation_url=citation_url,
        footer=footer_for(source_date),
        disclaimer=config.policy.disclaimer,
    )
