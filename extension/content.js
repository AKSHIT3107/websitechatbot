/**
 * PageMind Chrome Extension – content.js
 * Injects a floating AI chat widget into every webpage.
 * 
 * KEY FIX: Page content is extracted directly in the browser and sent
 * to the backend — no server-side fetching, no 403/connection errors.
 */

(function () {
  "use strict";

  // ─── Config ────────────────────────────────────────────────────────────────
  const API_BASE = "http://localhost:8000";
  const WIDGET_ID = "pagemind-widget-root";

  // ─── Guard: don't inject twice ─────────────────────────────────────────────
  if (document.getElementById(WIDGET_ID)) return;

  // ─── Session ID ────────────────────────────────────────────────────────────
  function getOrCreateSessionId() {
    const key = "pagemind_session_id";
    let sid = localStorage.getItem(key);
    if (!sid) {
      sid = "sess_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem(key, sid);
    }
    return sid;
  }

  const SESSION_ID = getOrCreateSessionId();
  const PAGE_URL = window.location.href;

  // ─── Extract page text directly from the browser DOM ───────────────────────
  function extractPageContent() {
    // Clone the document so we can safely remove elements
    const clone = document.cloneNode(true);

    // Remove noise elements
    const noiseSelectors = [
      "script", "style", "noscript", "nav", "footer", "header",
      "aside", "form", "button", "iframe", "svg", "canvas",
      "video", "audio", "img", "[aria-hidden='true']",
      ".cookie", ".banner", ".popup", ".modal", ".sidebar",
      ".advertisement", ".ad", "#cookie-banner"
    ];
    noiseSelectors.forEach(sel => {
      try {
        clone.querySelectorAll(sel).forEach(el => el.remove());
      } catch(e) {}
    });

    // Get text from body
    const body = clone.body || clone;
    let text = body.innerText || body.textContent || "";

    // Clean up whitespace
    text = text.replace(/\n{3,}/g, "\n\n").replace(/[ \t]{2,}/g, " ").trim();

    // Truncate to ~120k chars to stay within token limits
    const MAX = 120000;
    if (text.length > MAX) {
      text = text.slice(0, MAX) + "\n\n[Content truncated due to page length.]";
    }

    return text;
  }

  // ─── State ─────────────────────────────────────────────────────────────────
  let isLoading = false;
  const pageContent = extractPageContent(); // Extract once on load

  // ─── Build Widget HTML ─────────────────────────────────────────────────────
  const root = document.createElement("div");
  root.id = WIDGET_ID;
  root.setAttribute("aria-label", "PageMind AI Chat");

  root.innerHTML = `
    <div class="pm-widget" id="pm-widget">
      <div class="pm-header" id="pm-header">
        <div class="pm-header-left">
          <span class="pm-logo">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z" fill="currentColor" opacity="0.2"/>
              <path d="M8 12h8M12 8v8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            </svg>
          </span>
          <span class="pm-title">PageMind</span>
          <span class="pm-badge">AI</span>
        </div>
        <div class="pm-header-actions">
          <button class="pm-btn-icon" id="pm-minimize" title="Minimize" aria-label="Minimize chat">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
              <path d="M5 12h14" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            </svg>
          </button>
          <button class="pm-btn-icon pm-btn-close" id="pm-close" title="Close" aria-label="Close chat">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
              <path d="M18 6L6 18M6 6l12 12" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            </svg>
          </button>
        </div>
      </div>

      <div class="pm-body" id="pm-body">
        <div class="pm-messages" id="pm-messages">
          <div class="pm-msg pm-msg--assistant pm-msg--welcome">
            <div class="pm-msg-avatar">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="10" fill="currentColor" opacity="0.15"/>
                <path d="M9 12l2 2 4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              </svg>
            </div>
            <div class="pm-msg-content">
              <p>Hi! I've read this page (${Math.round(pageContent.length / 1000)}k chars). Ask me anything about it.</p>
              <span class="pm-msg-time">${formatTime()}</span>
            </div>
          </div>
        </div>

        <div class="pm-typing" id="pm-typing" aria-live="polite">
          <div class="pm-typing-avatar">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="10" fill="currentColor" opacity="0.15"/>
              <path d="M9 12l2 2 4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            </svg>
          </div>
          <div class="pm-typing-dots">
            <span></span><span></span><span></span>
          </div>
        </div>
      </div>

      <div class="pm-footer" id="pm-footer">
        <div class="pm-input-row">
          <textarea
            id="pm-input"
            class="pm-input"
            placeholder="Ask about this page…"
            rows="1"
            maxlength="500"
            aria-label="Your question"
          ></textarea>
          <button class="pm-send" id="pm-send" aria-label="Send message" title="Send">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
              <path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </button>
        </div>
        <div class="pm-url-tag">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none">
            <path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            <path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
          </svg>
          <span id="pm-url-display">${truncateUrl(PAGE_URL)}</span>
        </div>
      </div>
    </div>

    <button class="pm-bubble" id="pm-bubble" title="Open PageMind AI Chat" aria-label="Open AI chat" style="display:none;">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
        <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
      <span class="pm-bubble-dot" id="pm-bubble-dot"></span>
    </button>
  `;

  document.body.appendChild(root);

  // ─── DOM refs ───────────────────────────────────────────────────────────────
  const widget   = root.querySelector("#pm-widget");
  const bubble   = root.querySelector("#pm-bubble");
  const messages = root.querySelector("#pm-messages");
  const typing   = root.querySelector("#pm-typing");
  const input    = root.querySelector("#pm-input");
  const sendBtn  = root.querySelector("#pm-send");
  const minBtn   = root.querySelector("#pm-minimize");
  const closeBtn = root.querySelector("#pm-close");

  // ─── Helpers ───────────────────────────────────────────────────────────────
  function formatTime() {
    return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function truncateUrl(url) {
    try {
      const u = new URL(url);
      const display = u.hostname + u.pathname;
      return display.length > 40 ? display.slice(0, 40) + "…" : display;
    } catch { return url.slice(0, 40); }
  }

  function autoResizeInput() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 120) + "px";
  }

  function scrollToBottom() {
    messages.scrollTop = messages.scrollHeight;
  }

  function setLoading(state) {
    isLoading = state;
    sendBtn.disabled = state;
    input.disabled = state;
    typing.style.display = state ? "flex" : "none";
    if (state) scrollToBottom();
  }

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  // ─── Append message ────────────────────────────────────────────────────────
  function appendMessage(role, text) {
    const isAssistant = role === "assistant";
    const div = document.createElement("div");
    div.className = `pm-msg pm-msg--${role}`;

    const formatted = escapeHtml(text)
      .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\n/g, "<br>");

    div.innerHTML = `
      ${isAssistant ? `
        <div class="pm-msg-avatar">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
            <circle cx="12" cy="12" r="10" fill="currentColor" opacity="0.15"/>
            <path d="M9 12l2 2 4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
          </svg>
        </div>` : ""}
      <div class="pm-msg-content">
        <p>${formatted}</p>
        <span class="pm-msg-time">${formatTime()}</span>
      </div>
    `;

    messages.appendChild(div);
    scrollToBottom();
  }

  // ─── API call — sends page content directly, no server fetching ────────────
  async function sendMessage(question) {
    if (!question.trim() || isLoading) return;

    appendMessage("user", question);
    input.value = "";
    autoResizeInput();
    setLoading(true);

    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 60000);

      const res = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: PAGE_URL,
          question: question.trim(),
          session_id: SESSION_ID,
          page_content: pageContent,   // ← Send content from browser directly
        }),
        signal: controller.signal,
      });

      clearTimeout(timeout);

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Server error ${res.status}`);
      }

      const data = await res.json();
      appendMessage("assistant", data.answer || "Sorry, I couldn't generate a response.");

    } catch (err) {
      if (err.name === "AbortError") {
        appendMessage("assistant", "⏱️ Request timed out. Please try again.");
      } else if (err.message.includes("Failed to fetch")) {
        appendMessage("assistant", "❌ Cannot connect to the PageMind backend. Make sure the server is running at " + API_BASE);
      } else {
        appendMessage("assistant", `❌ Error: ${err.message}`);
      }
    } finally {
      setLoading(false);
    }
  }

  // ─── Events ────────────────────────────────────────────────────────────────
  sendBtn.addEventListener("click", () => sendMessage(input.value));

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(input.value);
    }
  });

  input.addEventListener("input", autoResizeInput);

  minBtn.addEventListener("click", () => {
    widget.style.display = "none";
    bubble.style.display = "flex";
  });

  closeBtn.addEventListener("click", () => {
    root.style.display = "none";
  });

  bubble.addEventListener("click", () => {
    widget.style.display = "flex";
    bubble.style.display = "none";
    scrollToBottom();
    input.focus();
  });

  setTimeout(() => input.focus(), 300);
})();
