/**
 * Vercel serverless FAQ endpoint.
 * Serves the UI contract { kind, sentences, citation_url, footer, disclaimer }
 * from the curated facts corpus when Render is down or running a mismatched API.
 */
const fs = require("fs");
const path = require("path");

const MAX_LEN = 500;
const DISCLAIMER = "Facts-only. No investment advice.";

const FIELD_PATTERNS = [
  [/\b(?:total\s+)?expense\s+ratio\b|\bter\b/i, "expense_ratio"],
  [/\bexit\s+loads?\b/i, "exit_load"],
  [/\b(?:min(?:imum)?\s+)?sip\b|\bminimum\s+(?:investment|amount|sip)\b/i, "min_sip"],
  [/\briskometer\b|\brisk\s+(?:level|category|o[\s-]?meter)\b/i, "riskometer"],
  [/\bbenchmark\b/i, "benchmark"],
  [/\block[\s-]?ins?\b|\belss\b/i, "elss_lockin"],
];

const FIELD_LABELS = {
  expense_ratio: "expense ratio",
  exit_load: "exit load",
  min_sip: "minimum SIP amount",
  elss_lockin: "ELSS lock-in",
  riskometer: "riskometer classification",
  benchmark: "benchmark",
};

const ADVICE_RE =
  /\b(should i invest|recommend|worth investing|better than|which is better|best fund|guaranteed)\b/i;
const RETURNS_RE =
  /\b(return|returns|cagr|nav history|performance|past performance|1y|3y|5y)\b/i;
const PII_RE =
  /\b([A-Z]{5}\d{4}[A-Z]|\d{4}\s?\d{4}\s?\d{4}|\b\d{10}\b|[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})\b/i;

function loadJson(name) {
  const filePath = path.join(__dirname, "..", "data", name);
  return JSON.parse(fs.readFileSync(filePath, "utf8"));
}

function normalize(value) {
  return String(value || "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[–—-]/g, " ")
    .replace(/[^\w\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function detectField(message) {
  for (const [pattern, field] of FIELD_PATTERNS) {
    if (pattern.test(message)) {
      return field;
    }
  }
  return null;
}

function resolveSchemes(message, schemes) {
  const normalized = normalize(message);
  const matched = [];
  const seen = new Set();
  const aliasRows = [];
  for (const scheme of schemes) {
    for (const alias of scheme.aliases || []) {
      aliasRows.push([normalize(alias), scheme.scheme_id, alias]);
    }
    aliasRows.push([normalize(scheme.display_name), scheme.scheme_id, scheme.display_name]);
  }
  aliasRows.sort((a, b) => b[0].length - a[0].length);
  for (const [aliasNorm, schemeId] of aliasRows) {
    if (!aliasNorm || seen.has(schemeId)) {
      continue;
    }
    if (normalized.includes(aliasNorm)) {
      matched.push(schemeId);
      seen.add(schemeId);
    }
  }
  return matched;
}

function footerFor(sourceDate) {
  return `Last updated from sources: ${sourceDate}`;
}

function pack(kind, sentences, citationUrl, sourceDate, disclaimer) {
  return {
    kind,
    sentences,
    citation_url: citationUrl,
    footer: footerFor(sourceDate),
    disclaimer: disclaimer || DISCLAIMER,
  };
}

function factualSentence(field, displayName, value) {
  const clean = String(value || "").trim();
  if (field === "exit_load") {
    return `The published exit load for ${displayName} is: ${clean}${clean.endsWith(".") ? "" : "."}`;
  }
  if (field === "riskometer") {
    return `The riskometer classification for ${displayName} is ${clean}.`;
  }
  if (field === "benchmark") {
    return `The benchmark for ${displayName} is ${clean}.`;
  }
  if (field === "min_sip") {
    return `The minimum SIP amount for ${displayName} is ${clean}.`;
  }
  if (field === "elss_lockin") {
    return `The ELSS lock-in for ${displayName} is ${clean}.`;
  }
  const label = FIELD_LABELS[field] || "value";
  const sentence = `The ${label} for ${displayName} is ${clean}`;
  return sentence.endsWith(".") ? sentence : `${sentence}.`;
}

function answerMessage(message) {
  const catalog = loadJson("catalog.json");
  const facts = loadJson("facts.json");
  const schemes = catalog.schemes || [];
  const edu = catalog.educational_url || "https://www.amfiindia.com/investor";
  const catalogDate = catalog.catalog_date || "2026-12-04";
  const disclaimer = catalog.disclaimer || DISCLAIMER;
  const text = String(message || "").trim();

  if (!text || text.length > MAX_LEN) {
    return pack(
      "decline",
      [
        `Please send a short factual question of at most ${MAX_LEN} characters.`,
        "Ask about one HDFC Direct Growth scheme fact such as expense ratio or exit load.",
      ],
      edu,
      catalogDate,
      disclaimer
    );
  }

  if (PII_RE.test(text)) {
    return pack(
      "pii",
      [
        "Please do not send PAN, Aadhaar, account numbers, OTP codes, email addresses, or phone numbers.",
        "Ask a facts-only question about one of the five HDFC Direct Growth schemes instead.",
      ],
      edu,
      catalogDate,
      disclaimer
    );
  }

  if (ADVICE_RE.test(text)) {
    return pack(
      "refusal",
      [
        "I can only share factual, source-backed information about these schemes, not investment advice or fund comparisons.",
        "Please use the official investor education link for general guidance.",
      ],
      edu,
      catalogDate,
      disclaimer
    );
  }

  const schemeIds = resolveSchemes(text, schemes);
  const field = detectField(text);
  const names = schemes.map((s) => s.display_name).join("; ");

  if (RETURNS_RE.test(text)) {
    if (schemeIds.length !== 1) {
      return pack(
        "clarify",
        ["Please name which of the five schemes you mean.", `I cover: ${names}.`],
        edu,
        catalogDate,
        disclaimer
      );
    }
    const scheme = schemes.find((s) => s.scheme_id === schemeIds[0]);
    return pack(
      "performance",
      [
        `This assistant does not calculate or report returns for ${scheme.display_name}.`,
        "Please check the official scheme factsheet for published performance data.",
      ],
      scheme.factsheet_url || edu,
      catalogDate,
      disclaimer
    );
  }

  if (field && schemeIds.length !== 1) {
    return pack(
      "clarify",
      ["Please name which of the five schemes you mean.", `I cover: ${names}.`],
      edu,
      catalogDate,
      disclaimer
    );
  }

  if (field && schemeIds.length === 1) {
    const scheme = schemes.find((s) => s.scheme_id === schemeIds[0]);
    const fact = facts.find((row) => row.scheme_id === schemeIds[0] && row.field === field);
    if (!fact) {
      return pack(
        "decline",
        [
          "The local corpus does not contain a verified answer for that question.",
          "Try a factual question about expense ratio, exit load, minimum SIP, riskometer, or benchmark for one of the five HDFC schemes.",
        ],
        edu,
        catalogDate,
        disclaimer
      );
    }
    return pack(
      "factual",
      [factualSentence(field, scheme.display_name, fact.value_text)],
      fact.source_url || scheme.factsheet_url || edu,
      fact.source_date || catalogDate,
      disclaimer
    );
  }

  return pack(
    "decline",
    [
      "The local corpus does not contain a verified answer for that question.",
      "Try a factual question about expense ratio, exit load, minimum SIP, riskometer, or benchmark for one of the five HDFC schemes.",
    ],
    edu,
    catalogDate,
    disclaimer
  );
}

module.exports = async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");

  if (req.method === "OPTIONS") {
    res.statusCode = 204;
    res.end();
    return;
  }

  if (req.method !== "POST") {
    res.statusCode = 405;
    res.setHeader("Content-Type", "application/json");
    res.end(JSON.stringify({ error: "Method not allowed" }));
    return;
  }

  try {
    const body = typeof req.body === "string" ? JSON.parse(req.body || "{}") : req.body || {};
    const message = body.message || body.query || "";
    const payload = answerMessage(message);
    res.statusCode = 200;
    res.setHeader("Content-Type", "application/json");
    res.end(JSON.stringify(payload));
  } catch (err) {
    res.statusCode = 500;
    res.setHeader("Content-Type", "application/json");
    res.end(
      JSON.stringify({
        kind: "decline",
        sentences: [
          "Unable to answer right now.",
          "Please try again in a moment.",
        ],
        citation_url: "https://www.amfiindia.com/investor",
        footer: footerFor("2026-12-04"),
        disclaimer: DISCLAIMER,
        error: String(err && err.message ? err.message : err),
      })
    );
  }
};

module.exports.answerMessage = answerMessage;
