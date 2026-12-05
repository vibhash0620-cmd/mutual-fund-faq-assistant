from src.config_loader import load_config
from src.models import FactField
from src.policy.gate import run_policy
from src.policy.intent import Intent, classify_intent
from src.retrieve.resolver import detect_field, resolve, resolve_scheme


def test_resolves_midcap_expense_ratio() -> None:
    message = "expense ratio of hdfc midcap"
    assert classify_intent(message) == Intent.factual
    result = resolve(message)
    assert result.scheme_id == "hdfc-mid-cap-direct-growth"
    assert result.field == FactField.expense_ratio
    assert resolve_scheme(message) == "hdfc-mid-cap-direct-growth"

    outcome = run_policy(message)
    assert outcome.response is None
    assert outcome.intent == Intent.factual
    assert outcome.scheme_id == "hdfc-mid-cap-direct-growth"
    assert outcome.field == FactField.expense_ratio


def test_missing_scheme_on_field_clarifies() -> None:
    message = "What is the expense ratio?"
    assert detect_field(message) == FactField.expense_ratio
    assert resolve_scheme(message) is None
    outcome = run_policy(message)
    assert outcome.response is not None
    assert outcome.response.kind.value == "clarify"
    body = " ".join(outcome.response.sentences)
    for scheme in load_config().schemes:
        assert scheme.display_name in body
    assert str(outcome.response.citation_url) == str(load_config().policy.educational_url)


def test_two_schemes_clarify_without_merge() -> None:
    message = "expense ratio of hdfc mid cap and hdfc small cap"
    result = resolve(message)
    assert set(result.scheme_ids) == {
        "hdfc-mid-cap-direct-growth",
        "hdfc-small-cap-direct-growth",
    }
    assert result.scheme_id is None
    assert result.needs_clarify is True
    outcome = run_policy(message)
    assert outcome.response is not None
    assert outcome.response.kind.value == "clarify"


def test_alias_normalization() -> None:
    assert resolve_scheme("HDFC Mid-Cap Fund Direct Growth") == "hdfc-mid-cap-direct-growth"
    assert resolve_scheme("hdfc largecap") == "hdfc-large-cap-direct-growth"
    assert resolve_scheme("silver etf fof") == "hdfc-silver-etf-fof-direct-growth"


def test_field_keywords() -> None:
    assert detect_field("What is the TER?") == FactField.expense_ratio
    assert detect_field("exit load please") == FactField.exit_load
    assert detect_field("minimum SIP amount") == FactField.min_sip
    assert detect_field("riskometer rating") == FactField.riskometer
    assert detect_field("which benchmark") == FactField.benchmark
    assert detect_field("ELSS lock-in period") == FactField.elss_lockin
