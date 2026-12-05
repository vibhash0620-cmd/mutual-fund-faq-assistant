# Problem Statement: Mutual Fund FAQ Assistant (Facts-Only Q&A)

This document is the source of truth for the **Rag project**. It restates the full brief from `docs/problemStatement.txt` in structured form so implementation, UI, and documentation stay aligned with the original constraints.

**Product name (working):** Mutual Fund FAQ Assistant  
**Approach:** Lightweight Retrieval-Augmented Generation (RAG)  
**Reference product context:** Groww  
**Selected AMC (from prescribed URLs):** HDFC Mutual Fund  
**Disclaimer (must appear in the UI):** `Facts-only. No investment advice.`

---

## Overview

The objective is to build a **facts-only FAQ assistant** for mutual fund schemes, using Groww as the reference product context. The assistant answers **objective, verifiable** queries about mutual funds by retrieving information exclusively from official public sources: AMC (Asset Management Company) websites, AMFI, and SEBI.

The system must **strictly avoid investment advice, opinions, or recommendations**. Every response must include a **single, clear source link** and follow the defined constraints on clarity, accuracy, and compliance.

---

## Objective

Design and implement a lightweight RAG-based assistant that:

- Answers factual queries about mutual fund schemes
- Uses a curated corpus of official documents
- Provides concise, source-backed responses

---

## Target Users

- Retail investors comparing mutual fund schemes
- Customer support and content teams handling repetitive mutual fund queries

---

## Scope of Work

### 1. Corpus Definition

- Select **one** Asset Management Company (AMC). The prescribed scheme URLs are all HDFC funds, so the corpus AMC is **HDFC Mutual Fund**.
- Use the Groww URLs below as the data source (examples of categories such as large-cap, flexi-cap, ELSS).

| # | Scheme | Category (from URL) | URL |
|---|--------|---------------------|-----|
| 1 | HDFC Mid Cap Fund – Direct Growth | Mid-cap | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| 2 | HDFC Small Cap Fund – Direct Growth | Small-cap | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| 3 | HDFC Large Cap Fund – Direct Growth | Large-cap | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 4 | HDFC Silver ETF FoF – Direct Growth | Silver ETF Fund of Funds | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| 5 | HDFC Multi Cap Fund – Direct Growth | Multi-cap | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

### 2. FAQ Assistant Requirements

The assistant must answer **facts-only** queries, such as:

| Topic | Example intent |
|-------|----------------|
| Expense ratio | Current expense ratio of a named scheme |
| Exit load | Exit load slab / holding-period details |
| Minimum SIP | Minimum SIP amount |
| ELSS lock-in | Lock-in period for ELSS schemes |
| Riskometer | Riskometer classification |
| Benchmark | Benchmark index of a scheme |
| Statements / reports | Process to download statements or capital gains reports |

Each answer must:

1. Be at most **3 sentences**
2. Include **exactly one citation link**
3. Include this footer: `Last updated from sources: <date>`

### 3. Refusal Handling

The assistant must **refuse** non-factual or advisory queries, such as:

- “Should I invest in this fund?”
- “Which fund is better?”

Refusal responses must:

- Be polite and clearly worded
- Reinforce the facts-only limitation
- Provide a relevant educational link (for example an AMFI or SEBI resource)

### 4. User Interface (Minimal)

The solution must include a simple interface with:

- A welcome message
- Three example questions
- A visible disclaimer: `Facts-only. No investment advice.`

---

## Constraints

### Data and Sources

- Use only official public sources: AMC, AMFI, SEBI
- Do **not** use third-party blogs or aggregator websites

> **Corpus note:** The brief both requires official AMC / AMFI / SEBI sources and lists Groww scheme pages as the corpus URLs. Groww is a distribution / aggregator platform. Treat the five Groww URLs as the **specified corpus**, and use AMC / AMFI / SEBI for educational / refusal links, factsheet links, and any supplementary official citation. Document this tension as a **known limitation** in the README.

### Privacy and Security

Do **not** collect, store, or process:

- PAN or Aadhaar numbers
- Account numbers
- OTPs
- Email addresses or phone numbers

### Content Restrictions

- No investment advice or recommendations
- No performance comparisons or return calculations
- For performance-related queries, provide a link to the **official factsheet only**

### Transparency

- Responses must be short, factual, and verifiable
- Every answer must include a source link and a last-updated date

---

## Expected Deliverables

1. **README document** containing:
   - Setup instructions
   - Selected AMC and schemes
   - Architecture overview (RAG approach)
   - Known limitations
2. **Disclaimer snippet:** `Facts-only. No investment advice.`
3. **Working assistant** that meets the FAQ, refusal, citation, and UI requirements above

---

## Success Criteria

- Accurate retrieval of factual mutual fund information
- Strict adherence to facts-only responses
- Consistent inclusion of valid source citations
- Proper refusal of advisory queries
- Clean, minimal, and user-friendly interface

---

## Requirements Checklist

Use this as the implementation acceptance list.

| Area | Requirement |
|------|-------------|
| Domain | Facts-only mutual fund FAQ; Groww as product context |
| AMC | One AMC: HDFC Mutual Fund |
| Corpus | Five prescribed Groww Direct Growth scheme URLs |
| Retrieval | Lightweight RAG over a curated official corpus |
| Answerable facts | Expense ratio, exit load, min SIP, ELSS lock-in, riskometer, benchmark, statement / capital-gains download process |
| Response length | Maximum 3 sentences |
| Citations | Exactly one source link per answer |
| Footer | `Last updated from sources: <date>` |
| Advice | Refuse; polite; restates facts-only limit; AMFI/SEBI educational link |
| Performance queries | Official factsheet link only; no comparisons or return calculations |
| UI | Welcome message, three example questions, visible disclaimer |
| Disclaimer copy | `Facts-only. No investment advice.` |
| Privacy | No PAN, Aadhaar, account numbers, OTPs, email, or phone |
| Docs | README with setup, AMC/schemes, RAG architecture, known limitations |

---

## Out of Scope (Implied by the Brief)

The following are **not** part of this problem statement and must not be added as product behavior:

- Personalized portfolio advice or “should I buy / sell” recommendations
- Ranking or “which fund is better” comparisons
- Computing or quoting returns, CAGR, or performance tables in the answer body
- Collecting KYC or account identifiers
- Expanding the corpus beyond the five listed schemes / the selected AMC unless the brief is revised

---

## Summary

Build a **trustworthy, transparent, and compliant** mutual fund FAQ assistant that prioritizes **accuracy over intelligence**. Users should receive only verified, source-backed financial information, with no advisory bias or speculative content.
