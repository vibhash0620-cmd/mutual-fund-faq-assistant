"""Thin policy pipeline: length → PII → intent → finished template or continue.

No LLM and no vector store. Factual and process intents that need retrieval
return with response=None so Phase 4 can continue.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.config_loader import load_config
from src.generate.templates import (
    clarify_response,
    decline_response,
    performance_response,
    pii_response,
    refusal_response,
    retry_response,
)
from src.models import AppConfig, ChatResponse, FactField
from src.policy.intent import Intent, classify_intent
from src.policy.pii import contains_pii
from src.retrieve.resolver import ResolveResult, resolve


@dataclass(frozen=True)
class PolicyOutcome:
    """Finished ChatResponse, or continue signals for factual / process."""

    response: ChatResponse | None
    intent: Intent | None = None
    scheme_id: str | None = None
    field: FactField | None = None
    resolution: ResolveResult | None = None


def run_policy(message: str, config: AppConfig | None = None) -> PolicyOutcome:
    """Apply Phase 3 gates. Never logs or returns raw PII tokens."""

    config = config or load_config()
    text = message if isinstance(message, str) else ""
    stripped = text.strip()
    limit = config.policy.thresholds.max_message_length

    if not stripped or len(text) > limit:
        return PolicyOutcome(response=retry_response(config), intent=Intent.unknown)

    if contains_pii(stripped):
        return PolicyOutcome(response=pii_response(config))

    intent = classify_intent(stripped)

    if intent in {Intent.advisory, Intent.comparison}:
        return PolicyOutcome(response=refusal_response(config), intent=intent)

    if intent == Intent.performance:
        resolution = resolve(stripped, config)
        if resolution.scheme_id is None:
            return PolicyOutcome(
                response=clarify_response(config),
                intent=intent,
                resolution=resolution,
            )
        scheme = next(s for s in config.schemes if s.scheme_id == resolution.scheme_id)
        return PolicyOutcome(
            response=performance_response(scheme, config=config),
            intent=intent,
            scheme_id=resolution.scheme_id,
            resolution=resolution,
        )

    if intent == Intent.out_of_scope:
        return PolicyOutcome(response=decline_response(config), intent=intent)

    if intent == Intent.process:
        # Retrieval / catalog happens in Phase 4. Scheme filter is optional.
        resolution = resolve(stripped, config)
        return PolicyOutcome(
            response=None,
            intent=intent,
            scheme_id=resolution.scheme_id,
            field=resolution.field,
            resolution=resolution,
        )

    if intent == Intent.unknown:
        # Scheme residual how-to (no field keyword) continues to Phase 4 vector search.
        resolution = resolve(stripped, config)
        if resolution.needs_clarify:
            return PolicyOutcome(
                response=clarify_response(config),
                intent=intent,
                field=resolution.field,
                resolution=resolution,
            )
        if resolution.scheme_id is not None:
            return PolicyOutcome(
                response=None,
                intent=intent,
                scheme_id=resolution.scheme_id,
                field=resolution.field,
                resolution=resolution,
            )
        # Optional LLM tie-breaker runs in Phase 4 when still open; default decline.
        return PolicyOutcome(response=None, intent=intent, resolution=resolution)

    # factual
    resolution = resolve(stripped, config)
    if resolution.needs_clarify or (
        resolution.field is not None and resolution.scheme_id is None
    ):
        return PolicyOutcome(
            response=clarify_response(config),
            intent=intent,
            field=resolution.field,
            resolution=resolution,
        )
    if resolution.field is None and resolution.scheme_id is None:
        return PolicyOutcome(response=decline_response(config), intent=intent)

    return PolicyOutcome(
        response=None,
        intent=intent,
        scheme_id=resolution.scheme_id,
        field=resolution.field,
        resolution=resolution,
    )
