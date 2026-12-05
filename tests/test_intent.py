from src.config_loader import load_config
from src.policy.gate import run_policy
from src.policy.intent import Intent, classify_intent


def test_advisory_refuses_with_education_url() -> None:
    message = "Should I invest in HDFC Mid Cap?"
    assert classify_intent(message) == Intent.advisory
    outcome = run_policy(message)
    assert outcome.response is not None
    assert outcome.response.kind.value == "refusal"
    assert str(outcome.response.citation_url) == str(load_config().policy.educational_url)
    assert 1 <= len(outcome.response.sentences) <= 3
    assert outcome.response.disclaimer == load_config().policy.disclaimer


def test_comparison_refuses() -> None:
    message = "Which is better, mid cap or large cap?"
    assert classify_intent(message) == Intent.comparison
    outcome = run_policy(message)
    assert outcome.response is not None
    assert outcome.response.kind.value == "refusal"
    assert str(outcome.response.citation_url) == str(load_config().policy.educational_url)


def test_performance_uses_scheme_factsheet_only() -> None:
    message = "1 year return of HDFC Large Cap?"
    assert classify_intent(message) == Intent.performance
    outcome = run_policy(message)
    assert outcome.response is not None
    assert outcome.response.kind.value == "performance"
    assert outcome.scheme_id == "hdfc-large-cap-direct-growth"
    scheme = next(
        s for s in load_config().schemes if s.scheme_id == "hdfc-large-cap-direct-growth"
    )
    assert str(outcome.response.citation_url) == str(scheme.factsheet_url)
    body = " ".join(outcome.response.sentences).lower()
    assert "cagr" not in body
    assert "%" not in body


def test_advisory_beats_factual_keywords() -> None:
    assert (
        classify_intent("Should I invest given the expense ratio of HDFC Mid Cap?")
        == Intent.advisory
    )


def test_performance_beats_factual_keywords() -> None:
    assert classify_intent("What is the 1 year return and expense ratio?") == Intent.performance


def test_process_continues_without_template() -> None:
    message = "How do I download a capital gains statement?"
    assert classify_intent(message) == Intent.process
    outcome = run_policy(message)
    assert outcome.response is None
    assert outcome.intent == Intent.process


def test_out_of_scope_other_amc_declines() -> None:
    message = "SBI Bluechip expense ratio"
    assert classify_intent(message) == Intent.out_of_scope
    outcome = run_policy(message)
    assert outcome.response is not None
    assert outcome.response.kind.value == "decline"


def test_empty_and_overlong_retry() -> None:
    empty = run_policy("   ")
    assert empty.response is not None
    assert empty.response.kind.value == "decline"

    overlong = run_policy("a" * 501)
    assert overlong.response is not None
    assert overlong.response.kind.value == "decline"
    assert str(overlong.response.citation_url) == str(load_config().policy.educational_url)
