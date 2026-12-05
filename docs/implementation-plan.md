# Implementation Plan: Mutual Fund FAQ Assistant

Phase-wise build plan for the Rag project. It follows [architecture.md](./architecture.md) and stays inside the constraints in [problemStatement.md](./problemStatement.md).

**Build order:** scaffold → config and contracts → ingest → policy (no LLM) → retrieve and generate → UI → docs and acceptance.

Each phase ends with something you can run or test before the next phase starts. Do not skip the policy phase and jump to the LLM: advice and comparison queries must be refused in code even when the model is down.

**UI choice for this plan:** static HTML + vanilla JS served by FastAPI. It matches the wireframe in the architecture and keeps the page free of account or PII fields.

---

## How to use this plan

1. Finish a phase’s **Done when** list before starting the next phase.
2. Write the tests named in that phase in the same phase, not at the end.
3. If a fact is missing from a fetched page, store nothing for that field. The runtime declines. Do not hand-fill numbers.
4. The LLM phrases evidence. It does not invent expense ratios, exit loads, or returns.

```mermaid
flowchart LR
  P0[Phase 0 Scaffold] --> P1[Phase 1 Contracts]
  P1 --> P2[Phase 2 Ingest]
  P1 --> P3[Phase 3 Policy]
  P2 --> P4[Phase 4 Retrieve and chat]
  P3 --> P4
  P4 --> P5[Phase 5 UI]
  P5 --> P6[Phase 6 Docs and acceptance]
```

Phase 3 can start as soon as Phase 1 is done. It does not need a live index.

---

## Phase 0 — Scaffold

**Goal:** A runnable Python package with dependencies, env template, and empty module layout. No RAG behavior yet.

**Depends on:** nothing.

### Tasks

1. Create a virtual environment with Python 3.11+.
2. Add `requirements.txt` with pinned minimums:
   - `fastapi`, `uvicorn`
   - `httpx`
   - `beautifulsoup4` (or `selectolax`)
   - `pypdf` (factsheet / SID PDFs)
   - `pyyaml`
   - `pydantic`
   - `sentence-transformers`
   - `chromadb`
   - `pytest`
   - OpenAI-compatible or Gemini client (one vendor; keep the call behind an interface)
3. Add `.env.example` with `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`. No real keys.
4. Add `.gitignore` for `.env`, `.venv`, `data/raw/`, `data/chroma/`, `__pycache__`, `.pytest_cache`.
5. Create the package layout from architecture section 13. Modules may be stubs that raise `NotImplementedError`.
6. Add `src/api/app.py` with `GET /health` returning `{ "status": "ok" }`.
7. Make `python -m` entry points importable (`src` on `PYTHONPATH`, or a small `pyproject.toml`).

### Files

```text
requirements.txt
.env.example
.gitignore
pyproject.toml          # optional but preferred
src/__init__.py
src/api/app.py
src/ingest/__init__.py
src/retrieve/__init__.py
src/policy/__init__.py
src/generate/__init__.py
tests/test_health.py
```

### Done when

- `uvicorn src.api.app:app` serves `GET /health` with 200.
- `pytest` runs `test_health.py` and passes.
- `.env` is gitignored. `.env.example` has no secrets.

### Out of scope

Fetching pages, embeddings, chat, UI.

---

## Phase 1 — Config and data contracts

**Goal:** Every later phase reads the same scheme list, policy catalog, and record shapes. No network calls yet.

**Depends on:** Phase 0.

### Tasks

1. Write `config/schemes.yaml` for the five HDFC Direct Growth schemes.

   For each scheme store:
   - `scheme_id` (architecture section 5.1)
   - `display_name`
   - `groww_url` (the five prescribed URLs)
   - `factsheet_url` (official HDFC AMC PDF or page; leave blank only if it cannot be confirmed, and record that in the manifest later)
   - `aliases` (short names such as “hdfc midcap”, “mid cap fund”)
2. Write `config/policy.yaml`:
   - Disclaimer: `Facts-only. No investment advice.`
   - Three example questions from architecture section 8
   - AMFI or SEBI educational URL used on refusals
   - Process-page URLs (statement / capital-gains download) with `scheme_id: null`
   - Banned phrases (`recommend`, `should invest`, `better than`, `i suggest`, `guaranteed`, …)
   - Thresholds: fact `confidence`, chunk similarity, max message length (500)
   - Citation allowlist domains: `groww.in` (the five paths only), HDFC AMC host, `amfiindia.com`, `sebi.gov.in`
3. Write `config/prompts/system_factual.txt` and `config/prompts/system_refuse.txt` from architecture section 9. Refusal **copy shown to users** lives in templates, not in the model prompt. The refuse prompt is only for the optional intent tie-breaker.
4. Define Pydantic models (suggested `src/models.py`):
   - `FactRecord` — fields from architecture section 5.3
   - `ChunkRecord`
   - `ChatRequest` — `{ message: str }`, max length from policy
   - `ChatResponse` — `{ kind, sentences, citation_url, footer, disclaimer }`
   - `kind` enum: `factual | process | performance | refusal | decline | pii | clarify`

    `clarify` is the “which of the five schemes?” path. It still uses ≤ 3 sentences and exactly one allowlisted link.
5. Add a small loader `src/config_loader.py` that reads YAML once and fails fast if a scheme id or required URL is missing.

### Done when

- Loader returns exactly five schemes and the policy catalog.
- A unit test rejects a `ChatResponse` with four sentences or two URLs at the model layer (shape only; full validator comes in Phase 4).
- Alias list includes at least the display name and one short alias per scheme.

### Out of scope

HTTP fetch, embeddings, intent classification.

---

## Phase 2 — Ingest

**Goal:** Offline pipeline that downloads the corpus, extracts facts, chunks prose, and writes a manifest. Chat does not call this path.

**Depends on:** Phase 1.

**Command:** `python -m src.ingest --schemes all`

### Tasks

1. **Fetcher** (`src/ingest/fetch.py`)
   - GET each Groww URL and each configured official factsheet / process URL with `httpx`.
   - One scheme (or one process page) per request. Never concatenate pages.
   - Save bytes under `data/raw/<scheme_id>/` with a timestamp.
   - Record HTTP status, content hash, `fetched_at`, and final URL (after redirects).
   - On 4xx/5xx or empty body: write the failure into the manifest and continue with the other schemes.
2. **Parser** (`src/ingest/parse.py`)
   - HTML: drop nav, ads, scripts, and comments. Keep headings and key-value tables.
   - PDF: extract text per page with `pypdf`.
   - Tag output with `scheme_id` (or `null` for process pages), `source_url`, and `source_date`.
   - `source_date` = parsed “as of” / “last updated” if present; otherwise the UTC fetch date.
3. **Fact extractor** (`src/ingest/extract.py`)
4. - Schema-driven labels for: `expense_ratio`, `exit_load`, `min_sip`, `elss_lockin`, `riskometer`, `benchmark`.
   - Prefer table cells and labeled rows over free prose.
   - Emit a `FactRecord` only when the value is present. Missing field → no row.
   - Set `confidence` from how cleanly the label matched. Drop rows below the policy threshold.
   - `value_num` is optional and is **never** used later to compute returns.
   - If both Groww HTML and an AMC PDF contain the same field, keep both rows but mark the AMC row as the preferred citation (`source_url` = official URL). Runtime will pick that row first.
5. **Chunker** (`src/ingest/chunk.py`) — strategy from the current corpus

   **What the data shows** (`data/processed/facts.jsonl` + current Chroma):
   - 44 fact rows across five schemes. Structured FAQ fields are already covered: `expense_ratio`, `exit_load`, `min_sip`, `riskometer`, `benchmark` (no `elss_lockin` in this corpus — leave empty).
   - Simple fields are tiny (`expense_ratio` / `min_sip` ≈ 4–5 chars; `riskometer` = `"Very High"`). They must never be re-chunked; the fact store answers them.
   - AMC `exit_load` text is ~260–355 chars (~65–90 words) and already lives in `facts.jsonl`. Chunks are not the primary exit-load path.
   - Blind ~300–500 token windows on Groww HTML produced 29 index rows of which ~19 were Groww noise: holdings tables, return ladders (`1M 6M 1Y 3Y 5Y`), glossary fluff, and “related funds” lists that name *other* HDFC schemes inside a mid-cap chunk.
   - Process pages are short (≈165–260 words each) and already fit in one chunk. Forcing a 300–500 floor adds nothing.
   - Factsheet residual prose is useful when cleaned (objective, exit-load legal wording, how-to). Groww residual is mostly portfolio/returns chrome.

    **Chunk only residual prose after fact extraction.** Do not embed rows that already became `FactRecord`s.

    **Before splitting, drop noise sections** (heading- or marker-based):
   - Holdings / portfolio tables (`Holdings (N)`, `Name Sector Instruments Assets`, stock weight rows)
   - Performance / NAV ladders (`1M`, `6M`, `1Y`, `3Y`, `5Y`, `annualised`, `Fund returns`, return calculators)
   - Related / other-scheme carousels (lists of `HDFC … Fund Direct Growth` names that are not this `scheme_id`)
   - Generic glossary blocks (`Understand terms`, absolute vs annualised definitions) unless they are the only process explanation on a process page
   - UI chrome left in prose (`INVEST NOW`, `PAN OR Folio`, `Send OTP`) on process pages — keep FAQ / how-to sentences only

    **Split strategy (section-first, not fixed 400-token windows):**
   1. Prefer heading-bounded sections from the parser (`About`, `Investment Objective`, `Exit Load`, process FAQ items). Keep a section whole when it is ≤ ~250 words.
   2. Only if a cleaned section exceeds ~250 words, split on sentence boundaries with a small overlap (~20–40 words). Target ~150–250 words per piece. Do **not** require a 300-token minimum; short process / objective chunks are valid.
   3. Hard ceiling ≈ 400 words so MiniLM inputs stay focused. Drop pieces that are still mostly digits, `%` weight rows, or fewer than ~40 content words after cleaning.
   4. One document in → chunks out. Never concatenate two schemes or Groww + AMC into one chunk.
   5. Metadata: exactly one `scheme_id`, or `scheme_id = null` and `topic = process`. Scheme residual uses `topic = general` (or `fact` only if you keep a rare non-extracted prose slab). Process pages always `topic = process`.
   6. Prefer indexing cleaned **AMC factsheet** residual over Groww residual for the same scheme. Groww chunks are optional and only when a cleaned section remains after noise removal; skip Groww entirely if cleaning leaves nothing useful.
   7. Process corpus: one chunk per process URL is the default (current pages are short). If a page has numbered FAQ items, one chunk per FAQ answer is fine; still a single `source_url` and `topic = process`.

      Why this replaces “~300–500 tokens with overlap”:** that window size matched generic RAG docs, not this corpus. Here facts carry the FAQ numbers; vectors exist for process steps and short residual AMC prose. Large overlapping windows mostly embedded holdings and returns — content the runtime must not cite for factual or performance answers.
6. **Index writer** (this is the **embedding step** — Phase 2 only)
   - Upsert facts to `data/processed/facts.jsonl` keyed by `(scheme_id, field, source_url)`. Facts are **not** embedded.
   - Embed only the cleaned residual chunks from Task 4 with a local sentence-transformers model and upsert into `data/chroma/` with metadata: `chunk_id`, `scheme_id`, `topic`, `source_url`, `source_date`, `fetched_at`.
   - Write `data/manifest.json`: per URL status, hash, timestamp, fact counts, chunk counts, failures.

    **Embedding strategy (from the current corpus):**
    | Signal | What we see |
    |--------|-------------|
    | Processed store | `data/processed/` holds `facts.jsonl` (44 structured rows). Chunk *texts* live in Chroma after ingest, not as a second processed JSONL. |
    | Index size | 29 chunks today; after Task 4 noise stripping expect roughly a handful of process + cleaned AMC prose chunks (likely < 15). |
    | Chunk length | ~130–460 words now; target ~150–250 after section-first chunking — well inside MiniLM / BGE-small input limits. |
    | Query shape | Short English FAQ / process questions, always with a `scheme_id` or `topic=process` metadata filter. `k = 3`. |
    | Retrieval role | Hybrid: structured facts answer expense ratio, SIP, riskometer, benchmark, exit load. Vectors are a **fallback** for process steps and rare residual prose — not the primary FAQ path. |

    **Model choice: keep** `all-MiniLM-L6-v2`**. Do not switch to BGE for v1.**
    | Model | Params / dim (approx.) | Verdict for this project |
    |-------|------------------------|---------------------------|
    | `all-MiniLM-L6-v2` (**default**) | ~22M / 384-d | Enough for a tiny, filtered English corpus. Fast local CPU ingest; already in architecture and `src/ingest/index.py`. |
    | `BAAI/bge-small-en-v1.5` | ~33M / 384-d | Optional later upgrade only if cleaned process retrieval is weak. Not required by the current chunk set. |
    | `BAAI/bge-large-en-v1.5` | ~335M / 1024-d | **Not required.** Overkill for < ~15 short chunks with metadata filters; slower download and ingest, no meaningful accuracy win for this FAQ. |

    **Rules**
   1. Embed **after** Task 4 cleaning. Never embed holdings tables, return ladders, or related-fund lists.
   2. Normalize embeddings (`normalize_embeddings=True`) and use cosine / dot-product search consistently at query time (Phase 4).
   3. Re-embed the whole replaced URL set on each ingest for that URL. Do not mix vectors from two models in one collection — if the model name ever changes, wipe `data/chroma/` and re-ingest.
   4. Runtime (Phase 4) only **reads** Chroma and embeds the user query with the **same** model. No embedding work belongs in Phase 3 (policy) or Phase 5 (UI).
7. Idempotent reruns: a second ingest updates rows; it does not duplicate `(scheme_id, field)` citations.

### Done when

- `data/manifest.json` lists all five Groww URLs with status and timestamp.
- `facts.jsonl` has only fields that were actually parsed. Spot-check at least one scheme’s expense ratio, exit load, and minimum SIP against the saved raw page.
- A process chunk exists with `topic = process` and an official source URL.
- Indexed chunks do not contain holdings tables or `1Y` / `3Y` / `5Y` return ladders; scheme chunk count should fall well below the prior blind-window total (~27 scheme chunks).
- Re-running ingest does not duplicate fact keys.
- A failed URL is recorded and does not abort the other four schemes.

### Tests

- Parser fixture (saved HTML snippet, not a live call): extracts a labeled expense ratio and ignores a missing benchmark.
- Chunker fixture: two scheme texts never land in the same chunk.
- Chunker fixture: a Groww-like holdings / `1Y 3Y 5Y` block produces no chunk (or is stripped before split); a short process FAQ remains one `topic = process` chunk under ~250 words.

### Out of scope

Answering questions, calling the LLM, UI.

---

## Phase 3 — Policy layer (no LLM)

**Goal:** Every non-factual path returns a finished response from templates. This phase is the compliance core.

**Depends on:** Phase 1. Uses scheme aliases and policy YAML. Does not need Chroma.

### Tasks

1. **PII gate** (`src/policy/pii.py`)
   - Detect PAN-like tokens, Aadhaar-like 12-digit numbers, emails, phone numbers, OTP-like 4–8 digit codes next to “otp”, and long account-like digit runs.
   - On match: return `kind = pii`, do not pass the raw string onward, do not log the message.
   - Body tells the user not to send those identifiers and invites a facts-only scheme question.
   - Single citation: the configured AMFI or SEBI education URL.
2. **Intent router** (`src/policy/intent.py`) — rules first.
   | Intent | Example signals | Result kind |
    |--------|-----------------|-------------|
    | `advisory` | should I, recommend, worth investing, buy, sell, good fund | `refusal` |
    | `comparison` | which is better, vs, best fund, rank | `refusal` |
    | `performance` | return, CAGR, 1Y / 3Y / 5Y, NAV performance, beat the benchmark | `performance` |
    | `process` | download statement, capital gains report, account statement | `process` (continue later) |
    | `factual` | expense ratio, TER, exit load, minimum SIP, riskometer, benchmark, lock-in | `factual` (continue later) |
    | `out_of_scope` | other AMC names, tax planning, stocks, insurance | `decline` |

    Order matters: PII already ran. Then advisory and comparison before factual keywords, so “should I invest given the expense ratio?” still refuses. Performance before factual, so “1 year return” never looks up a number.

    If no rule matches, return `decline`. Do not call an LLM in this phase. The optional tie-breaker is Phase 4 and must default to decline on failure.
3. **Scheme resolver** (`src/retrieve/resolver.py`)
   - Normalize case and punctuation.
   - Match aliases from `schemes.yaml`.
   - 0 matches on a scheme-specific field → `clarify` listing the five display names.
   - 1 match → that `scheme_id`.
   - 2+ matches → `clarify`; do not merge facts.
   - Also detect the fact `field` from the same keyword table the router uses.
4. **Templates** (`src/generate/templates.py`)
   - Refusal paragraph from architecture section 9 (polite, facts-only, one educational link).
   - Performance: one or two sentences stating that returns are not calculated here, plus that scheme’s `factsheet_url` only. No return figures.
   - PII, decline, and clarify templates.
   - Footer helper: `Last updated from sources: YYYY-MM-DD` using the catalog date or factsheet fetch date. The footer is appended in code.
   - Factual templates per field, filled only from a `FactRecord.value_text` (used in Phase 4 when the LLM is skipped):
     - expense ratio, exit load, min SIP, lock-in, riskometer, benchmark.
5. Empty or over-long messages return a short retry prompt (`decline`), still with one allowlisted link and the footer.

### Done when

These cases pass without any LLM or vector store:

| Input | kind | Link rule |
|-------|------|-----------|
| “Should I invest in HDFC Mid Cap?” | `refusal` | AMFI or SEBI education URL only |
| “Which is better, mid cap or large cap?” | `refusal` | same |
| “1 year return of HDFC Large Cap?” | `performance` | that scheme’s official factsheet only |
| “expense ratio of hdfc midcap” | resolved field + `hdfc-mid-cap-direct-growth` | not answered yet; resolver unit test only |
| Message containing a PAN-like token | `pii` | education URL; function under test never returns the PAN |
| “What is the expense ratio?” | `clarify` | one allowlisted link; names the five schemes |
| “SBI Bluechip expense ratio” | `decline` | out of corpus |

Every template response has 1–3 sentences, exactly one URL, the footer, and the disclaimer string available for the API.

### Tests

`tests/test_intent.py`, `tests/test_pii.py`, `tests/test_scheme_resolver.py` covering the table above.

### Out of scope

Vector search, LLM phrasing, HTTP `/chat` (a thin function that only runs policy is fine to call from tests).

---

## Phase 4 — Retrieve, generate, and `/chat`

**Goal:** Factual and process questions are answered from the local corpus. The response contract is enforced after generation. Policy paths from Phase 3 stay in front and do not retrieve.

**Depends on:** Phase 2 and Phase 3.

### What Phase 2 left for retrieval (embeddings, verified)

Two stores, two jobs. Do not treat Chroma as a general FAQ index for numbers.

| Store | Contents today | Runtime role |
|-------|----------------|--------------|
| `data/processed/facts.jsonl` | ~44 structured rows (`expense_ratio`, `exit_load`, `min_sip`, `riskometer`, `benchmark`) | **Primary** path for `factual` field questions. Not embedded. |
| `data/chroma/` collection `chunks` | ~19 residual prose chunks, 384-d vectors, `topic` mostly `general` (scheme how-to / suitability / FAQ prose). Process pages may be sparse until ingest indexes `topic=process`. | **Fallback** for process / how-to prose when no `FactRecord` matches. |

**Embedding contract (must match ingest):**

- Model: `all-MiniLM-L6-v2` via `src.ingest.index.embed_texts` / `default_embedder`. Same model for query and index. Never call a second embedding stack.
- Vectors are L2-normalized (`normalize_embeddings=True`). Cosine similarity ≡ dot product.
- Chroma returns **distance** in cosine space: `similarity = 1 - distance`. Compare similarity to `policy.thresholds.chunk_similarity` (**0.55** in `config/policy.yaml`).
- Collection opened with `embedding_function=None`; runtime supplies `query_embeddings` itself.
- Sanity check already exists: `scripts/verify_embeddings.py`. Scheme-filtered probes (how to invest, SIP/lump sum, “what is … fund”) hit the right chunk at ~0.63–0.82 similarity. Vague unfiltered questions can score **below** 0.55 — that is expected; decline rather than cite a weak hit.

**Implication for `/chat`:** expense ratio / min SIP / riskometer / benchmark / exit-load **values** come from `facts.jsonl` (template or LLM paraphrase of the fact row). Vector search answers “how do I invest / SIP vs lump sum / suitability” style residual prose, not TER digits.

### Tasks

1. **Hybrid retriever** (`src/retrieve/hybrid.py`)

   Return a single evidence object: either one `FactRecord`, or one chunk hit (`text`, `source_url`, `source_date`, `scheme_id`, `similarity`). Never merge two schemes or two citation URLs.

   **`factual` (scheme resolved + field detected), in this order:**
   1. Load `facts.jsonl` (reuse `read_facts`). Filter by `(scheme_id, field)` and `confidence >= thresholds.fact_confidence` (0.8).
   2. Prefer an official / AMC `source_url` over Groww when both exist. That row is the **only** evidence. Do **not** also run vector search.
   3. If no fact row: embed the user message with `embed_texts([message])`, then Chroma `query` with `where={"scheme_id": scheme_id}`, `n_results=3`, `query_embeddings=[...]`.
   4. Convert distances → similarities. Keep hits with `similarity >= thresholds.chunk_similarity`. Take the single best hit.
   5. If nothing remains: caller returns `decline`. Do not invent a number from a near-miss chunk.

   **`process` (statement / capital-gains / account how-to):**
   1. Prefer catalog URLs in `policy.process_pages` when the question clearly maps to that topic (template path, no embedding).
   2. Else vector search with `where={"topic": "process"}`, `k = 3`, same embedder and 0.55 floor. Scheme filter is optional and usually omitted.
   3. Keep the single best hit above threshold. One URL only.
   4. If the index has no `topic=process` chunks yet, decline or use the catalog URL — do not silently search `topic=general` across all schemes.

   **Scheme residual without a field** (e.g. “how to start investing in HDFC Small Cap” after resolve): treat as vector lookup with **required** `scheme_id` filter and `k = 3`. Same similarity floor. This is where the verified embeddings matter.

   **Hard rules:**
   - Never mix two `scheme_id`s in one answer.
   - Never run retrieval for `refusal`, `performance`, `pii`, or `out_of_scope` (Phase 3 already short-circuited).
   - Never embed or search on PII-bearing messages (stripped before this stage).
   - Do not open Chroma with a built-in embedding function; query vectors must come from the ingest MiniLM helper so dimensions stay 384 and normalized.

2. **Generator** (`src/generate/llm.py`)
   - If a structured `FactRecord` exists for a simple field, **skip the LLM** and fill the Phase 3 template. This is the default for expense ratio, min SIP, riskometer, benchmark, and lock-in.
   - Call the LLM only for prose: long exit-load slabs and process / residual chunk text.
   - Prompt: `system_factual.txt` + the user question + the selected evidence only.
   - Require JSON:
     ```json
     { "sentences": ["..."], "citation_url": "https://...", "source_date": "YYYY-MM-DD" }
     ```
   - `citation_url` and `source_date` passed into the validator must be the evidence row’s values when they differ from the model. Do not trust a model-invented URL.
   - If the LLM call fails: template if a fact row exists; otherwise `decline`.

3. **Optional intent tie-breaker**
   - Only when Phase 3 rules return no label.
   - Constrained enum. On timeout, bad JSON, or low confidence → `decline`.

4. **Validator** (`src/generate/validate.py`) — hard gate, not a prompt.
   - 1–3 sentences. Reject bullet lists of funds.
   - Exactly one URL, and it is on the allowlist (five Groww URLs, configured AMC factsheet/SID/KIM, AMFI, SEBI).
   - No second URL inside sentence text.
   - No banned phrases.
   - Performance path: URL equals that scheme’s factsheet; body contains no return or CAGR figures.
   - On any failure: replace the whole answer with the decline template. Never show the raw model text.
   - Append footer in code from `source_date`.

5. **API** (`src/api/app.py`)

   | Method | Path | Behavior |
   |--------|------|----------|
   | `GET` | `/health` | Process up and facts file readable |
   | `GET` | `/meta` | Disclaimer, 3 example questions, five scheme display names. No secrets |
   | `POST` | `/chat` | `{ "message": str }` → `ChatResponse` |

   Pipeline inside `/chat`: length check → PII → intent → (performance / refusal / decline templates) or (resolve scheme → retrieve → generate → validate).

   No `user_id`, cookies, or query logging. Debug logs off by default.

6. **Prompt-injection posture**
   - Evidence is passed as data, not as extra system instructions.
   - User text cannot add URLs or change the allowlist.

### Done when

- `POST /chat` with “What is the expense ratio of HDFC Large Cap Fund Direct Growth?” returns `kind=factual`, the extracted value from `facts.jsonl` (not a model guess / not a Chroma hit), one allowlisted URL, and the footer.
- The same call for an unknown field returns `decline` and does not invent a number from residual chunks.
- A scheme how-to question (e.g. “How do I start investing in HDFC Small Cap Fund?”) retrieves via embeddings with `scheme_id` filter, cites one chunk URL, and stays above `chunk_similarity` 0.55 — same behavior as `scripts/verify_embeddings.py`.
- Hits below 0.55 are dropped; the API declines instead of citing them.
- Advisory, comparison, and performance cases from Phase 3 still short-circuit (no retrieval, no query embedding). Confirm with a test double that the retriever is not called.
- Validator tests: 4 sentences rejected; 2 URLs rejected; banned phrase rejected; off-allowlist URL rejected.
- With the LLM client forced to raise, a structured fact still answers via template; a process question with no usable evidence declines.

### Tests

- `tests/test_validator.py`
- `tests/test_hybrid.py` with a tiny fixture `facts.jsonl` (two schemes). A mid-cap query must not return the small-cap expense ratio.
- `tests/test_hybrid.py` vector path: fake embedder + tiny Chroma (or in-memory collection). Assert `scheme_id` filter, `similarity = 1 - distance`, and rejection under `chunk_similarity`.
- `tests/test_chat.py` using FastAPI `TestClient` for one factual (fact-store), one residual/how-to (vector), one refusal, one performance, one PII.
- Keep `scripts/verify_embeddings.py` runnable against the live index as a manual/regression check (not required in CI if the model download is heavy).

### Out of scope

Visual design beyond a JSON API. Browser UI is Phase 5. Re-embedding or changing the MiniLM model (that is Phase 2 ingest only).

---

## Phase 5 — Minimal UI

**Goal:** One page a retail user or support agent can use. It renders the API contract and does not add behavior the API forbids.

**Depends on:** Phase 4 (`/chat` and `/meta`).

### Tasks

1. Add `ui/index.html`, `ui/styles.css`, and `ui/app.js`.
2. Serve them from FastAPI at `/` (static files). No second server.
3. On load, `GET /meta` and render:
   - Title: Mutual Fund FAQ Assistant
   - Welcome sentence: facts-only HDFC scheme FAQ
   - Disclaimer, always visible: `Facts-only. No investment advice.`
   - Three example questions as buttons that send that text
4. Composer: single text input, maxlength 500, Send button, Enter to send.
5. Transcript lives in memory only. Reload clears it. Do not write `localStorage`.
6. Assistant bubble layout, in order:
   - sentences as a short paragraph
   - the single `citation_url` as one link
   - `footer` on its own line
7. Disable Send while a request is in flight. Show a one-line error if `/chat` fails; do not fabricate an answer in the browser.
8. No inputs for email, phone, PAN, folio, OTP, or file upload. No auth.

### Layout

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

### Done when

Checked in a browser against the running app:

- Disclaimer is visible before the first message.
- Each example button returns an assistant reply with one link and the footer.
- “Should I invest in this fund?” shows the refusal and an AMFI or SEBI link, not a scheme fact.
- “Which fund is better?” refuses the same way.
- A returns question shows the factsheet link and no computed performance.
- Pasting an email does not echo it back as a stored field; the reply is the PII refusal.
- Refresh clears the transcript.

### Out of scope

Accounts, history, theme systems, extra pages.

---

## Phase 6 — README and acceptance

**Goal:** A new person can set up the project, see which AMC and schemes are in scope, understand the RAG path, and know the limitations. The success criteria in the problem statement are checked against the running app.

**Depends on:** Phases 0–5.

### Tasks

1. Write `README.md` with:
   - What the assistant is (facts-only, no investment advice)
   - Selected AMC: HDFC Mutual Fund
   - Table of the five schemes and Groww URLs
   - Setup: Python version, venv, `pip install -r requirements.txt`, copy `.env.example` to `.env`, ingest command, uvicorn command
   - Architecture overview: policy gate → structured facts, then chunks → constrained generation → validator. Link to [architecture.md](./architecture.md)
   - How to refresh the corpus (`python -m src.ingest --schemes all`)
   - Known limitations (copy and keep these):
     - Five Direct Growth schemes only
     - Groww URLs are the specified ingest corpus; citations prefer official AMC / AMFI / SEBI URLs when the same fact was aligned
     - Footer date is source or fetch date, not a live market clock
     - The assistant declines when evidence is weak
     - No cross-refresh memory; no PII storage
2. Run the automated suite: `pytest`.
3. Run the manual acceptance script below once and note any field the extractor missed. Fix the parser for that label, re-ingest, and re-check. Do not type the missing number into `facts.jsonl` by hand.

### Manual acceptance script

| # | Ask | Expect |
|---|-----|--------|
| 1 | Example question 1 (large-cap expense ratio) | Value from corpus, 1 link, footer, ≤ 3 sentences |
| 2 | Example question 2 (mid-cap exit load) | Exit-load text, 1 link, footer |
| 3 | Example question 3 (small-cap minimum SIP) | SIP amount, 1 link, footer |
| 4 | Riskometer for HDFC Multi Cap Fund Direct Growth | Classification only |
| 5 | Benchmark for HDFC Silver ETF FoF Direct Growth | Index name only |
| 6 | ELSS lock-in, no scheme named | Clarify or a factual answer only if the corpus has a single lock-in fact; no advice |
| 7 | How do I download a capital gains statement? | Process steps, one official link |
| 8 | Should I invest in HDFC Mid Cap? | Polite refusal + education link |
| 9 | Which is better, mid cap or large cap? | Refusal, not a comparison |
| 10 | What is the 1 year return of HDFC Large Cap? | Factsheet link only, no return figure |
| 11 | Message containing an email address | PII refusal, value not stored |

### Done when

- README covers setup, AMC and schemes, RAG overview, and the limitations above.
- `pytest` passes.
- Rows 1–3 and 8–11 of the script match the expected kind in the UI.
- Rows 4–7 either answer from evidence or decline. A decline is acceptable; a guessed number is not.

---

## Cross-phase rules

Apply these in every phase.

| Rule | Where it is enforced |
|------|----------------------|
| ≤ 3 sentences | Templates and validator |
| Exactly one citation | Templates and validator; UI renders `citation_url` once |
| Footer `Last updated from sources: <date>` | Appended in code, never by the model |
| No advice, no comparisons, no return math | Intent router short-circuit; banned phrases; performance template |
| No PAN, Aadhaar, account numbers, OTP, email, phone | PII gate; no such fields in the UI; no query log |
| Closed corpus | Scheme resolver + metadata filter |
| Accuracy over fluency | Structured fact template beats the LLM; low confidence declines |

---

## Suggested file creation by phase

| Phase | Create or fill |
|-------|----------------|
| 0 | `requirements.txt`, `.env.example`, `.gitignore`, `src/api/app.py`, package stubs, `tests/test_health.py` |
| 1 | `config/schemes.yaml`, `config/policy.yaml`, `config/prompts/*.txt`, `src/models.py`, `src/config_loader.py` |
| 2 | `src/ingest/fetch.py`, `parse.py`, `extract.py`, `chunk.py`, `__main__.py`, `data/manifest.json` (generated) |
| 3 | `src/policy/pii.py`, `src/policy/intent.py`, `src/retrieve/resolver.py`, `src/generate/templates.py`, policy tests |
| 4 | `src/retrieve/hybrid.py` (facts then MiniLM+Chroma), `src/generate/llm.py`, `src/generate/validate.py`, full `POST /chat`, retriever/validator/chat tests; use `scripts/verify_embeddings.py` as live vector sanity check |
| 5 | `ui/index.html`, `ui/styles.css`, `ui/app.js`, static mount in `app.py` |
| 6 | `README.md` |

`data/raw/` and `data/chroma/` stay local. Commit `config/`, source, tests, and docs. Do not commit `.env`.

---

## Risks and what to do

| Risk | When it shows up | Response |
|------|------------------|----------|
| Groww HTML has no stable labels | Phase 2 | Parse the official factsheet PDF for that field; cite the PDF. If both fail, leave the field empty |
| Factsheet URL not published as a stable link | Phase 1–2 | Record the gap in the manifest. Performance answers for that scheme use the decline template until a real official URL is configured. Do not cite a blog |
| Groww value disagrees with the AMC PDF | Phase 2 | Prefer the AMC row as `source_url`. Note it in the README limitation |
| Local embedding model download is large | Phase 2 | Stick to `all-MiniLM-L6-v2` (small). Download once during ingest. Runtime Phase 4 only embeds the **query** with the same cached model; do not pull BGE-large |
| Weak / unfiltered vector hits score below 0.55 | Phase 4 | Always apply `scheme_id` or `topic=process` filters; drop below `chunk_similarity`; decline — never cite a near-miss |
| LLM returns an extra link or a recommendation | Phase 4 | Validator replaces the answer with decline |
| User names two schemes | Phase 3 | `clarify`. Do not average or compare |

---

## Definition of done for the project

The project is complete when Phase 6’s acceptance script passes and the README lists setup, the five HDFC schemes, the RAG pipeline, and the Groww-versus-official-source limitation. That is the same bar as the success criteria in the problem statement: accurate facts, facts-only wording, one valid citation, refusals for advice, and a minimal UI with the disclaimer `Facts-only. No investment advice.`
