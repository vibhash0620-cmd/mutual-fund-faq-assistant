# Architecture: Mutual Fund FAQ Assistant (Facts-Only RAG)

This document is the build blueprint for the Rag project. It implements [problemStatement.md](./problemStatement.md): a **lightweight, facts-only** FAQ assistant over **five HDFC Mutual Fund Direct Growth schemes**, with Groww as product context and official AMC / AMFI / SEBI sources as the compliance baseline.

**Design motto (from the brief):** accuracy over intelligence.

---

## 1. Goals and Non-Goals

### 1.1 Goals

| Goal | Architectural consequence |
|------|---------------------------|
| Answer only verifiable scheme facts | Prefer **structured facts** extracted at ingest time; use the LLM to **phrase**, not to invent numbers |
| Stay inside a curated corpus | Closed corpus of 5 schemes; retrieval is filtered by `scheme_id` when the query names a fund |
| Exactly one citation, ≤ 3 sentences, dated footer | **Response contract enforced in code**, not only in the prompt |
| Refuse advice / comparisons | Deterministic **intent router** before retrieval |
| Performance queries → official factsheet only | Dedicated response path; no return math |
| No PII | Stateless queries; PII detector; no user accounts |
| Minimal UI | Single-page chat with welcome, 3 examples, always-visible disclaimer |

### 1.2 Non-Goals

- Multi-AMC coverage, live market data, or portfolio tracking
- Ranking funds, computing CAGR / returns, or “which is better”
- User identity, chat history persistence, or KYC fields
- Autonomous web search at query time (answers come from the local corpus plus a small static official-link catalog)

---

## 2. High-Level System

The product is a **closed-corpus RAG service** with a **policy layer** in front of generation.

```mermaid
flowchart LR
  subgraph Client
    UI["Minimal chat UI"]
  end

  subgraph API["Application layer"]
    GW["API gateway"]
    PII["PII gate"]
    IR["Intent router"]
  end

  subgraph RAG["Grounded answer path"]
    RET["Retriever"]
    FACTS[(Structured facts)]
    VEC[(Chunk index)]
    GEN["Constrained generator"]
    FMT["Response formatter"]
  end

  subgraph Policy["Fixed policy paths"]
    REF["Refusal templates"]
    FS["Factsheet-only replies"]
    EDU["AMFI / SEBI links"]
  end

  UI --> GW --> PII --> IR
  IR -->|factual / process| RET
  RET --> FACTS
  RET --> VEC
  RET --> GEN --> FMT --> UI
  IR -->|advisory / comparison| REF --> EDU --> UI
  IR -->|performance| FS --> UI
  IR -->|PII / out of scope| REF --> UI
```

**Two stores, one answer:**

1. **Structured facts store** — canonical values (expense ratio, exit load, min SIP, riskometer, benchmark, lock-in) extracted during ingest. This is the primary source for FAQ fields.
2. **Chunk index** — short text passages for process questions (statements, capital-gains reports) and residual context.

The generator may **only** use retrieved rows/chunks. If retrieval confidence is low, the system declines rather than guessing.

---

## 3. Recommended Stack (Lightweight)

Chosen so a small team can run locally with no extra infrastructure.

| Layer | Choice | Why |
|-------|--------|-----|
| Language | Python 3.11+ | RAG / scraping / LLM SDKs |
| API | FastAPI | Small surface: `POST /chat`, `GET /health` |
| UI | Static HTML + vanilla JS served by FastAPI, **or** Streamlit | Meets “minimal UI”; Streamlit is faster to ship, static HTML is easier to style as a Groww-like chat |
| Ingest HTTP | `httpx` + HTML parser (`selectolax` or BeautifulSoup) | Fetch the five Groww URLs and linked official PDFs |
| Fact extraction | Schema-driven parsers + optional LLM extraction **validated against schema** | Numbers must survive a type/range check |
| Embeddings | Local `sentence-transformers` (e.g. `all-MiniLM-L6-v2`) | No PII leaves the machine for embedding; corpus is tiny |
| Vector store | Chroma (persistent local dir) or FAISS | Lightweight, file-backed |
| Keyword / filter | Scheme alias map + metadata filter | Stops “HDFC Mid Cap” answers leaking into Small Cap |
| LLM | Pluggable: OpenAI-compatible or Gemini; JSON mode | Used for intent assist (optional) and phrasing grounded answers |
| Config | `.env` + `config/schemes.yaml` + `config/policy.yaml` | URLs, aliases, educational links, factsheet URLs |

Swap the LLM vendor without changing the response contract. The app never trusts free-form model text.

---

## 4. Logical Components

```mermaid
flowchart TB
  subgraph Ingest["Ingest pipeline (offline / on-demand refresh)"]
    FETCH["Fetcher"]
    PARSE["HTML / PDF parser"]
    EXTRACT["Fact extractor"]
    CHUNK["Chunker"]
    WRITE["Index writer"]
  end

  subgraph Runtime["Runtime (per user message)"]
    GATE["PII + length gate"]
    ROUTE["Intent + scheme resolver"]
    RET2["Hybrid retriever"]
    GEN2["JSON generator"]
    VAL["Contract validator"]
  end

  FETCH --> PARSE --> EXTRACT --> WRITE
  PARSE --> CHUNK --> WRITE
  GATE --> ROUTE --> RET2 --> GEN2 --> VAL
```

| Component | Responsibility | Must not |
|-----------|----------------|----------|
| Fetcher | Download the 5 scheme pages and configured official factsheet / SID / KIM URLs; record fetch timestamp | Scrape blogs or unlisted aggregators |
| Parser | Strip chrome; keep scheme name, key-value tables, process text | Keep ads, comments, or user-generated content |
| Fact extractor | Fill `FactRecord` objects with `value`, `unit`, `source_url`, `source_date` | Invent a value when the field is missing |
| Chunker | Split remaining prose into ~300–500 token chunks with overlap | Mix two schemes in one chunk |
| Intent router | Classify `advisory`, `comparison`, `performance`, `process`, `factual`, `pii`, `out_of_scope` | Send advisory queries into the LLM with retrieved facts |
| Scheme resolver | Map query text to 0 or 1 `scheme_id` using aliases | Guess a scheme when none is named |
| Retriever | Hybrid: metadata filter → structured lookup → vector kNN | Return chunks from a different scheme |
| Generator | Produce JSON: up to 3 sentences + one `citation_url` | Compute returns or add a second link |
| Validator | Enforce sentence count, URL allowlist, footer, no banned phrases | Pass through raw model output |
| UI | Welcome, 3 examples, disclaimer, chat transcript in memory only | Forms for email, PAN, or phone |

---

## 5. Corpus and Data Model

### 5.1 Corpus inventory

| `scheme_id` | Display name | Groww corpus URL (specified) | Official citation preference |
|-------------|--------------|------------------------------|------------------------------|
| `hdfc-mid-cap-direct-growth` | HDFC Mid Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth | HDFC AMC factsheet / SID for that scheme |
| `hdfc-small-cap-direct-growth` | HDFC Small Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth | same pattern |
| `hdfc-large-cap-direct-growth` | HDFC Large Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth | same pattern |
| `hdfc-silver-etf-fof-direct-growth` | HDFC Silver ETF FoF – Direct Growth | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth | same pattern |
| `hdfc-multi-cap-direct-growth` | HDFC Multi Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth | same pattern |

**Process corpus (not scheme-specific):** short official pages on how to download statements / capital-gains reports (HDFC AMC investor services, AMFI, or SEBI investor guidance). These chunks have `scheme_id = null` and `topic = process`.

**Static policy catalog** (not embedded):

- Refusal educational URL (AMFI investor education or SEBI investor awareness)
- Per-scheme **official factsheet URL** for the performance path
- Disclaimer string: `Facts-only. No investment advice.`

### 5.2 Source policy (Groww vs official)

The brief lists Groww pages as the corpus **and** forbids aggregator sources. Implementation rule:

| Use | Source |
|-----|--------|
| Ingest / extract facts | The five specified Groww URLs (required corpus) **plus**, when linked or configured, HDFC AMC factsheet / SID / KIM |
| Citation shown to the user | Prefer the **official AMC / AMFI / SEBI** URL if the same fact was aligned to it; otherwise the Groww page that supplied the chunk |
| Performance answers | Official factsheet URL only — no Groww citation, no numbers computed by us |
| Refusals | AMFI or SEBI educational URL only |

Document this dual-source rule as a **known limitation** in the README.

### 5.3 Records

**`FactRecord`** (JSONL / SQLite; primary FAQ path)

```text
scheme_id: str
field: expense_ratio | exit_load | min_sip | elss_lockin | riskometer | benchmark | other
value_text: str          # human-readable, as published
value_num: float | null  # optional, for validation only — never used to compute returns
unit: str | null
source_url: str          # exactly the URL that will be cited if this fact is used
source_date: date        # page/PDF as-of date if present, else fetch date
fetched_at: datetime
confidence: float        # extractor confidence; drop below threshold
```

**`ChunkRecord`** (vector store metadata)

```text
chunk_id: str
scheme_id: str | null
topic: fact | process | general
source_url: str
source_date: date
fetched_at: datetime
text: str
```

No user tables. No message logs with query text on disk in v1 (optional debug logging must redact PII and be off by default).

---

## 6. Ingest Pipeline

Run **offline** (`python -m ingest`) and on an explicit refresh. Not on every chat request.

```mermaid
sequenceDiagram
  participant Op as Operator
  participant F as Fetcher
  participant P as Parser
  participant E as Fact extractor
  participant C as Chunker
  participant S as Stores

  Op->>F: ingest --schemes all
  F->>F: GET 5 Groww URLs + configured official PDFs
  F->>P: html/pdf + fetched_at
  P->>E: cleaned tables / key values
  E->>S: FactRecords (skip empty fields)
  P->>C: remaining prose, scheme-scoped
  C->>S: embed + upsert ChunkRecords
  S-->>Op: manifest.json (counts, fetch dates, failures)
```

**Rules**

1. One scheme per fetch job; never concatenate five pages into one document.
2. If a required field is missing, store nothing for that field — the runtime will say the corpus does not contain it.
3. `source_date` = document “as of” / “last updated” if parsed; else UTC date of fetch. This date becomes the answer footer.
4. Idempotent upserts keyed by `(scheme_id, field)` and `chunk_id`.
5. Write `data/manifest.json` with per-URL HTTP status, hash, and timestamp for the README “last updated” story.

---

## 7. Query-Time Pipeline

Every user message follows the same path. Retrieval is skipped for policy intents.

```mermaid
flowchart TD
  Q[User message] --> L{Length / empty?}
  L -->|invalid| R0[Polite retry prompt]
  L -->|ok| PII{PII pattern?}
  PII -->|yes| R1[Refuse: do not send identifiers]
  PII -->|no| I[Intent router]
  I --> ADV[advisory]
  I --> CMP[comparison]
  I --> PERF[performance]
  I --> PROC[process]
  I --> FACT[factual]
  I --> OOS[out_of_scope]

  ADV --> T1[Refusal template + AMFI/SEBI link]
  CMP --> T1
  PERF --> T2[Factsheet-only template + one official factsheet URL]
  OOS --> T3[Out-of-corpus template]
  PROC --> SCH{Scheme needed?}
  FACT --> SCH2{Resolve scheme}

  SCH -->|process general| RETP[Retrieve topic=process]
  SCH2 -->|0 schemes and field needs one| T4[Ask which of the 5 schemes]
  SCH2 -->|1 scheme| RETF[Structured lookup then chunks]
  SCH2 -->|ambiguous 2+| T4

  RETP --> GEN[JSON generator grounded on hits]
  RETF --> GEN
  GEN --> VAL{Contract valid?}
  VAL -->|no / low confidence| T5[Decline: cannot verify from corpus]
  VAL -->|yes| OUT[Render ≤3 sentences + 1 link + footer]
```

### 7.1 PII gate

Regex / checksum heuristics for PAN, Aadhaar, OTPs, account-like digit runs, emails, phones.

- Do **not** forward the raw message to the LLM or vector store.
- Reply that the assistant does not collect or use those identifiers.
- Drop the payload; no logs.

### 7.2 Intent router

**Primary: rules.** Fast, testable, no model drift.

| Intent | Signals (examples) | Path |
|--------|--------------------|------|
| `advisory` | should I, recommend, worth investing, buy/sell, good fund | Refusal + educational link |
| `comparison` | which is better, vs, best fund, rank | Refusal + educational link |
| `performance` | return, CAGR, 1Y/3Y/5Y, NAV performance, beat the benchmark | Factsheet-only; **do not retrieve numbers** |
| `process` | download statement, capital gains report, account statement | Process retrieval |
| `factual` | expense ratio, TER, exit load, SIP minimum, riskometer, benchmark, lock-in | Fact retrieval |
| `out_of_scope` | other AMCs, tax advice, other products | Polite decline |

Optional LLM classification only as a **tie-breaker** when rules are inconclusive, with a constrained label enum. If the tie-breaker fails, default to **refuse / decline**, not to generate.

### 7.3 Scheme resolver

Maintain `config/aliases.yaml` (e.g. “HDFC midcap”, “mid cap fund”, “HDFC Mid Cap Fund Direct Growth” → `hdfc-mid-cap-direct-growth`).

- **0 matches** and the field is scheme-specific → ask the user to name one of the five schemes (still ≤ 3 sentences, one educational or corpus index link if needed — prefer no hallucinated URL; a single AMFI/HDFC landing link is acceptable).
- **1 match** → filter retrieval to that `scheme_id`.
- **2+ matches** → ask which scheme; do not merge facts.

### 7.4 Hybrid retriever

Order of lookup for `factual`:

1. **Structured `FactRecord`** by `(scheme_id, field)`. If present and `confidence ≥ threshold`, this is the sole evidence. Citation = that record’s `source_url`. Date = that record’s `source_date`.
2. Else **vector search** over chunks with `where scheme_id = X`, `k = 3`.
3. Drop hits below similarity threshold. If none remain → decline.

For `process`: search `topic = process` chunks (scheme filter optional).

Never blend evidence from two schemes. Never attach two source URLs; pick the single highest-confidence hit.

### 7.5 Constrained generator

The LLM receives:

- System policy (facts-only, no advice, no math on returns, no extra links)
- The user question
- **Only** the selected fact row and/or chunks (already schema-shaped)
- Output schema:

```json
{
  "sentences": ["...", "..."],
  "citation_url": "https://...",
  "source_date": "YYYY-MM-DD"
}
```

`sentences.length` ∈ {1, 2, 3}. The model must copy numbers from evidence verbatim.

**Fallback:** if the structured fact exists, the formatter can skip the LLM and fill a field-specific template. Use the LLM only when prose is required (exit-load slabs, process steps).

### 7.6 Contract validator (hard gate)

Reject and replace with a decline template unless **all** are true:

- 1–3 sentences; each sentence is a real sentence, not a bullet list of funds
- Exactly one URL, and it is on the **allowlist** (the 5 Groww URLs, configured AMC factsheet/SID/KIM, AMFI, SEBI)
- Footer appended by **code**: `Last updated from sources: <source_date>`
- No banned phrases: recommend, should invest, better than, I suggest, guaranteed, etc.
- No second URL in the sentence body (strip/reject)
- Performance path: URL must be the official factsheet; body must not contain computed or copied return figures from the model

The UI renders `body + "\n\n" + citation + "\n" + footer`.

---

## 8. Response Types (Fixed Contracts)

| Type | Body | Link | Footer |
|------|------|------|--------|
| **Factual** | ≤ 3 sentences copied from evidence | Exactly one corpus/official URL | `Last updated from sources: <date>` |
| **Process** | ≤ 3 sentences describing the official process | One official process URL | same |
| **Performance** | Short pointer only, e.g. that the assistant does not calculate returns and the official factsheet has performance data | That scheme’s **official factsheet** | same (factsheet fetch/as-of date) |
| **Refusal (advice / comparison)** | Polite; restates facts-only limit | One AMFI or SEBI education URL | same (catalog date or “policy page” date) |
| **PII** | Do not send PAN/Aadhaar/account/OTP/email/phone; ask a facts-only scheme question | Optional AMFI/SEBI education URL | same |
| **Decline / unknown** | Corpus does not contain a verified answer | One relevant official or scheme page, not a guess | same |

**Example questions for the UI** (must be factual, in-corpus):

1. What is the expense ratio of HDFC Large Cap Fund Direct Growth?
2. What is the exit load of HDFC Mid Cap Fund Direct Growth?
3. What is the minimum SIP amount for HDFC Small Cap Fund Direct Growth?

---

## 9. Prompt and Policy Pack

Keep prompts in `config/prompts/` so they are reviewable.

**System policy (summary):**

- You are a facts-only mutual fund FAQ assistant for five HDFC Direct Growth schemes.
- Use only the provided evidence. If evidence is missing, say you cannot verify it.
- Never give investment advice, opinions, or recommendations.
- Never compare funds or compute returns.
- At most three sentences. Do not add greetings, disclaimers (the UI already has one), or extra links.
- Copy figures exactly as written in evidence.

**Refusal copy (owned by product, not the model):**

> I can only share factual, source-backed information about these schemes, not investment advice or fund comparisons. For investor education, see this official resource: \<AMFI or SEBI URL\>

---

## 10. User Interface

Single view; no auth.

| Element | Spec |
|---------|------|
| Welcome | One short sentence: facts-only HDFC scheme FAQ |
| Disclaimer | Always visible: `Facts-only. No investment advice.` |
| Examples | Three clickable factual questions (section 8) |
| Input | Plain text; client-side max length (~500 chars) |
| Output | Assistant bubble: sentences, then the single link, then the footer |
| State | Transcript in browser memory only; refresh clears it |

No email capture, no file upload, no “connect your folio” flows.

```text
┌─────────────────────────────────────────┐
│ Mutual Fund FAQ Assistant               │
│ Facts-only. No investment advice.       │
├─────────────────────────────────────────┤
│ Welcome …                               │
│ [ex1] [ex2] [ex3]                       │
│                                         │
│  user: …                                │
│  assistant: ≤3 sentences                │
│  https://…                              │
│  Last updated from sources: YYYY-MM-DD  │
├─────────────────────────────────────────┤
│ [ Ask a factual question ]     [Send]   │
└─────────────────────────────────────────┘
```

---

## 11. API

| Method | Path | Notes |
|--------|------|-------|
| `GET` | `/health` | Process up; index loaded |
| `GET` | `/meta` | Disclaimer, example questions, scheme list (no secrets) |
| `POST` | `/chat` | `{ "message": str }` → `{ "kind", "sentences", "citation_url", "footer", "disclaimer" }` |

No `user_id`, no cookies for identity, no query persistence.

`kind` is one of `factual | process | performance | refusal | decline | pii`.

---

## 12. Privacy and Security

| Control | Implementation |
|---------|----------------|
| No PAN / Aadhaar / accounts / OTP / email / phone | PII gate; no input fields for them; no storage |
| Least data | Stateless `POST /chat`; no session DB in v1 |
| Secrets | API keys only in `.env`; never in the corpus or UI |
| Allowlisted citations | Validator rejects unknown domains |
| Prompt injection | Evidence is data, not instructions; user text is quoted; retrieval is closed-corpus |
| Rate / size | Max message length; optional coarse IP rate limit |

---

## 13. Repository Layout (Target)

```text
Rag project/
  docs/
    problemStatement.md
    architecture.md
  config/
    schemes.yaml          # ids, Groww URLs, factsheet URLs, aliases
    policy.yaml           # educational links, banned phrases, thresholds
    prompts/
      system_factual.txt
      system_refuse.txt
  data/
    raw/                  # fetched html/pdf
    processed/facts.jsonl
    chroma/               # local index
    manifest.json
  src/
    ingest/fetch.py
    ingest/parse.py
    ingest/extract.py
    ingest/chunk.py
    retrieve/resolver.py
    retrieve/hybrid.py
    policy/pii.py
    policy/intent.py
    generate/llm.py
    generate/validate.py
    generate/templates.py
    api/app.py
  ui/                     # static chat, or Streamlit app
  tests/
    test_intent.py
    test_validator.py
    test_pii.py
    test_scheme_resolver.py
  README.md
  requirements.txt
  .env.example
```

---

## 14. Quality Bar (How Architecture Meets Success Criteria)

| Success criterion | How we enforce it |
|-------------------|-------------------|
| Accurate factual retrieval | Structured facts first; scheme-scoped chunks; decline on low confidence |
| Facts-only | Intent router + banned-phrase validator + no-advice templates |
| Valid citations | Single allowlisted URL from the winning evidence row |
| Refuse advisory queries | Router short-circuits before retrieval |
| Minimal UI | One page: welcome, 3 examples, disclaimer |

**Automated tests (minimum):**

- Intent: “Should I invest in HDFC Mid Cap?” → `refusal`
- Intent: “Which is better, mid cap or large cap?” → `refusal`
- Intent: “1 year return of HDFC Large Cap?” → `performance` with factsheet URL only
- Resolver: “expense ratio of hdfc midcap” → mid-cap id
- Validator: 4 sentences or 2 URLs → rejected
- PII: message containing a PAN-like token → `pii`, not sent to LLM

---

## 15. Failure Modes

| Failure | User-visible behavior |
|---------|------------------------|
| Fetch 404 / empty parse | Manifest flags the scheme; runtime declines that field |
| LLM down | Structured-fact templates still answer FAQ fields; otherwise decline |
| Ambiguous scheme | Clarify among the five names |
| Citation not allowlisted | Decline (never show a model-invented URL) |
| Groww page disagrees with AMC PDF | Prefer AMC document for citation; keep Groww as ingest source; note in README |

---

## 16. Implementation Phases

1. **Config + ingest** — fetch 5 URLs, extract facts, write `facts.jsonl` and manifest.
2. **Policy** — PII, intent, scheme resolver, refusal / factsheet templates (no LLM yet).
3. **Retrieve + generate** — hybrid lookup, JSON generation, validator, `/chat`.
4. **UI** — welcome, examples, disclaimer, chat rendering of the contract.
5. **README** — setup, AMC/schemes, this architecture summary, Groww-vs-official limitation.

---

## 17. Known Architectural Limitations

- Corpus is **five Direct Growth schemes of one AMC**, not the whole Groww catalog.
- Groww pages are the specified ingest corpus; user-facing citations prefer official AMC / AMFI / SEBI URLs when aligned.
- Facts can go stale between ingest runs; the footer shows **source/fetch date**, not live market time.
- The assistant will **under-answer** (decline) rather than speculate when evidence is weak.
- No conversation memory across refresh; each message is independent except for what the browser still shows.

These limitations are intentional: they keep the system compliant with [problemStatement.md](./problemStatement.md).
