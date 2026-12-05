# Component Notes — Mutual Fund FAQ Assistant

Implementation and design notes for building the static HTML + CSS + vanilla JS single-page web UI.

---

## 1. Header
- **Structure:** Full-width top bar (`border-b`) housing a centered `760px` container.
- **Content:**
  - Product name (`<h1>`) at hero strength (`display-lg` 38px on desktop, `display-lg-mobile` 28px on mobile) in **Crimson Pro**. No invented bank logo.
  - Supporting line (`body-sm`): *"Facts-only HDFC scheme FAQ for expense ratio, exit load, SIP, riskometer, benchmark, and statement how-tos."*
  - Quiet secondary corpus label (`label-sm`): *"HDFC Mutual Fund corpus · Groww as ingest context"*.
- **Compliance:** No login, settings, account menu, or history sidebar.

## 2. Disclaimer
- **Placement:** Permanently visible inside the header, above the fold on both desktop (`1280px`) and mobile (`390px`), never hidden behind a modal or tooltip.
- **Copy:** `Facts-only. No investment advice.`
- **Styling:** Pill container (`rounded-full`, `bg-light-secondary-container`, `border-outline-variant`) with `verified_user` icon and `label-md` / `label-sm` text.

## 3. Example Chips (Welcome Strip)
- **Behavior:** Visible before the first message; collapses (`hidden`) once the user submits their first question.
- **Exact Copy:**
  1. `What is the expense ratio of HDFC Large Cap Fund Direct Growth?`
  2. `What is the exit load of HDFC Mid Cap Fund Direct Growth?`
  3. `What is the minimum SIP amount for HDFC Small Cap Fund Direct Growth?`
- **Interaction:** `min-h-[48px]` tap target, subtle border/background transition (`120ms ease-out`) on hover, and `active:scale-[0.99]` press feedback.

## 4. User Bubble
- **Alignment:** Right-aligned (`max-w-[82%]` desktop, `max-w-[88%]` mobile).
- **Styling:** Solid `bg-light-primary` (`#003441`) with `text-light-on-primary` (`#FFFFFF`), `rounded-md` (`12px`), plain-text `body-md` copy.

## 5. Assistant Bubble (Sentences / Link / Footer)
- **Fixed Internal Order:**
  1. **Short paragraph** (`1–3` joined sentences in `body-md`, `text-pretty`).
  2. **Exactly one citation** as a clear text link (`body-sm`, `underline underline-offset-4`, `break-all` so long URLs never overflow mobile).
  3. **Dated footer** (`mono-sm`, `tabular-nums`, separated by a hairline top border): `Last updated from sources: YYYY-MM-DD`.
- **Kind Cue Accent Bar:** A `3px` vertical left bar (`inset-y-0 left-0 w-[3px]`) conveys reply type via color without emoji or noisy badges:
  - `kind-factual`: `#0F4C5C`
  - `kind-process`: `#4E6168`
  - `kind-refusal`: `#7F562A`
  - `kind-performance`: `#306576`
  - `kind-clarify`: `#643E14`
  - `kind-pii`: `#BA1A1A`

## 6. Composer
- **Structure:** Single text `<input>` (`maxlength="500"`, placeholder `Ask a factual question`), quiet `0 / 500` monospace counter (`tabular-nums`), and pill Send button (`min-h-[40px]` desktop, `44x44px` icon button sticky at bottom on mobile).
- **Exclusions:** No file-upload, email, phone, PAN, Aadhaar, folio, OTP, or KYC inputs.

## 7. Loading State
- **Composer:** Input and Send button receive `disabled`, Send label switches to `Sending…` with `opacity-45` (`120ms` fade).
- **Transcript:** Single calm status row (`role="status"`, `aria-live="polite"`) with `hourglass_top` icon and *"Checking curated scheme sources…"* — no fake streaming numbers or pulsing dots.

## 8. Error State
- **Placement:** One-line inline alert (`role="alert"`, `text-light-error`) directly beneath the composer input container (`border-light-error`).
- **Behavior:** Never invents an answer client-side; prompts the user to check connection and retry.
