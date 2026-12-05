from src.config_loader import load_config
from src.generate.templates import pii_response
from src.policy.gate import run_policy
from src.policy.pii import contains_pii, pii_hit_label


def test_detects_pan_like_token() -> None:
    message = "My PAN is ABCDE1234F, what is the expense ratio?"
    assert contains_pii(message) is True
    assert pii_hit_label(message) == "pan"


def test_detects_email_and_phone() -> None:
    assert contains_pii("email me at user@example.com") is True
    assert pii_hit_label("email me at user@example.com") == "email"
    assert contains_pii("call 9876543210 please") is True
    assert pii_hit_label("call 9876543210 please") == "phone"


def test_detects_aadhaar_otp_and_account() -> None:
    assert pii_hit_label("Aadhaar 1234 5678 9012") == "aadhaar"
    assert pii_hit_label("my otp is 482913") == "otp"
    assert pii_hit_label("folio 123456789012345") == "account"


def test_clean_fact_question_is_not_pii() -> None:
    assert contains_pii("What is the expense ratio of HDFC Large Cap?") is False
    assert pii_hit_label("What is the expense ratio of HDFC Large Cap?") is None


def test_pii_gate_returns_education_url_and_never_echoes_pan() -> None:
    pan = "ABCDE1234F"
    message = f"Please use {pan} for my folio question"
    outcome = run_policy(message)
    assert outcome.response is not None
    assert outcome.response.kind.value == "pii"
    assert str(outcome.response.citation_url) == str(load_config().policy.educational_url)
    blob = " ".join(outcome.response.sentences) + outcome.response.footer
    assert pan not in blob
    assert pan not in pii_response().model_dump_json()
