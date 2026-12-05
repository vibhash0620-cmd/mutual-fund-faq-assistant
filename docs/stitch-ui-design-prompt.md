# Stitch prompt — Mutual Fund FAQ Assistant UI

Copy everything below the line into Stitch as the design brief for the full product UI.

---

Design a complete single-page web UI for **Mutual Fund FAQ Assistant**, a facts-only chat product for retail investors and support agents asking objective questions about five HDFC Mutual Fund Direct Growth schemes.

## Product purpose

This is not a trading app, portfolio tracker, or advice bot. It is a constrained FAQ: short answers from a curated corpus, always with one source link and a dated footer. The visual design must communicate **trust, clarity, and restraint** — calm fintech education, not growth-hacking or “AI chatbot” spectacle.

Primary disclaimer (always visible, never hidden behind a modal):  
**Facts-only. No investment advice.**

## Brand & product naming

- Product name in the first viewport at hero strength: **Mutual Fund FAQ Assistant**
- Supporting line (one short sentence): facts-only HDFC scheme FAQ for expense ratio, exit load, SIP, riskometer, benchmark, and statement how-tos
- Do not invent a fake bank logo. Treat the product name as the brand. Optional small secondary label: “HDFC Mutual Fund corpus · Groww as ingest context” — keep it quiet

## One page only

Single screen. No login, settings, history sidebar, account menu, or multi-step onboarding. Refresh clears the transcript (memory-only chat).

### Required layout regions (top → bottom)

1. **Header**
   - Product name
   - Always-visible disclaimer: `Facts-only. No investment advice.`
2. **Welcome strip** (before any messages, or collapses after first send)
   - One welcome sentence
   - Three example-question chips/buttons (exact copy):
     - What is the expense ratio of HDFC Large Cap Fund Direct Growth?
     - What is the exit load of HDFC Mid Cap Fund Direct Growth?
     - What is the minimum SIP amount for HDFC Small Cap Fund Direct Growth?
3. **Transcript**
   - User bubbles (plain text question)
   - Assistant bubbles with a fixed internal order:
     1. Short paragraph (1–3 sentences joined)
     2. Exactly one citation as a clear text link (URL visible or readable label + URL)
     3. Footer line: `Last updated from sources: YYYY-MM-DD`
   - Optional subtle kind cue for designers (do not over-badge): factual / process / refusal / performance / clarify / PII — prefer tone via color of a thin accent bar, not emoji or sticker chips
4. **Composer**
   - Single text field, placeholder: `Ask a factual question`
   - Max length 500 characters (show a quiet character count optional)
   - Send button; disabled / loading state while a reply is in flight
   - One-line inline error under the composer for network failures (never invent an answer client-side)

## Hard UI exclusions (compliance)

Do **not** design any of the following:

- Email, phone, PAN, Aadhaar, folio, OTP, KYC, or file-upload fields
- Sign-in, signup, cookies consent walls that store identity, “save chat”, or local history panels
- Compare-funds widgets, star ratings, “recommended for you”, return charts, CAGR calculators, or “Invest now” CTAs
- Multi-fund tables or ranked lists in the empty state
- Floating promo badges, confetti, or AI sparkle motifs over the chat

## States to design (full set)

Produce screens or artboards for:

1. **Empty / first load** — header + disclaimer + welcome + 3 examples + idle composer
2. **Factual answer** — e.g. expense ratio reply with one official link + footer
3. **Refusal** — polite decline for “Should I invest…?” with an AMFI/SEBI education link (not a scheme fact)
4. **Performance redirect** — returns question: points to official factsheet only; no invented return numbers
5. **Clarify** — asks which of the five schemes when the field is clear but the fund is not
6. **PII refusal** — user pasted an email; assistant refuses without echoing the email
7. **Loading** — Send disabled, subtle progress (no fake streaming numbers)
8. **Error** — one-line failure under composer
9. **Mobile** — same single composition, thumb-reachable composer, readable bubbles, no horizontal overflow

## Content samples for realistic mock data

Use these five scheme display names if you show a clarify list:

- HDFC Mid Cap Fund – Direct Growth  
- HDFC Small Cap Fund – Direct Growth  
- HDFC Large Cap Fund – Direct Growth  
- HDFC Silver ETF FoF – Direct Growth  
- HDFC Multi Cap Fund – Direct Growth  

Sample factual assistant body:  
`The expense ratio of HDFC Large Cap Fund – Direct Growth is 0.98%.`  
Citation: one `hdfcfund.com` or allowlisted Groww scheme URL.  
Footer: `Last updated from sources: 2026-10-31`

Sample refusal body tone: polite, facts-only invitation, one educational link — never “I recommend”.

## Visual direction

- One calm composition, not a dashboard of cards
- Expressive but serious typography (display + clean body); avoid default Inter/Roboto/Arial stacks
- Soft atmospheric background (subtle gradient or paper texture), not flat white and not neon dark mode
- Accent color that reads as institutional trust (deep teal, ink blue, or forest) — avoid purple-on-white AI clichés, terracotta-on-cream trendy templates, and glow/glassmorphism overload
- Cards only where interaction needs a container (example buttons, message bubbles). No card grid in the hero
- Motion: 2–3 quiet motions only (e.g. example chip press, bubble enter, send disabled fade) — no continuous sparkle

## Responsive

Desktop first around a centered column (~720–800px content width). Mobile: full-bleed vertical stack, sticky composer, large tap targets, disclaimer still visible without scrolling past the fold if possible.

## Deliverables expected from Stitch

- High-fidelity single-page chat UI covering the states above
- Separate mobile frames for empty, factual, and refusal
- Clear component notes for: header, disclaimer, example chips, user bubble, assistant bubble (sentences / link / footer), composer, loading, error
- Export-ready layout that can be implemented as static HTML + CSS + vanilla JS (no React required)

## Success criteria for the design

A first-time user must see the product name and the disclaimer before typing. They must understand this answers facts only. Nothing in the UI invites them to enter identity data or compare funds for advice.
