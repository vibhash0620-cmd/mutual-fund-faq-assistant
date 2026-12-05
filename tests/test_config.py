from pathlib import Path

import pytest

from src.config_loader import (
    ROOT,
    ConfigError,
    load_config,
    policy_from_mapping,
    schemes_from_mapping,
)


def test_loader_returns_five_schemes_and_policy() -> None:
    first = load_config()
    second = load_config()
    assert first is second
    assert len(first.schemes) == 5
    assert first.policy.disclaimer == "Facts-only. No investment advice."
    assert len(first.policy.example_questions) == 3
    assert str(first.policy.educational_url).startswith("https://www.amfiindia.com/")
    assert all(page.scheme_id is None for page in first.policy.process_pages)
    assert first.policy.thresholds.max_message_length == 500
    assert len(first.policy.citation_allowlist.groww_urls) == 5


def test_each_scheme_has_display_name_and_a_short_alias() -> None:
    for scheme in load_config().schemes:
        assert scheme.display_name in scheme.aliases
        assert any(alias != scheme.display_name for alias in scheme.aliases)
        assert str(scheme.groww_url).startswith("https://groww.in/mutual-funds/")
        assert scheme.factsheet_url is not None


def test_missing_scheme_id_fails() -> None:
    with pytest.raises(ConfigError, match="missing scheme_id"):
        schemes_from_mapping(
            {
                "schemes": [
                    {
                        "display_name": "HDFC Mid Cap Fund – Direct Growth",
                        "groww_url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
                        "aliases": ["HDFC Mid Cap Fund – Direct Growth", "hdfc midcap"],
                    }
                ]
            }
        )


def test_missing_groww_url_fails() -> None:
    with pytest.raises(ConfigError, match="missing groww_url"):
        schemes_from_mapping(
            {
                "schemes": [
                    {
                        "scheme_id": "hdfc-mid-cap-direct-growth",
                        "display_name": "HDFC Mid Cap Fund – Direct Growth",
                        "aliases": ["HDFC Mid Cap Fund – Direct Growth", "hdfc midcap"],
                    }
                ]
            }
        )


def test_missing_educational_url_fails() -> None:
    raw = {
        "disclaimer": "Facts-only. No investment advice.",
        "catalog_date": "2026-12-04",
        "example_questions": ["one", "two", "three"],
        "process_pages": [
            {
                "scheme_id": None,
                "topic": "account_statement",
                "title": "Download account statement",
                "url": "https://www.hdfcfund.com/services/consolidated-account-statement",
            }
        ],
        "banned_phrases": ["recommend"],
        "thresholds": {
            "fact_confidence": 0.8,
            "chunk_similarity": 0.55,
            "max_message_length": 500,
        },
        "citation_allowlist": {
            "groww_urls": ["https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"],
            "domains": ["hdfcfund.com"],
        },
    }
    with pytest.raises(ConfigError, match="missing educational_url"):
        policy_from_mapping(raw)


def test_prompts_keep_refusal_copy_out_of_the_classifier() -> None:
    factual = (ROOT / "config" / "prompts" / "system_factual.txt").read_text(encoding="utf-8")
    refuse = (ROOT / "config" / "prompts" / "system_refuse.txt").read_text(encoding="utf-8")
    assert "facts-only" in factual.lower()
    assert "at most three sentences" in factual.lower()
    assert "do not answer the user" in refuse.lower()
    assert "I can only share factual" not in refuse
    assert Path(ROOT / "config" / "prompts" / "system_factual.txt").is_file()
