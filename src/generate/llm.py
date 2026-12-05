"""Grounded generation behind a Groq OpenAI-compatible interface.

Structured facts always use templates (zero LLM tokens). The model is only
called for residual / process chunk prose, with tight max_tokens and truncated
evidence so calls stay inside Groq free-tier budgets
(openai/gpt-oss-120b: 30 RPM, 8K TPM, 1K RPD, 200K TPD).
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from src.config_loader import load_config
from src.generate.templates import (
    factual_from_fact,
    process_from_chunk,
    process_from_page,
    residual_from_chunk,
)
from src.generate.validate import validate_generated, validate_response
from src.models import AppConfig, ChatResponse, ResponseKind, SchemeConfig
from src.retrieve.hybrid import Evidence

ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = ROOT / "config" / "prompts"

# Token budget knobs for Groq openai/gpt-oss-120b.
MAX_QUESTION_CHARS = 500
MAX_EVIDENCE_CHARS = 900
FACTUAL_MAX_TOKENS = 160
TIE_BREAK_MAX_TOKENS = 24
# Skip the LLM when offline template text is already short enough.
CHUNK_LLM_MIN_CHARS = 280


class LLMClient:
    """Vendor-neutral JSON completion client."""

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int | None = None,
    ) -> dict:
        raise NotImplementedError


class LLMError(RuntimeError):
    """Raised when the model is unreachable or returns unusable JSON."""


class OpenAICompatibleClient(LLMClient):
    """OpenAI-compatible chat client that requests a JSON object."""

    def __init__(self, *, api_key: str, base_url: str, model: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int | None = None,
    ) -> dict:
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover
            raise LLMError("openai package is not installed") from exc

        client = OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=self.timeout)
        kwargs: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        try:
            completion = client.chat.completions.create(**kwargs)
        except Exception as exc:  # pragma: no cover - network / vendor errors
            raise LLMError(str(exc)) from exc

        content = (completion.choices[0].message.content or "").strip()
        if not content:
            raise LLMError("empty model response")
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMError("model returned non-JSON") from exc
        if not isinstance(payload, dict):
            raise LLMError("model JSON was not an object")
        return payload


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover
        return
    load_dotenv(ROOT / ".env", override=False)


def client_from_env() -> LLMClient | None:
    """Return a live Groq client when LLM_API_KEY is set; otherwise None."""

    _load_dotenv()
    api_key = (os.getenv("LLM_API_KEY") or "").strip()
    if not api_key:
        return None
    base_url = (os.getenv("LLM_BASE_URL") or "https://api.groq.com/openai/v1").strip()
    model = (os.getenv("LLM_MODEL") or "openai/gpt-oss-120b").strip()
    return OpenAICompatibleClient(api_key=api_key, base_url=base_url, model=model)


def load_prompt(name: str) -> str:
    path = PROMPTS_DIR / name
    return path.read_text(encoding="utf-8").strip()


def tie_break_intent(message: str, *, llm: LLMClient | None = None) -> str | None:
    """Optional constrained label when rules are inconclusive. Fail → None.

    Disabled unless LLM_TIE_BREAK=1 so routine chat does not burn Groq RPM.
    """

    if llm is None:
        return None
    if (os.getenv("LLM_TIE_BREAK") or "").strip().lower() not in {"1", "true", "yes"}:
        return None
    system = load_prompt("system_refuse.txt")
    user = _clip(message, MAX_QUESTION_CHARS)
    try:
        payload = llm.complete_json(
            system=system,
            user=user,
            max_tokens=TIE_BREAK_MAX_TOKENS,
        )
    except (LLMError, NotImplementedError):
        return None
    label = str(payload.get("label") or "").strip().lower()
    allowed = {
        "advisory",
        "comparison",
        "performance",
        "process",
        "factual",
        "out_of_scope",
    }
    return label if label in allowed else None


def generate_answer(
    message: str,
    evidence: Evidence,
    *,
    scheme: SchemeConfig | None = None,
    config: AppConfig | None = None,
    llm: LLMClient | None = None,
) -> ChatResponse:
    """Turn evidence into a contract-shaped ChatResponse."""

    config = config or load_config()
    display_name = scheme.display_name if scheme is not None else "the scheme"

    if evidence.process_page is not None:
        return validate_response(process_from_page(evidence.process_page, config=config), config=config)

    if evidence.fact is not None:
        # All structured facts use templates — no Groq tokens on the FAQ path.
        return validate_response(
            factual_from_fact(evidence.fact, display_name=display_name, config=config),
            config=config,
        )

    assert evidence.chunk is not None
    chunk = evidence.chunk
    # Prefer the offline template for short chunks to save RPM/TPM.
    if llm is None or len((chunk.text or "").strip()) < CHUNK_LLM_MIN_CHARS:
        if chunk.topic == "process":
            return validate_response(process_from_chunk(chunk, config=config), config=config)
        return validate_response(
            residual_from_chunk(chunk, display_name=display_name, config=config),
            config=config,
        )

    drafted = _llm_from_chunk(message, chunk.text, str(chunk.source_url), chunk.source_date, llm=llm)
    if drafted is not None:
        kind = ResponseKind.process if chunk.topic == "process" else ResponseKind.factual
        return validate_generated(
            sentences=drafted["sentences"],
            citation_url=chunk.source_url,
            source_date=chunk.source_date,
            kind=kind,
            config=config,
        )
    if chunk.topic == "process":
        return validate_response(process_from_chunk(chunk, config=config), config=config)
    return validate_response(
        residual_from_chunk(chunk, display_name=display_name, config=config),
        config=config,
    )


def _llm_from_chunk(
    message: str,
    text: str,
    citation_url: str,
    source_date: date,
    *,
    llm: LLMClient,
) -> dict | None:
    evidence_block = (
        f"evidence: {_clip(text, MAX_EVIDENCE_CHARS)}\n"
        f"citation_url: {citation_url}\n"
        f"source_date: {source_date.isoformat()}"
    )
    return _call_factual_llm(message, evidence_block, llm=llm)


def _call_factual_llm(message: str, evidence_block: str, *, llm: LLMClient) -> dict | None:
    system = load_prompt("system_factual.txt")
    user = (
        f"Q: {_clip(message, MAX_QUESTION_CHARS)}\n"
        f"{evidence_block}\n"
        "JSON only."
    )
    try:
        payload = llm.complete_json(
            system=system,
            user=user,
            max_tokens=FACTUAL_MAX_TOKENS,
        )
    except (LLMError, NotImplementedError):
        return None
    sentences = payload.get("sentences")
    if not isinstance(sentences, list) or not sentences:
        return None
    cleaned = [str(item).strip() for item in sentences if str(item).strip()]
    if not (1 <= len(cleaned) <= 3):
        return None
    return {"sentences": cleaned}


def _clip(text: str, limit: int) -> str:
    value = " ".join((text or "").split())
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"
