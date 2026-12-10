(() => {
  const API_BASE = (window.APP_CONFIG && window.APP_CONFIG.apiBase) || "";
  const MAX_LEN = 500;
  const KIND_CLASS = {
    factual: "kind-factual",
    process: "kind-process",
    refusal: "kind-refusal",
    performance: "kind-performance",
    clarify: "kind-clarify",
    pii: "kind-pii",
    decline: "kind-decline",
  };
  const KIND_LABEL = {
    factual: "Factual answer",
    process: "How-to answer",
    refusal: "Outside advice scope",
    performance: "Official source redirect",
    clarify: "Needs a scheme",
    pii: "Personal data refused",
    decline: "Out of scope",
  };
  const TOPIC_STARTERS = [
    {
      label: "Expense ratio",
      icon: "percent",
      tone: "teal",
      prompt: "What is the expense ratio of ",
    },
    {
      label: "Exit load",
      icon: "logout",
      tone: "amber",
      prompt: "What is the exit load of ",
    },
    {
      label: "Minimum SIP",
      icon: "payments",
      tone: "green",
      prompt: "What is the minimum SIP amount for ",
    },
    {
      label: "Riskometer",
      icon: "speed",
      tone: "coral",
      prompt: "What is the riskometer level of ",
    },
    {
      label: "Benchmark",
      icon: "candlestick_chart",
      tone: "sky",
      prompt: "What is the benchmark of ",
    },
  ];
  const EXAMPLE_TONES = ["teal", "amber", "green"];
  const EXAMPLE_ICONS = ["insights", "trending_down", "savings"];

  const disclaimerEl = document.getElementById("disclaimer");
  const welcomeStripEl = document.getElementById("welcome-strip");
  const topicsEl = document.getElementById("topics");
  const schemeRailEl = document.getElementById("scheme-rail");
  const examplesEl = document.getElementById("examples");
  const transcriptEl = document.getElementById("transcript");
  const errorEl = document.getElementById("error");
  const formEl = document.getElementById("composer");
  const shellEl = document.getElementById("composer-shell");
  const inputEl = document.getElementById("message");
  const sendEl = document.getElementById("send");
  const sendLabelEl = document.getElementById("send-label");
  const charCountEl = document.getElementById("char-count");

  let inFlight = false;
  let schemes = [];
  let lastUserMessage = "";
  let statusRowEl = null;
  let activeTopicPrompt = "";

  function updateCharCount() {
    charCountEl.textContent = `${inputEl.value.length} / ${MAX_LEN}`;
  }

  function setError(message) {
    if (!message) {
      errorEl.hidden = true;
      errorEl.textContent = "";
      shellEl.classList.remove("is-error");
      inputEl.removeAttribute("aria-invalid");
      return;
    }
    errorEl.hidden = false;
    errorEl.textContent = message;
    shellEl.classList.add("is-error");
    inputEl.setAttribute("aria-invalid", "true");
  }

  function hideWelcome() {
    welcomeStripEl.classList.add("is-hidden");
    transcriptEl.classList.remove("is-empty");
  }

  function setBusy(busy) {
    inFlight = busy;
    sendEl.disabled = busy;
    sendEl.classList.toggle("is-busy", busy);
    inputEl.disabled = busy;
    shellEl.classList.toggle("is-busy", busy);
    sendLabelEl.textContent = busy ? "Sending…" : "Ask";
    examplesEl.querySelectorAll("button").forEach((btn) => {
      btn.disabled = busy;
    });
    topicsEl.querySelectorAll("button").forEach((btn) => {
      btn.disabled = busy;
    });
    transcriptEl.querySelectorAll(".scheme-chip").forEach((btn) => {
      btn.disabled = busy;
    });
  }

  function clearStatus() {
    if (statusRowEl && statusRowEl.parentNode) {
      statusRowEl.remove();
    }
    statusRowEl = null;
  }

  function showStatus() {
    clearStatus();
    const row = document.createElement("div");
    row.className = "row status";
    row.setAttribute("role", "status");
    row.setAttribute("aria-live", "polite");
    row.innerHTML = `
      <div class="status-chip">
        <span class="spin" aria-hidden="true"></span>
        <span>Checking curated scheme sources…</span>
      </div>
    `;
    transcriptEl.appendChild(row);
    statusRowEl = row;
    row.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function appendUser(text) {
    const row = document.createElement("div");
    row.className = "row user";
    const bubble = document.createElement("article");
    bubble.className = "bubble user";
    const body = document.createElement("p");
    body.className = "body";
    body.textContent = text;
    bubble.appendChild(body);
    row.appendChild(bubble);
    transcriptEl.appendChild(row);
    row.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function citationLabel(url) {
    try {
      const host = new URL(url).hostname.replace(/^www\./, "");
      return `${host}: ${url}`;
    } catch (_err) {
      return url;
    }
  }

  function appendSchemeChips(block) {
    if (!schemes.length) {
      return;
    }
    const group = document.createElement("div");
    group.className = "scheme-chips";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", "Select a scheme");
    schemes.forEach((scheme) => {
      const name = scheme.display_name || scheme;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "scheme-chip";
      button.textContent = name;
      button.addEventListener("click", () => {
        if (activeTopicPrompt) {
          sendMessage(`${activeTopicPrompt}${name}?`);
          activeTopicPrompt = "";
          return;
        }
        const prior = lastUserMessage || "Tell me the facts";
        sendMessage(`${name}: ${prior}`);
      });
      group.appendChild(button);
    });
    block.appendChild(group);
  }

  function appendAssistant(payload) {
    const kind = (payload.kind || "factual").toLowerCase();
    const kindClass = KIND_CLASS[kind] || KIND_CLASS.factual;

    const block = document.createElement("div");
    block.className = kind === "clarify" ? "row clarify-block" : "row assistant";

    const bubble = document.createElement("article");
    bubble.className = `bubble assistant ${kindClass}`;

    const bar = document.createElement("div");
    bar.className = "kind-bar";
    bar.setAttribute("aria-hidden", "true");

    const stack = document.createElement("div");
    stack.className = "stack";

    const kindLabel = document.createElement("p");
    kindLabel.className = "kind-label";
    kindLabel.textContent = KIND_LABEL[kind] || KIND_LABEL.factual;

    const body = document.createElement("p");
    body.className = "body";
    const sentences = Array.isArray(payload.sentences) ? payload.sentences : [];
    body.textContent = sentences.join(" ");

    const citationRow = document.createElement("div");
    citationRow.className = "citation-row";
    const citationIcon = document.createElement("span");
    citationIcon.className = "material-symbols-outlined";
    citationIcon.setAttribute("aria-hidden", "true");
    citationIcon.textContent = "link";
    const citation = document.createElement("a");
    citation.className = "citation";
    citation.href = payload.citation_url || "#";
    citation.target = "_blank";
    citation.rel = "noopener noreferrer";
    citation.textContent = citationLabel(payload.citation_url || "");
    citationRow.append(citationIcon, citation);

    const footer = document.createElement("p");
    footer.className = "footer";
    const footerIcon = document.createElement("span");
    footerIcon.className = "material-symbols-outlined";
    footerIcon.setAttribute("aria-hidden", "true");
    footerIcon.textContent = "schedule";
    const footerText = document.createElement("span");
    footerText.textContent = payload.footer || "";
    footer.append(footerIcon, footerText);

    stack.append(kindLabel, body, citationRow, footer);
    bubble.append(bar, stack);
    block.appendChild(bubble);

    if (kind === "clarify") {
      appendSchemeChips(block);
    }

    transcriptEl.appendChild(block);
    block.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  async function sendMessage(raw) {
    const message = (raw || "").trim();
    if (!message || inFlight) {
      return;
    }
    if (message.length > MAX_LEN) {
      setError(`Please keep questions to ${MAX_LEN} characters.`);
      return;
    }

    setError("");
    hideWelcome();
    lastUserMessage = message;
    appendUser(message);
    inputEl.value = "";
    updateCharCount();
    setBusy(true);
    showStatus();

    try {
      const response = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
      });

      if (!response.ok) {
        throw new Error(`Chat request failed (${response.status})`);
      }

      const payload = await response.json();
      if (!payload || !Array.isArray(payload.sentences) || !payload.citation_url) {
        throw new Error("Unexpected chat response shape");
      }
      clearStatus();
      appendAssistant(payload);
    } catch (err) {
      clearStatus();
      const detail = err && err.message ? String(err.message) : "";
      if (detail.includes("Unexpected chat response")) {
        setError(
          "The FAQ service returned an unexpected response. The backend may still be deploying — try again shortly."
        );
      } else {
        setError("Unable to reach the FAQ service. Check your connection and try again.");
      }
    } finally {
      setBusy(false);
      inputEl.focus();
    }
  }

  function renderTopics() {
    topicsEl.replaceChildren();
    TOPIC_STARTERS.forEach((topic) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `topic-chip tone-${topic.tone}`;
      button.setAttribute("data-topic", topic.label);

      const icon = document.createElement("span");
      icon.className = "material-symbols-outlined";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = topic.icon;

      const label = document.createElement("span");
      label.textContent = topic.label;

      button.append(icon, label);
      button.addEventListener("click", () => {
        if (!schemes.length) {
          inputEl.value = topic.prompt.trim();
          updateCharCount();
          inputEl.focus();
          return;
        }
        activeTopicPrompt = topic.prompt;
        hideWelcome();
        const promptRow = document.createElement("div");
        promptRow.className = "row clarify-block";
        const bubble = document.createElement("article");
        bubble.className = "bubble assistant kind-clarify";
        bubble.innerHTML = `
          <div class="kind-bar" aria-hidden="true"></div>
          <div class="stack">
            <p class="kind-label">Pick a scheme</p>
            <p class="body">Which scheme should I look up for ${topic.label.toLowerCase()}?</p>
          </div>
        `;
        promptRow.appendChild(bubble);
        appendSchemeChips(promptRow);
        transcriptEl.appendChild(promptRow);
        promptRow.scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
      topicsEl.appendChild(button);
    });
  }

  function renderSchemeRail(list) {
    schemeRailEl.replaceChildren();
    const tones = ["teal", "amber", "green", "coral", "sky"];
    (list || []).forEach((scheme, index) => {
      const name = scheme.display_name || scheme;
      const pill = document.createElement("span");
      pill.className = `scheme-pill tone-${tones[index % tones.length]}`;
      pill.setAttribute("role", "listitem");
      pill.textContent = name;
      schemeRailEl.appendChild(pill);
    });
  }

  function renderExamples(questions) {
    examplesEl.replaceChildren();
    (questions || []).slice(0, 3).forEach((question, index) => {
      const tone = EXAMPLE_TONES[index % EXAMPLE_TONES.length];
      const button = document.createElement("button");
      button.type = "button";
      button.className = `example-btn tone-${tone}`;
      button.setAttribute("data-example-question", question);

      const badge = document.createElement("span");
      badge.className = "example-badge";
      badge.setAttribute("aria-hidden", "true");
      const badgeIcon = document.createElement("span");
      badgeIcon.className = "material-symbols-outlined";
      badgeIcon.textContent = EXAMPLE_ICONS[index % EXAMPLE_ICONS.length];
      badge.appendChild(badgeIcon);

      const copy = document.createElement("span");
      copy.className = "example-copy";
      const eyebrow = document.createElement("span");
      eyebrow.className = "example-eyebrow";
      eyebrow.textContent = `Example ${index + 1}`;
      const label = document.createElement("span");
      label.className = "example-label";
      label.textContent = question;
      copy.append(eyebrow, label);

      const arrow = document.createElement("span");
      arrow.className = "material-symbols-outlined example-arrow";
      arrow.setAttribute("aria-hidden", "true");
      arrow.textContent = "arrow_forward";

      button.append(badge, copy, arrow);
      button.addEventListener("click", () => {
        sendMessage(question);
      });
      examplesEl.appendChild(button);
    });
  }

  function applyMeta(meta) {
    if (meta.disclaimer) {
      const textEl = disclaimerEl.querySelector(".disclaimer-text");
      if (textEl) {
        textEl.textContent = meta.disclaimer;
      }
    }
    schemes = Array.isArray(meta.schemes) ? meta.schemes : [];
    renderSchemeRail(schemes);
    renderExamples(meta.example_questions || []);
  }

  async function fetchMeta(url, timeoutMs = 4000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetch(url, { signal: controller.signal });
      if (!response.ok) {
        throw new Error(`meta failed (${response.status})`);
      }
      return response.json();
    } finally {
      clearTimeout(timer);
    }
  }

  async function loadMeta() {
    // On Vercel, prefer static meta.json so a cold/misconfigured Render API
    // cannot block disclaimer + example chips. Local uvicorn still prefers /meta.
    const candidates =
      API_BASE === "/api"
        ? ["/meta.json", `${API_BASE}/meta`, "/meta"]
        : [API_BASE ? `${API_BASE}/meta` : null, "/meta", "/meta.json"].filter(
            Boolean
          );

    let lastError = null;
    for (const url of candidates) {
      try {
        applyMeta(await fetchMeta(url));
        setError("");
        return;
      } catch (err) {
        lastError = err;
      }
    }
    setError("Could not load page details. Refresh and try again.");
    renderExamples([]);
    renderSchemeRail([]);
    if (lastError) {
      console.warn("meta bootstrap failed", lastError);
    }
  }

  formEl.addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage(inputEl.value);
  });

  inputEl.addEventListener("input", updateCharCount);

  inputEl.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage(inputEl.value);
    }
  });

  updateCharCount();
  renderTopics();
  loadMeta();
})();
