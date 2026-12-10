# Deployment Plan: Vercel (frontend) + Render (backend)

Plan to split the Mutual Fund FAQ Assistant into a static UI on **Vercel** and a FastAPI API on **Render**, using free tiers where possible.

**Repo today:** [vibhash0620-cmd/mutual-fund-faq-assistant](https://github.com/vibhash0620-cmd/mutual-fund-faq-assistant)  
**Local stack today:** one FastAPI process serves `GET /`, `/static/`*, `GET /health`, `GET /meta`, `POST /chat`.

---

## 1. Target architecture

```text
Browser
  │
  ├─ https://<app>.vercel.app          (static: index.html, styles.css, app.js)
  │        │
  │        └─ fetch ──────────────────► https://<api>.onrender.com
  │                                       GET  /health
  │                                       GET  /meta
  │                                       POST /chat
  │
  └─ GitHub Actions daily ingest → commit facts/manifest → Render auto-redeploy from main
```

| Layer | Host | What runs there |
|-------|------|-----------------|
| Frontend | Vercel | `ui/` static files only |
| Backend | Render | FastAPI (`/health`, `/meta`, `/chat`), `config/`, `data/processed/facts.jsonl`, Chroma + MiniLM |
| LLM | Groq (external) | Phrasing / rare tie-break; key stays on Render only |
| Corpus refresh | GitHub Actions (already scheduled 10:30 IST) | Ingest; commit facts + manifest |

Secrets never go on Vercel. Only a public API base URL is needed in the browser.

---

## 2. Free-tier constraints (read before deploying)

### Render Free Web Service ([docs](https://docs.render.com/free))

- **750 free instance hours / workspace / month** (enough for one always-eligible free service; spun-down time does not burn hours).
- Spins down after **~15 minutes** without inbound traffic; wake takes **~1 minute** (Render shows a loading page).
- **Ephemeral filesystem:** local files are lost on spin-down, restart, or redeploy.
- **Persistent disks are not available on Free** (paid only). Do not rely on writing Chroma to disk across sleeps.
- Custom domains and managed TLS are supported on Free web services.
- Public URL shape: `https://<service-name>.onrender.com`.
- Free services may be restarted by the platform at any time.
- When monthly free hours are exhausted, Free web services are suspended until the next month (or until you upgrade).

**Risk:** `sentence-transformers` + `torch` + Chroma are heavy. Free instances are small; OOM or very slow cold starts are possible.

Mitigations:

1. Prefer a **CPU-only torch** install in a Render-specific requirements file.
2. Lazy-load the embedder on first vector query (factual FAQ can answer from `facts.jsonl` without embeddings).
3. Rebuild Chroma on each deploy/start from committed facts + a start-time ingest/index step (required because Free has no persistent disk).
4. If still OOM or too slow, upgrade the web service to a paid plan (from ~$7/mo) for more RAM and optional disks.

### Vercel Hobby (free)

- Static hosting for `ui/` is a good fit.
- No Python / torch on Vercel for this app.
- Browser-facing env / config is **public** — only the API base URL, never `LLM_API_KEY`.

---

## 3. Code changes required before first deploy

Do these in the repo (local still works with relative URLs).

### 3.1 Backend — CORS

Browser calls from `https://….vercel.app` to `https://….onrender.com` need CORS on FastAPI.

- Add `CORSMiddleware` in `src/api/app.py`.
- Allow origins from env, e.g. `CORS_ORIGINS=https://your-app.vercel.app,http://127.0.0.1:5500`.
- Methods: `GET`, `POST`, `OPTIONS`.
- Headers: `Content-Type`.
- Prefer an explicit allowlist (not `*`).

### 3.2 Backend — listen on Render’s port

Start command must bind `0.0.0.0` and use Render’s `$PORT`:

```bash
uvicorn src.api.app:app --host 0.0.0.0 --port $PORT
```

### 3.3 Backend — optional: stop serving UI from FastAPI in production

Keep `/` + `/static` for local `uvicorn`, or gate them behind `SERVE_UI=1` so Render is API-only. Either way, production users use Vercel for the page.

### 3.4 Frontend — API base URL

Today `ui/app.js` calls relative `/meta` and `/chat`. Change to:

```js
const API_BASE = (window.APP_CONFIG && window.APP_CONFIG.apiBase) || "";
// fetch(`${API_BASE}/meta`)
// fetch(`${API_BASE}/chat`, …)
```

Inject config without a build step, e.g. `ui/config.js` or a tiny inline script:

```html
<script>
  window.APP_CONFIG = { apiBase: "https://YOUR-SERVICE.onrender.com" };
</script>
```

Locally leave `apiBase` empty so relative URLs still hit FastAPI.

### 3.5 Frontend — static asset paths for Vercel

Today HTML loads `/static/styles.css` and `/static/app.js` because FastAPI mounts `ui/` at `/static`.

On Vercel with **Root Directory =** `ui`, change to:

- `/styles.css`
- `/app.js`
- `/config.js` (if used)

Prefer flat `ui/` paths for the simplest Vercel project.

### 3.6 Backend — corpus on disk

| Path | In git? | On Render Free |
|------|---------|----------------|
| `data/processed/facts.jsonl` | Yes | Ships with checkout / image |
| `data/manifest.json` | Yes | Ships with checkout / image |
| `data/chroma/` | No (gitignored) | Rebuild on every deploy/start (no free persistent disk) |
| `data/raw/` | No | Not required at runtime |

**Recommended free approach**

1. Commit updated `facts.jsonl` via the existing GitHub Actions ingest workflow.
2. On Render **start** (or first request path), if Chroma is missing/empty, run ingest/index:
   ```bash
    python -m src.ingest --schemes all
   ```

    or a lighter “index-only” command if you add one later.
3. Accept that Free spin-down wipes local Chroma; either rebuild on wake (slow) or upgrade to paid + persistent disk later.
4. Cache Hugging Face / MiniLM download where possible so cold starts are less painful (build-time download in Build Command is ideal).

### 3.7 Env files

Extend `.env.example` (no secrets):

```bash
LLM_API_KEY=
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
LLM_TIE_BREAK=0
CORS_ORIGINS=http://127.0.0.1:8000,http://localhost:8000
# Production: set CORS_ORIGINS to the Vercel URL(s)
```

---

## 4. Render — backend deploy steps

1. Sign in at [render.com](https://render.com) with GitHub.
2. **Dashboard → New → Web Service**.
3. Connect repo `mutual-fund-faq-assistant` and select branch `main`.
4. Configure the service:
   | Setting | Value |
    |---------|--------|
    | Name | e.g. `mutual-fund-faq-api` |
    | Language | Python 3 |
    | Branch | `main` |
    | Root Directory | *(blank — repo root)* |
    | Build Command | `pip install -r requirements.txt` |
    | Start Command | `uvicorn src.api.app:app --host 0.0.0.0 --port $PORT` |
    | Instance type | **Free** |
5. **Environment** (Render → Environment):
   | Name | Value |
    |------|--------|
    | `LLM_API_KEY` | Groq key |
    | `LLM_BASE_URL` | `https://api.groq.com/openai/v1` |
    | `LLM_MODEL` | `openai/gpt-oss-120b` (or your model) |
    | `LLM_TIE_BREAK` | `0` |
    | `CORS_ORIGINS` | `https://<your-vercel-app>.vercel.app` (add preview URLs if needed) |
6. Enable **Auto-Deploy** from `main` so GitHub Actions fact commits trigger a new API deploy.
7. Optional health check path: `/health`.
8. Deploy and copy the public URL: `https://<service-name>.onrender.com`.
9. Smoke test (first call after idle may wait ~1 minute for spin-up):
   ```bash
    curl https://<api>.onrender.com/health
    curl https://<api>.onrender.com/meta
    curl -X POST https://<api>.onrender.com/chat \
      -H "Content-Type: application/json" \
      -d "{\"message\":\"What is the expense ratio of HDFC Large Cap Fund Direct Growth?\"}"
   ```
10. Watch logs for OOM, MiniLM download, and ingest-on-start duration.

### Optional `render.yaml` (Infrastructure as Code)

Commit at repo root so recreating the service is reproducible:

```yaml
services:
  - type: web
    name: mutual-fund-faq-api
    runtime: python
    plan: free
    branch: main
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn src.api.app:app --host 0.0.0.0 --port $PORT
    healthCheckPath: /health
    envVars:
      - key: LLM_API_KEY
        sync: false
      - key: LLM_BASE_URL
        value: https://api.groq.com/openai/v1
      - key: LLM_MODEL
        value: openai/gpt-oss-120b
      - key: LLM_TIE_BREAK
        value: "0"
      - key: CORS_ORIGINS
        sync: false
```

### Dependency tip for RAM / image size

If builds pull a huge CUDA torch wheel, add a Render-oriented install (e.g. `requirements-render.txt` or a Build Command that installs CPU torch first) so Free instances are more likely to boot.

Example Build Command pattern:

```bash
pip install -r requirements.txt
```

Keep FastAPI import paths working from repo root (`src.api.app:app`), matching local pytest / `PYTHONPATH=.` behavior. If Render cannot resolve `src`, set:

```bash
PYTHONPATH=.
```

as an environment variable on the service.

---

## 5. Vercel — frontend deploy steps

1. Sign in at [vercel.com](https://vercel.com) with GitHub.
2. **Add New Project** → import `mutual-fund-faq-assistant`.
3. Project settings:
   - **Root Directory:** `ui`
   - **Framework Preset:** Other
   - **Build Command:** leave empty (static files)
   - **Output Directory:** `.` (or leave default for static)
4. Add `ui/vercel.json` if you need clean static headers (optional):
   ```json
    {
      "cleanUrls": true,
      "headers": [
        {
          "source": "/(.*)",
          "headers": [
            { "key": "X-Content-Type-Options", "value": "nosniff" }
          ]
        }
      ]
    }
   ```
5. Set browser API URL (pick one):
   - **A.** Commit `ui/config.js` with `apiBase` pointing at Render (simple), or
   - **B.** Vercel env + build script that writes `config.js` before publish, or
   - **C.** Vercel rewrite proxy so the browser stays same-origin (avoids CORS):
     ```json
     {
       "rewrites": [
         { "source": "/api/:path*", "destination": "https://YOUR-SERVICE.onrender.com/:path*" }
       ]
     }
     ```

     Then frontend uses `apiBase = "/api"`. Prefer **C** to avoid CORS; prefer **A/B + CORS** for a clean public API URL.
6. Deploy production. Put the `*.vercel.app` URL in Render `CORS_ORIGINS` (unless using rewrite proxy **C**).
7. Verify in the browser:
   - Disclaimer visible
   - Example chip returns factual answer + one link + footer
   - Refusal / PII paths still work
   - Network tab shows calls to Render (or `/api` rewrite)

**Note:** After Render spins down, the first chat from Vercel may take ~1 minute while the API wakes. That is expected on Free.

---

## 6. Recommended deploy order

1. Implement CORS + `API_BASE` + fix static paths (PR).
2. Deploy **Render** backend; confirm `/health`, `/meta`, `/chat` with curl.
3. Deploy **Vercel** frontend pointed at Render (or rewrite proxy).
4. Set `CORS_ORIGINS` to the real Vercel URL; trigger a Render redeploy if needed.
5. Run the Phase 6 acceptance questions once against production (allow for cold start).
6. Confirm GitHub Actions scheduled ingest still runs; after it commits fact updates, Render auto-redeploys from `main`. Rebuild Chroma on start because Free has no persistent disk.

---

## 7. Environment matrix

| Variable | Where | Secret? |
|----------|--------|---------|
| `LLM_API_KEY` | Render | Yes |
| `LLM_BASE_URL` | Render | No |
| `LLM_MODEL` | Render | No |
| `LLM_TIE_BREAK` | Render | No |
| `CORS_ORIGINS` | Render | No |
| `PYTHONPATH` | Render (optional) | No — use `.` if imports fail |
| `APP_CONFIG.apiBase` / rewrite `/api` | Vercel / `ui` | No (public) |

---

## 8. Post-deploy operations

| Task | How |
|------|-----|
| Refresh corpus | GitHub Action at 10:30 IST (existing workflow) |
| Apply new facts on Render | Auto-deploy from updated `main`; rebuild Chroma on start |
| Rotate Groq key | Render Environment only |
| Frontend copy / CSS | Push to `main` → Vercel redeploy |
| Sleep / cold start | Expect ~1 minute wake after 15 min idle on Free |
| Out of free hours | Service suspends until next month or paid upgrade |

---

## 9. Acceptance checklist (production)

- [ ] `GET /health` on Render returns `ok`
- [ ] Vercel page loads with disclaimer before first message
- [ ] Example Q1–Q3 return corpus values, one citation, footer
- [ ] “Should I invest…?” → refusal + education link
- [ ] Returns question → performance / factsheet path, no invented CAGR
- [ ] Email in message → PII refusal, value not echoed
- [ ] Refresh clears transcript (no `localStorage`)
- [ ] No `LLM_API_KEY` visible in Vercel env or browser bundle
- [ ] Cold-start path works (first request after idle)

---

## 10. Rollback

- Vercel: promote previous deployment in the dashboard.
- Render: roll back to one of the two most recent previous deploys (Free limitation) or redeploy a known-good commit; keep Groq key unchanged.
- If Chroma fails after deploy: fix start/ingest logs and redeploy (local index is ephemeral on Free).

---

## 11. Out of scope for this plan

- Persistent disks on Render Free (paid only)
- Always-on (no spin-down) without a paid Render instance
- Multi-region / CDN for the API
- Moving embeddings to a separate vector SaaS

---

## 12. Definition of done

The project is deployed when a user opens the **Vercel** URL, chats without installing anything, answers come from the **Render** API with the same response contract (≤ 3 sentences, one allowlisted link, footer, facts-only policy), and Groq credentials never leave Render.
