"""Chat orchestration: policy → retrieve → generate → validate."""

from __future__ import annotations

from pathlib import Path

from src.config_loader import load_config
from src.generate.llm import LLMClient, client_from_env, generate_answer, tie_break_intent
from src.generate.templates import decline_response, refusal_response
from src.generate.validate import validate_response
from src.ingest.index import Embedder
from src.models import AppConfig, ChatResponse, FactRecord, SchemeConfig
from src.policy.gate import PolicyOutcome, run_policy
from src.policy.intent import Intent
from src.retrieve.hybrid import retrieve


def handle_chat(
    message: str,
    *,
    config: AppConfig | None = None,
    llm: LLMClient | None = None,
    use_env_llm: bool = True,
    facts: list[FactRecord] | None = None,
    facts_path: Path | None = None,
    chroma_path: Path | None = None,
    embedder: Embedder | None = None,
    retriever=retrieve,
) -> ChatResponse:
    """Full Phase 4 pipeline. Policy short-circuits never call the retriever."""

    config = config or load_config()
    if llm is None and use_env_llm:
        llm = client_from_env()

    outcome = run_policy(message, config)
    if outcome.response is not None:
        return validate_response(outcome.response, config=config)

    intent = outcome.intent or Intent.unknown

    # Tie-breaker only when rules returned unknown with no scheme residual path.
    if intent == Intent.unknown and outcome.scheme_id is None:
        label = tie_break_intent(message, llm=llm)
        if label in {"advisory", "comparison"}:
            return validate_response(refusal_response(config), config=config)
        if label == "process":
            intent = Intent.process
        elif label == "factual":
            intent = Intent.factual
        else:
            return validate_response(decline_response(config), config=config)

    evidence = retriever(
        message=message,
        intent=intent.value,
        scheme_id=outcome.scheme_id,
        field=outcome.field,
        config=config,
        facts=facts,
        facts_path=facts_path,
        chroma_path=chroma_path,
        embedder=embedder,
    )
    if evidence is None:
        return validate_response(decline_response(config), config=config)

    scheme = _scheme_for(outcome.scheme_id, config)
    return generate_answer(
        message,
        evidence,
        scheme=scheme,
        config=config,
        llm=llm,
    )


def policy_only(message: str, config: AppConfig | None = None) -> PolicyOutcome:
    """Expose the Phase 3 gate for tests that assert retrieval is skipped."""

    return run_policy(message, config)


def _scheme_for(scheme_id: str | None, config: AppConfig) -> SchemeConfig | None:
    if not scheme_id:
        return None
    return next((s for s in config.schemes if s.scheme_id == scheme_id), None)
