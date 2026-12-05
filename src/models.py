"""Record and chat contracts. Shape checks live here; the full response validator is Phase 4."""

import re
from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

_URL_IN_TEXT = re.compile(r"https?://", re.IGNORECASE)
_FOOTER = re.compile(r"^Last updated from sources: \d{4}-\d{2}-\d{2}$")


class FactField(str, Enum):
    expense_ratio = "expense_ratio"
    exit_load = "exit_load"
    min_sip = "min_sip"
    elss_lockin = "elss_lockin"
    riskometer = "riskometer"
    benchmark = "benchmark"
    other = "other"


class ChunkTopic(str, Enum):
    fact = "fact"
    process = "process"
    general = "general"


class ResponseKind(str, Enum):
    factual = "factual"
    process = "process"
    performance = "performance"
    refusal = "refusal"
    decline = "decline"
    pii = "pii"
    clarify = "clarify"


class FactRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheme_id: str = Field(min_length=1)
    field: FactField
    value_text: str = Field(min_length=1)
    value_num: float | None = None
    unit: str | None = None
    source_url: HttpUrl
    source_date: date
    fetched_at: datetime
    confidence: float = Field(ge=0, le=1)


class ChunkRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(min_length=1)
    scheme_id: str | None = None
    topic: ChunkTopic
    source_url: HttpUrl
    source_date: date
    fetched_at: datetime
    text: str = Field(min_length=1)


class SchemeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheme_id: str = Field(min_length=1)
    display_name: str = Field(min_length=1)
    groww_url: HttpUrl
    factsheet_url: HttpUrl | None = None
    aliases: list[str] = Field(min_length=1)


class ProcessPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheme_id: None = None
    topic: str = Field(min_length=1)
    title: str = Field(min_length=1)
    url: HttpUrl


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_confidence: float = Field(gt=0, le=1)
    chunk_similarity: float = Field(gt=0, le=1)
    max_message_length: int = Field(ge=1)


class CitationAllowlist(BaseModel):
    model_config = ConfigDict(extra="forbid")

    groww_urls: list[HttpUrl] = Field(min_length=1)
    domains: list[str] = Field(min_length=1)


class PolicyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disclaimer: str = Field(min_length=1)
    catalog_date: date
    example_questions: list[str] = Field(min_length=3, max_length=3)
    educational_url: HttpUrl
    process_pages: list[ProcessPage] = Field(min_length=1)
    banned_phrases: list[str] = Field(min_length=1)
    thresholds: Thresholds
    citation_allowlist: CitationAllowlist


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schemes: tuple[SchemeConfig, ...]
    policy: PolicyConfig


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str

    @field_validator("message")
    @classmethod
    def within_policy_limit(cls, value: str) -> str:
        from src.config_loader import load_config

        limit = load_config().policy.thresholds.max_message_length
        if len(value) > limit:
            raise ValueError(f"message exceeds {limit} characters")
        return value


class ChatResponse(BaseModel):
    """Shape contract: 1–3 sentences and exactly one citation URL."""

    model_config = ConfigDict(extra="forbid")

    kind: ResponseKind
    sentences: list[str] = Field(min_length=1, max_length=3)
    citation_url: HttpUrl
    footer: str
    disclaimer: str

    @field_validator("sentences")
    @classmethod
    def sentences_are_non_empty(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for sentence in value:
            text = sentence.strip()
            if not text:
                raise ValueError("sentence is empty")
            cleaned.append(text)
        return cleaned

    @field_validator("footer")
    @classmethod
    def footer_has_source_date(cls, value: str) -> str:
        if not _FOOTER.fullmatch(value):
            raise ValueError("footer must be 'Last updated from sources: YYYY-MM-DD'")
        return value

    @field_validator("disclaimer")
    @classmethod
    def disclaimer_matches_policy(cls, value: str) -> str:
        from src.config_loader import load_config

        expected = load_config().policy.disclaimer
        if value != expected:
            raise ValueError("disclaimer does not match policy")
        return value

    @model_validator(mode="after")
    def single_citation(self) -> "ChatResponse":
        for sentence in self.sentences:
            if _URL_IN_TEXT.search(sentence):
                raise ValueError("sentences must not contain a URL")
        return self
