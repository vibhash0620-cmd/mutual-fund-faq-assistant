from datetime import date, datetime, timezone

from src.config_loader import load_config
from src.generate.templates import (
    decline_response,
    factual_from_fact,
    footer_for,
    performance_response,
    refusal_response,
)
from src.models import FactField, FactRecord


def test_footer_helper() -> None:
    assert footer_for(date(2026, 12, 4)) == "Last updated from sources: 2026-12-04"


def test_refusal_and_decline_shape() -> None:
    for response in (refusal_response(), decline_response()):
        assert 1 <= len(response.sentences) <= 3
        assert response.footer.startswith("Last updated from sources: ")
        assert response.disclaimer == load_config().policy.disclaimer
        for sentence in response.sentences:
            assert "http://" not in sentence.lower()
            assert "https://" not in sentence.lower()


def test_factual_template_from_fact() -> None:
    config = load_config()
    scheme = config.schemes[2]  # large cap in yaml order may vary; look up
    scheme = next(s for s in config.schemes if s.scheme_id == "hdfc-large-cap-direct-growth")
    fact = FactRecord(
        scheme_id=scheme.scheme_id,
        field=FactField.expense_ratio,
        value_text="0.98%",
        value_num=0.98,
        unit="%",
        source_url=str(scheme.factsheet_url),
        source_date=date(2026, 10, 31),
        fetched_at=datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
        confidence=1.0,
    )
    response = factual_from_fact(fact, display_name=scheme.display_name)
    assert response.kind.value == "factual"
    assert "0.98%" in response.sentences[0]
    assert str(response.citation_url) == str(scheme.factsheet_url)
    assert response.footer == "Last updated from sources: 2026-10-31"


def test_performance_template_has_no_return_figure() -> None:
    scheme = next(
        s for s in load_config().schemes if s.scheme_id == "hdfc-mid-cap-direct-growth"
    )
    response = performance_response(scheme)
    assert response.kind.value == "performance"
    assert str(response.citation_url) == str(scheme.factsheet_url)
    assert "19.30" not in " ".join(response.sentences)
