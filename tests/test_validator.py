from datetime import date

from src.config_loader import load_config
from src.generate.templates import footer_for
from src.generate.validate import citation_allowed, validate_response
from src.models import ChatResponse, ResponseKind


def _response(**overrides) -> ChatResponse:
    config = load_config()
    base = dict(
        kind=ResponseKind.factual,
        sentences=["The expense ratio is 0.98%."],
        citation_url=str(config.schemes[0].groww_url),
        footer=footer_for(date(2026, 10, 31)),
        disclaimer=config.policy.disclaimer,
    )
    base.update(overrides)
    return ChatResponse(**base)


def test_citation_allowlist() -> None:
    config = load_config()
    assert citation_allowed(str(config.schemes[0].groww_url), config)
    assert citation_allowed(str(config.schemes[0].factsheet_url), config)
    assert not citation_allowed("https://evil.example/phish", config)


def test_four_sentences_rejected() -> None:
    config = load_config()
    # Bypass ChatResponse constructor limits by validating a patched object path
    # through validate_generated-style failure: build then force via model_construct.
    bad = ChatResponse.model_construct(
        kind=ResponseKind.factual,
        sentences=["One.", "Two.", "Three.", "Four."],
        citation_url=config.schemes[0].groww_url,
        footer=footer_for(date(2026, 10, 31)),
        disclaimer=config.policy.disclaimer,
    )
    out = validate_response(bad, config=config)
    assert out.kind.value == "decline"


def test_two_urls_rejected() -> None:
    config = load_config()
    bad = ChatResponse.model_construct(
        kind=ResponseKind.factual,
        sentences=[f"See {config.schemes[0].groww_url} for details."],
        citation_url=config.schemes[0].groww_url,
        footer=footer_for(date(2026, 10, 31)),
        disclaimer=config.policy.disclaimer,
    )
    out = validate_response(bad, config=config)
    assert out.kind.value == "decline"


def test_banned_phrase_rejected() -> None:
    bad = _response(sentences=["I recommend this fund for long-term investors."])
    out = validate_response(bad)
    assert out.kind.value == "decline"


def test_off_allowlist_url_rejected() -> None:
    bad = ChatResponse.model_construct(
        kind=ResponseKind.factual,
        sentences=["The expense ratio is 0.98%."],
        citation_url="https://evil.example/phish",
        footer=footer_for(date(2026, 10, 31)),
        disclaimer=load_config().policy.disclaimer,
    )
    out = validate_response(bad)
    assert out.kind.value == "decline"


def test_valid_response_passes() -> None:
    good = _response()
    out = validate_response(good)
    assert out.kind.value == "factual"
    assert out.sentences == good.sentences
