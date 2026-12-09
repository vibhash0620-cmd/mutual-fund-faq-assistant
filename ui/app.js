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

  const disclaimerEl = document.getElementById("disclaimer");
  const welcomeStripEl = document.getElementById("welcome-strip");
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
        <span class="material-symbols-outlined" aria-hidden="true">hourglass_top</span>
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

    const body = document.createElement("p");
    body.className = "body";
    const sentences = Array.isArray(payload.sentences) ? payload.sentences : [];
    body.textContent = sentences.join(" ");

    const citation = document.createElement("a");
    citation.className = "citation";
    citation.href = payload.citation_url || "#";
    citation.target = "_blank";
    citation.rel = "noopener noreferrer";
    citation.textContent = citationLabel(payload.citation_url || "");

    const footer = document.createElement("p");
    footer.className = "footer";
    footer.textContent = payload.footer || "";

    stack.append(body, citation, footer);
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
        throw new Error("Unexpected chat response");
      }
      clearStatus();
      appendAssistant(payload);
    } catch (_err) {
      clearStatus();
      setError("Unable to reach the FAQ service. Check your connection and try again.");
    } finally {
      setBusy(false);
      inputEl.focus();
    }
  }

  function renderExamples(questions) {
    examplesEl.replaceChildren();
    (questions || []).slice(0, 3).forEach((question) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "example-btn";
      button.setAttribute("data-example-question", question);

      const label = document.createElement("span");
      label.textContent = question;

      const icon = document.createElement("span");
      icon.className = "material-symbols-outlined";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = "arrow_forward";

      button.append(label, icon);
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
  loadMeta();
})();
