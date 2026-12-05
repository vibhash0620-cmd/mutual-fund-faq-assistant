"""Hard gate for the response contract. Never trust model-only compliance."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from src.config_loader import load_config
from src.generate.templates import decline_response, footer_for
from src.models import AppConfig, ChatResponse, ResponseKind, SchemeConfig

_URL_IN_TEXT = re.compile(r"https?://", re.IGNORECASE)
_BULLET_LIST = re.compile(r"(?m)^\s*[-*•]\s+\S")
_RETURN_FIGURE = re.compile(
    r"(?:"
    r"\bcagr\b|"
    r"\b\d+(?:\.\d+)?\s*%|"
    r"\b(?:1|3|5)\s*(?:y|yr|year)s?\s+return\b|"
    r"\breturns?\b.{0,20}\b\d"
    r")",
    re.IGNORECASE,
)


def citation_allowed(url: str, config: AppConfig | None = None) -> bool:
    """True when the URL is one of the five Groww paths or an allowlisted host."""

    config = config or load_config()
    raw = (url or "").strip()
    if not raw:
        return False
    normalized = raw.rstrip("/")
    allowed_groww = {str(item).rstrip("/") for item in config.policy.citation_allowlist.groww_urls}
    if normalized in allowed_groww:
        return True

    host = (urlparse(raw).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    for domain in config.policy.citation_allowlist.domains:
        needle = domain.lower().lstrip(".")
        if host == needle or host.endswith("." + needle):
            return True
    return False


def validate_response(
    response: ChatResponse,
    *,
    config: AppConfig | None = None,
    performance_scheme: SchemeConfig | None = None,
) -> ChatResponse:
    """Return the response unchanged, or replace it with the decline template."""

    config = config or load_config()
    try:
        _assert_valid(response, config=config, performance_scheme=performance_scheme)
        return response
    except ValueError:
        return decline_response(config)


def validate_generated(
    *,
    sentences: list[str],
    citation_url: str,
    source_date,
    kind: ResponseKind,
    config: AppConfig | None = None,
    performance_scheme: SchemeConfig | None = None,
) -> ChatResponse:
    """Build a ChatResponse from generator fields, then hard-validate."""

    config = config or load_config()
    try:
        candidate = ChatResponse(
            kind=kind,
            sentences=sentences,
            citation_url=citation_url,
            footer=footer_for(source_date),
            disclaimer=config.policy.disclaimer,
        )
    except Exception:
        return decline_response(config)
    return validate_response(
        candidate,
        config=config,
        performance_scheme=performance_scheme,
    )


def _assert_valid(
    response: ChatResponse,
    *,
    config: AppConfig,
    performance_scheme: SchemeConfig | None,
) -> None:
    if not (1 <= len(response.sentences) <= 3):
        raise ValueError("sentence count")
    body = " ".join(response.sentences)
    if _BULLET_LIST.search("\n".join(response.sentences)):
        raise ValueError("bullet list")
    for sentence in response.sentences:
        if _URL_IN_TEXT.search(sentence):
            raise ValueError("url in sentence")
    if not citation_allowed(str(response.citation_url), config):
        raise ValueError("citation not allowlisted")
    lowered = body.casefold()
    for phrase in config.policy.banned_phrases:
        if phrase.casefold() in lowered:
            raise ValueError("banned phrase")
    if response.kind == ResponseKind.performance:
        if _RETURN_FIGURE.search(body):
            raise ValueError("return figure")
        # When a scheme is supplied (LLM path), citation must be that factsheet.
        # Template short-circuits already cite the configured factsheet URL.
        if performance_scheme is not None:
            if performance_scheme.factsheet_url is None:
                raise ValueError("performance scheme missing")
            if str(response.citation_url).rstrip("/") != str(
                performance_scheme.factsheet_url
            ).rstrip("/"):
                raise ValueError("performance citation")
