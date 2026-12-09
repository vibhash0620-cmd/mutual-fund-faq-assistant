# Mutual Fund FAQ Assistant

Facts-only FAQ assistant for **five HDFC Mutual Fund Direct Growth** schemes. It answers objective scheme questions from a local corpus, refuses investment advice and comparisons, and never stores personal identifiers.

**Disclaimer:** Facts-only. No investment advice.

## Selected AMC

**HDFC Mutual Fund** — corpus is limited to the five Direct Growth schemes below. Groww pages are the prescribed ingest sources; citations prefer official AMC / AMFI / SEBI URLs when the same fact was aligned from both.

| Scheme | Groww URL |
|--------|-----------|
| HDFC Mid Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| HDFC Small Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Large Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Silver ETF FoF – Direct Growth | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| HDFC Multi Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

## Setup

Requires **Python 3.11+**.

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # Windows; use `cp` on macOS/Linux
```

Edit `.env` and set `LLM_API_KEY` (and optionally `LLM_BASE_URL` / `LLM_MODEL`). The LLM is used only to phrase long exit-load or process prose; structured FAQ fields answer from templates without a model call.

### Build the corpus (once, then when sources change)

```bash
python -m src.ingest --schemes all
```

This downloads Groww and configured AMC / process pages, extracts structured facts into `data/processed/facts.jsonl`, embeds residual chunks into `data/chroma/`, and writes `data/manifest.json`.

### Run the app

```bash
uvicorn src.api.app:app --reload
```

Open http://127.0.0.1:8000/ for the chat UI. For a production split deploy (Vercel UI + Render API), see [docs/deployment-plan.md](./docs/deployment-plan.md). Locally keep `ui/config.js` `apiBase` empty and `SERVE_UI=1` so relative `/meta` and `/chat` still hit this process.

API surface:

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Process up; facts file readable when present |
| `GET` | `/meta` | Disclaimer, example questions, scheme names |
| `POST` | `/chat` | `{ "message": "..." }` → constrained FAQ response |

### Tests

```bash
pytest
```

## Architecture overview

Runtime path (every user message):

1. **Policy gate** — length check, PII detection, intent routing (advisory / comparison / performance / process / factual / out of scope). Advice and comparisons never retrieve.
2. **Retrieve** — structured facts first (`facts.jsonl`); residual / process questions fall back to scheme- or topic-filtered MiniLM + Chroma chunks.
3. **Generate** — templates for simple fields; optional LLM paraphrase of one evidence row only.
4. **Validate** — ≤ 3 sentences, exactly one allowlisted citation, no banned phrases, dated footer appended in code.

Details: [docs/architecture.md](./docs/architecture.md). Build order: [docs/implementation-plan.md](./docs/implementation-plan.md).

## Refresh the corpus

```bash
python -m src.ingest --schemes all
```

Re-ingest updates fact rows and replaces chunk vectors for fetched URLs. Do not hand-edit numbers into `facts.jsonl`.

### Scheduled refresh (GitHub Actions)

Workflow [`.github/workflows/scheduled-ingest.yml`](.github/workflows/scheduled-ingest.yml) runs ingest daily at **10:30 AM IST** (`cron: "0 5 * * *"` UTC) and on manual **Run workflow**. It commits updated `data/processed/facts.jsonl` and `data/manifest.json` when sources change. `data/chroma/` stays local (gitignored); rebuild the vector index with the ingest command above after pulling fact updates, or run ingest on the host that serves chat.

## Known limitations

- Five Direct Growth schemes only.
- Groww URLs are the specified ingest corpus; citations prefer official AMC / AMFI / SEBI URLs when the same fact was aligned.
- Footer date is source or fetch date, not a live market clock.
- The assistant declines when evidence is weak.
- No cross-refresh memory; no PII storage.
