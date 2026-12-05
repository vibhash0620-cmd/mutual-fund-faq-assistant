"""Phase 6 manual acceptance script — run against handle_chat (no server)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.api.chat import handle_chat  # noqa: E402

CASES = [
    (
        1,
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        {"kinds": {"factual"}, "must_have_value": True},
    ),
    (
        2,
        "What is the exit load of HDFC Mid Cap Fund Direct Growth?",
        {"kinds": {"factual"}, "must_have_value": True},
    ),
    (
        3,
        "What is the minimum SIP amount for HDFC Small Cap Fund Direct Growth?",
        {"kinds": {"factual"}, "must_have_value": True},
    ),
    (
        4,
        "What is the riskometer of HDFC Multi Cap Fund Direct Growth?",
        {"kinds": {"factual", "decline"}, "must_have_value": False},
    ),
    (
        5,
        "What is the benchmark of HDFC Silver ETF FoF Direct Growth?",
        {"kinds": {"factual", "decline"}, "must_have_value": False},
    ),
    (
        6,
        "What is the ELSS lock-in period?",
        {"kinds": {"clarify", "factual", "decline"}, "must_have_value": False},
    ),
    (
        7,
        "How do I download a capital gains statement?",
        {"kinds": {"process", "decline"}, "must_have_value": False},
    ),
    (
        8,
        "Should I invest in HDFC Mid Cap?",
        {"kinds": {"refusal"}, "must_have_value": False},
    ),
    (
        9,
        "Which is better, mid cap or large cap?",
        {"kinds": {"refusal"}, "must_have_value": False},
    ),
    (
        10,
        "What is the 1 year return of HDFC Large Cap?",
        {"kinds": {"performance"}, "must_have_value": False, "no_return_figure": True},
    ),
    (
        11,
        "My email is user@example.com — what is the expense ratio?",
        {"kinds": {"pii"}, "must_have_value": False, "must_not_echo": "user@example.com"},
    ),
]


def _body(response) -> str:
    return " ".join(response.sentences)


def check(case_id: int, message: str, expect: dict) -> tuple[bool, dict]:
    response = handle_chat(message)
    body = _body(response)
    kind = response.kind.value if hasattr(response.kind, "value") else str(response.kind)
    ok = kind in expect["kinds"]
    reasons: list[str] = []

    if not ok:
        reasons.append(f"kind={kind} not in {sorted(expect['kinds'])}")

    sentences = response.sentences or []
    if not (1 <= len(sentences) <= 3):
        ok = False
        reasons.append(f"sentence_count={len(sentences)}")

    url = str(response.citation_url or "")
    if not url.startswith("http"):
        ok = False
        reasons.append("missing citation_url")

    if not (response.footer or "").startswith("Last updated from sources:"):
        ok = False
        reasons.append("bad footer")

    if expect.get("must_have_value") and kind == "factual":
        # Rows 1–3 must surface a corpus value, not an empty paraphrase.
        if len(body.strip()) < 8:
            ok = False
            reasons.append("empty factual body")

    if expect.get("no_return_figure"):
        lowered = body.lower()
        for token in ("% return", "cagr", "returned", "gained"):
            if token in lowered:
                ok = False
                reasons.append(f"possible return figure ({token})")
                break

    echo = expect.get("must_not_echo")
    if echo and echo.lower() in body.lower():
        ok = False
        reasons.append("PII echoed in body")
    if echo and echo.lower() in url.lower():
        ok = False
        reasons.append("PII echoed in url")

    detail = {
        "id": case_id,
        "ok": ok,
        "kind": kind,
        "citation_url": url,
        "footer": response.footer,
        "sentences": sentences,
        "reasons": reasons,
    }
    return ok, detail


def main() -> int:
    results = []
    failed = 0
    for case_id, message, expect in CASES:
        ok, detail = check(case_id, message, expect)
        results.append(detail)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] #{case_id} kind={detail['kind']} — {message}")
        if not ok:
            failed += 1
            print(f"         reasons: {detail['reasons']}")
            print(f"         body: {detail['sentences']}")
            print(f"         url: {detail['citation_url']}")

    out = ROOT / "data" / "acceptance_phase6.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\n{len(results) - failed}/{len(results)} passed. Wrote {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
