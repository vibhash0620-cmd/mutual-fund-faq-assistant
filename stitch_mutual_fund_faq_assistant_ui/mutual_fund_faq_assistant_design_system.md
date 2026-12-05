---
name: "Mutual Fund FAQ Assistant — Design System"
description: "Calm, institutional-trust editorial design system for a facts-only HDFC Mutual Fund scheme FAQ web assistant."
---

## Overview

Mutual Fund FAQ Assistant is a constrained, facts-only financial education product for retail investors and support agents asking objective questions about five HDFC Mutual Fund Direct Growth schemes. The visual language communicates **institutional trust, editorial clarity, and deliberate restraint** — calm fintech education rather than trading terminals, portfolio dashboards, or flashy AI chatbots.

The design pairs a serene, paper-soft atmospheric canvas with deep institutional teal-ink accents, serious editorial serif display typography (`Crimson Pro`), and clean humanist sans-serif body copy (`Commissioner`). Every layout decision prioritizes scannability, permanent visibility of the facts-only disclaimer, and zero clutter.

## Colors

The palette is anchored in a deep institutional teal (`#0F4C5C` / `#003441`) paired with cool, paper-soft neutral surfaces (`#F9F9FA`, `#F3F4F5`) and warm amber-bronze (`#7F562A`) for polite refusal and clarification cues. Light mode is the primary experience.

- **Primary (`#003441` / `#0F4C5C`):** Institutional teal-ink for primary actions, send button, citation links, and user question bubbles.
- **Secondary (`#4E6168`):** Muted slate for supporting metadata, timestamps, and secondary labels.
- **Tertiary (`#7F562A` / `#482700`):** Warm bronze-amber used sparingly for polite refusal and clarification accent bars.
- **Error (`#BA1A1A`):** Reserved strictly for inline network errors and PII refusal cues.
- **Kind Cue Accents:** Thin 3px left accent bars on assistant bubbles signal reply category (`kind-factual`, `kind-process`, `kind-refusal`, `kind-performance`, `kind-clarify`, `kind-pii`) without noisy badges or emojis.

```yaml
colors:
  kind-factual: "#0F4C5C"
  kind-process: "#4E6168"
  kind-refusal: "#7F562A"
  kind-performance: "#306576"
  kind-clarify: "#643E14"
  kind-pii: "#BA1A1A"
  light:
    primary: "#003441"
    on-primary: "#FFFFFF"
    primary-container: "#0F4C5C"
    on-primary-container: "#FFFFFF"
    secondary: "#4E6168"
    on-secondary: "#FFFFFF"
    secondary-container: "#CFE3EB"
    on-secondary-container: "#151D20"
    tertiary: "#482700"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#FFEEE0"
    on-tertiary-container: "#492901"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#F9F9FA"
    on-background: "#191C1D"
    surface: "#F9F9FA"
    surface-dim: "#D9DADB"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F3F4F5"
    surface-container: "#EDEEEF"
    surface-container-high: "#E7E8E9"
    surface-container-highest: "#E1E2E4"
    on-surface: "#191C1D"
    surface-variant: "#DCE4E7"
    on-surface-variant: "#40484B"
    outline: "#70787C"
    outline-variant: "#C0C8CB"
    inverse-surface: "#2E3132"
    inverse-on-surface: "#F0F1F2"
    inverse-primary: "#9ACEE1"
  dark:
    primary: "#9ACEE1"
    on-primary: "#003542"
    primary-container: "#0F4C5C"
    on-primary-container: "#FFFFFF"
    secondary: "#B6CAD2"
    on-secondary: "#21333A"
    secondary-container: "#394C53"
    on-secondary-container: "#E0F4FD"
    tertiary: "#F3BC87"
    on-tertiary: "#492901"
    tertiary-container: "#623D13"
    on-tertiary-container: "#FFEEE0"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#111415"
    on-background: "#E1E2E4"
    surface: "#111415"
    surface-dim: "#111415"
    surface-bright: "#37393B"
    surface-container-lowest: "#0C0F10"
    surface-container-low: "#191C1D"
    surface-container: "#1D2021"
    surface-container-high: "#282A2B"
    surface-container-highest: "#333536"
    on-surface: "#E1E2E4"
    surface-variant: "#40484B"
    on-surface-variant: "#C0C8CB"
    outline: "#8A9295"
    outline-variant: "#40484B"
    inverse-surface: "#E1E2E4"
    inverse-on-surface: "#2E3132"
    inverse-primary: "#306576"
```

## Typography

A disciplined editorial pairing: **Crimson Pro** brings institutional authority to the product name and section headers, while **Commissioner** provides crisp, humanist legibility for questions, answers, and source citations. **Source Code Pro** is reserved for source dates, character counts, and URL paths where tabular alignment aids scanning.

```yaml
typography:
  display-lg:
    fontFamily: "Crimson Pro"
    fontSize: 38px
    fontWeight: 600
    lineHeight: 44px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Crimson Pro"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Crimson Pro"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: -0.2px
  title-md:
    fontFamily: "Commissioner"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Commissioner"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 25px
    letterSpacing: 0px
  body-md:
    fontFamily: "Commissioner"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 23px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Commissioner"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 19px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Commissioner"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Commissioner"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Commissioner"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop uses a **Fixed-Max-Width Centered Column** (`760px` max content width within a `1280px` viewport) with generous atmospheric breathing room around the conversation column. Mobile (`390px`) uses a **Full-Bleed Vertical Stack** with `16px` horizontal page margins, a sticky bottom composer, and a compact header that keeps both the product name and the facts-only disclaimer visible above the fold.

A strict `4px` / `8px` spacing scale governs all internal component padding and vertical rhythm.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 24px
```

## Elevation & Depth

Depth is achieved through **tonal layering and low-contrast hairline borders** (`outline-variant`), avoiding heavy drop shadows, neon glows, or glassmorphism (`backdrop-blur`). The soft atmospheric page background (`surface-container-low` / subtle top-to-bottom paper gradient) lets the elevated white (`surface-container-lowest`) assistant bubbles, example chips, and composer dock read as crisp paper sheets.

## Shapes

Restrained, architectural corners: `8px`–`12px` for message bubbles and example chips, `16px` for the composer dock, and `9999px` (pill) strictly for the permanent disclaimer badge and send button.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Motion is quiet, deliberate, and limited to three purposeful interactions: example-chip press feedback, subtle message bubble entrance, and send-button disabled state fade. No continuous animations, pulsing dots, or decorative sparkles. Honours `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Objective, calm, and precise. Never conversational filler, never "I recommend", never speculative return numbers.
- **Capitalisation:** Sentence case for all UI labels, example questions, and disclaimers; official scheme names retain their exact title casing (e.g., `HDFC Large Cap Fund – Direct Growth`).
- **Assistant Bubble Anatomy:** Fixed 3-part internal order: (1) 1–3 concise factual sentences, (2) exactly one official citation link (`hdfcfund.com` or allowlisted `groww.in` / `amfiindia.com` / `sebi.gov.in`), (3) `Last updated from sources: YYYY-MM-DD` in `mono-sm`.
- **Errors & Refusals:** Plain one-line error under the composer for network failures; polite, non-judgmental refusal for advice or PII without echoing sensitive input.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
