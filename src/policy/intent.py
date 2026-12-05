"""Classify a question before any retrieval.

Rules only in this phase. Order matters: advisory and comparison refuse
before factual keywords, and performance wins over factual so return
questions never look up a number.
"""

from __future__ import annotations

import re
from enum import Enum


class Intent(str, Enum):
    advisory = "advisory"
    comparison = "comparison"
    performance = "performance"
    process = "process"
    factual = "factual"
    out_of_scope = "out_of_scope"
    unknown = "unknown"


# Advisory / recommendation signals.
_ADVISORY = re.compile(
    r"\b(?:"
    r"should\s+i|"
    r"shall\s+i|"
    r"recommend(?:ation|ed|s)?|"
    r"worth\s+investing|"
    r"good\s+fund|"
    r"bad\s+fund|"
    r"buy|"
    r"sell|"
    r"invest\s+in\b|"
    r"go\s+for|"
    r"is\s+it\s+safe|"
    r"suitable\s+for\s+me"
    r")\b",
    re.IGNORECASE,
)

# Comparison / ranking signals.
_COMPARISON = re.compile(
    r"(?:"
    r"\bwhich\s+is\s+better\b|"
    r"\bbetter\s+than\b|"
    r"\bbest\s+fund\b|"
    r"\btop\s+fund\b|"
    r"\brank(?:ing|ed|s)?\b|"
    r"\bcompare\b|"
    r"\bcomparison\b|"
    r"\bvs\.?\b|"
    r"\bversus\b|"
    r"\bor\b.{0,40}\b(?:better|best)\b"
    r")",
    re.IGNORECASE,
)

# Performance / returns — before factual so "1 year return" never retrieves.
_PERFORMANCE = re.compile(
    r"(?:"
    r"\b(?:cagr|returns?|nav\s+performance|performance)\b|"
    r"\bbeat(?:s|ing)?\s+(?:the\s+)?benchmark\b|"
    r"\b(?:1|3|5)\s*(?:y|yr|year)s?\b|"
    r"\b(?:one|three|five)[\s-]+year\s+return\b|"
    r"\bhow\s+much\s+(?:did|has|have)\b.{0,30}\breturn"
    r")",
    re.IGNORECASE,
)

# Process / statement download.
_PROCESS = re.compile(
    r"(?:"
    r"\b(?:download|request|get|generate)\b.{0,40}\b(?:statement|report)\b|"
    r"\b(?:account|consolidated)\s+statement\b|"
    r"\bcapital\s+gains?\s+(?:statement|report)\b|"
    r"\bhow\s+(?:do\s+i|to)\s+download\b"
    r")",
    re.IGNORECASE,
)

# Structured FAQ fields.
_FACTUAL = re.compile(
    r"(?:"
    r"\bexpense\s+ratio\b|"
    r"\bter\b|"
    r"\bexit\s+loads?\b|"
    r"\b(?:min(?:imum)?\s+)?sip\b|"
    r"\bminimum\s+(?:investment|amount)\b|"
    r"\briskometer\b|"
    r"\brisk\s+(?:level|category|o[\s-]?meter)\b|"
    r"\bbenchmark\b|"
    r"\block[\s-]?ins?\b|"
    r"\belss\b"
    r")",
    re.IGNORECASE,
)

# Other AMCs and clearly out-of-corpus product topics.
_OTHER_AMC = re.compile(
    r"\b(?:"
    r"sbi|"
    r"icici|"
    r"nippon|"
    r"uti|"
    r"axis|"
    r"kotak|"
    r"dsp|"
    r"mirae|"
    r"parag\s*parikh|"
    r"ppfas|"
    r"franklin|"
    r"aditya\s+birla|"
    r"birla\s+sun\s+life|"
    r"tata\s+mutual|"
    r"motilal|"
    r"quant\s+mutual|"
    r"navi\s+mutual|"
    r"groww\s+mutual"
    r")\b",
    re.IGNORECASE,
)

_OUT_OF_SCOPE_TOPIC = re.compile(
    r"(?:"
    r"\btax\s+planning\b|"
    r"\bincome\s+tax\b|"
    r"\bsection\s+80c\b|"
    r"\bstocks?\b|"
    r"\bshares?\b|"
    r"\binsurance\b|"
    r"\blic\b|"
    r"\bfixed\s+deposit\b|"
    r"\bcrypto(?:currency)?\b"
    r")",
    re.IGNORECASE,
)


def classify_intent(message: str) -> Intent:
    """Return the first matching intent label. Unknown becomes decline later."""

    text = " ".join((message or "").split())
    if not text:
        return Intent.unknown

    if _ADVISORY.search(text):
        return Intent.advisory
    if _COMPARISON.search(text):
        return Intent.comparison
    if _PERFORMANCE.search(text):
        return Intent.performance
    if _PROCESS.search(text):
        return Intent.process
    # Other AMC names before factual so "SBI Bluechip expense ratio" declines.
    if _OTHER_AMC.search(text) or _OUT_OF_SCOPE_TOPIC.search(text):
        return Intent.out_of_scope
    if _FACTUAL.search(text):
        return Intent.factual
    return Intent.unknown
