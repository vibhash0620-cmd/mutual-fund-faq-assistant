"""Groq token-budget helpers stay small and fact paths skip the LLM."""

from datetime import date, datetime, timezone
from unittest.mock import MagicMock

from src.generate.llm import (
    FACTUAL_MAX_TOKENS,
    MAX_EVIDENCE_CHARS,
    generate_answer,
    tie_break_intent,
)
from src.models import FactField, FactRecord
from src.retrieve.hybrid import Evidence


def test_fact_path_never_calls_llm() -> None:
    llm = MagicMock()
    fact = FactRecord(
        scheme_id="hdfc-large-cap-direct-growth",
        field=FactField.expense_ratio,
        value_text="0.98%",
        value_num=0.98,
        unit="%",
        source_url="https://www.hdfcfund.com/explore/mutual-funds/hdfc-large-cap-fund/direct",
        source_date=date(2026, 10, 31),
        fetched_at=datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
        confidence=1.0,
    )
    response = generate_answer(
        "expense ratio?",
        Evidence(fact=fact),
        llm=llm,
    )
    assert response.kind.value == "factual"
    assert "0.98%" in response.sentences[0]
    llm.complete_json.assert_not_called()


def test_tie_break_off_by_default(monkeypatch) -> None:
    llm = MagicMock()
    monkeypatch.delenv("LLM_TIE_BREAK", raising=False)
    assert tie_break_intent("random unclear text", llm=llm) is None
    llm.complete_json.assert_not_called()


def test_budget_constants_are_tight() -> None:
    assert FACTUAL_MAX_TOKENS <= 200
    assert MAX_EVIDENCE_CHARS <= 1000
