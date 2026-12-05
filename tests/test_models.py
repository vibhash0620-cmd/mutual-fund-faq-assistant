from datetime import date, datetime

import pytest
from pydantic import ValidationError

from src.models import ChatRequest, ChatResponse, FactRecord


def _response(**overrides: object) -> dict:
    payload = {
        "kind": "factual",
        "sentences": ["The expense ratio is 0.98%."],
        "citation_url": "https://www.hdfcfund.com/explore/mutual-funds/hdfc-large-cap-fund/direct",
        "footer": "Last updated from sources: 2026-12-04",
        "disclaimer": "Facts-only. No investment advice.",
    }
    payload.update(overrides)
    return payload


def test_chat_response_accepts_one_citation() -> None:
    response = ChatResponse.model_validate(_response())
    assert response.kind.value == "factual"
    assert len(response.sentences) == 1


def test_chat_response_rejects_four_sentences() -> None:
    with pytest.raises(ValidationError):
        ChatResponse.model_validate(
            _response(sentences=["One.", "Two.", "Three.", "Four."])
        )


def test_chat_response_rejects_a_second_url() -> None:
    with pytest.raises(ValidationError):
        ChatResponse.model_validate(
            _response(
                sentences=["See also https://www.sebi.gov.in/ for the factsheet."]
            )
        )


def test_chat_request_uses_policy_length() -> None:
    ChatRequest.model_validate({"message": "expense ratio"})
    with pytest.raises(ValidationError):
        ChatRequest.model_validate({"message": "a" * 501})


def test_fact_record_keeps_published_text() -> None:
    record = FactRecord.model_validate(
        {
            "scheme_id": "hdfc-large-cap-direct-growth",
            "field": "expense_ratio",
            "value_text": "0.98%",
            "value_num": 0.98,
            "unit": "percent",
            "source_url": "https://www.hdfcfund.com/explore/mutual-funds/hdfc-large-cap-fund/direct",
            "source_date": date(2026, 12, 4),
            "fetched_at": datetime(2026, 12, 4, 12, 0, 0),
            "confidence": 0.9,
        }
    )
    assert record.value_text == "0.98%"
    assert record.value_num == 0.98
