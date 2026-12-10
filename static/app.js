import {
  deleteAnalysisHistory,
  fetchAnalysisHistory,
  getSessionUser,
  getSupabase,
  saveAnalysisHistory,
} from "/static/auth.js";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

let lastSingleResult = null;
let lastBatchResult = null;
let currentUser = null;

// Theme toggle
const themeBtn = $("#theme-toggle");
themeBtn.addEventListener("click", () => {
  const html = document.documentElement;
  const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
  themeBtn.textContent = next === "dark" ? "☀️ Light" : "🌙 Dark";
});

// Tabs
$$(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".tab").forEach((t) => {
      t.classList.remove("active");
      t.setAttribute("aria-selected", "false");
    });
    $$(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    btn.setAttribute("aria-selected", "true");
    $(`#tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// Word count indicator
const singleInput = $("#single-input");
singleInput.addEventListener("input", () => {
  const words = singleInput.value.trim() ? singleInput.value.trim().split(/\s+/).length : 0;
  $("#live-word-count").textContent = `${words} words · Unlimited length`;
});

// Load health & presets
async function init() {
  try {
    const hRes = await fetch("/api/health");
    if (hRes.ok) {
      const h = await hRes.json();
      $("#health-pill").textContent = `Cold Start: ${h.cold_start}`;
    }
  } catch (_) {}

  try {
    const sRes = await fetch("/api/samples");
    if (sRes.ok) {
      const { samples } = await sRes.json();
      const box = $("#presets-container");
      box.innerHTML = "";
      samples.forEach((s) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chip";
        chip.textContent = s.title;
        chip.addEventListener("click", () => {
          singleInput.value = s.text;
          $("#domain-select").value = s.domain;
          singleInput.dispatchEvent(new Event("input"));
          runSingleAnalysis();
        });
        box.appendChild(chip);
      });
    }
  } catch (_) {}

  await initAuth();
}

async function initAuth() {
  try {
    const supabase = await getSupabase();
    currentUser = await getSessionUser();
    updateAuthUI(currentUser);

    supabase.auth.onAuthStateChange((_event, session) => {
      currentUser = session?.user ?? null;
      updateAuthUI(currentUser);
    });

    $("#logout-btn")?.addEventListener("click", async () => {
      await supabase.auth.signOut();
      currentUser = null;
      updateAuthUI(null);
    });

    $("#refresh-history-btn")?.addEventListener("click", loadHistory);
  } catch (_) {
    // Graceful fallback: local analyzer still works offline without Supabase CDN
    updateAuthUI(null);
  }
}

function updateAuthUI(user) {
  const isSignedIn = Boolean(user);
  $("#auth-guest")?.classList.toggle("hidden", isSignedIn);
  $("#auth-user")?.classList.toggle("hidden", !isSignedIn);
  $("#autosave-wrap")?.classList.toggle("hidden", !isSignedIn);
  $("#history-logged-out")?.classList.toggle("hidden", isSignedIn);
  $("#history-logged-in")?.classList.toggle("hidden", !isSignedIn);
  $("#refresh-history-btn")?.classList.toggle("hidden", !isSignedIn);

  if (isSignedIn) {
    $("#user-email-pill").textContent = user.email || "Signed In";
    $("#privacy-text").textContent = "Synced to Supabase · RLS";
    loadHistory();
  } else {
    $("#privacy-text").textContent = "100% Local · Ephemeral";
    $("#save-status").textContent = "";
  }
}

async function loadHistory() {
  if (!currentUser) return;
  try {
    const rows = await fetchAnalysisHistory(30);
    const emptyEl = $("#history-empty");
    const wrapEl = $("#history-table-wrap");
    const tbody = $("#history-table tbody");

    if (!rows.length) {
      emptyEl.classList.remove("hidden");
      wrapEl.classList.add("hidden");
      return;
    }

    emptyEl.classList.add("hidden");
    wrapEl.classList.remove("hidden");
    tbody.innerHTML = rows
      .map((r) => {
        const dt = new Date(r.created_at).toLocaleString();
        const pol = Number(r.polarity);
        return `
          <tr>
            <td style="white-space:nowrap">${escapeHtml(dt)}</td>
            <td>${escapeHtml(r.input_preview)}</td>
            <td>${escapeHtml(r.domain)}</td>
            <td><span class="verdict-label ${labelClass(r.label)}" style="font-size:0.78rem">${escapeHtml(r.label)}</span></td>
            <td><strong>${pol >= 0 ? "+" : ""}${pol.toFixed(2)}</strong></td>
            <td style="white-space:nowrap">
              <button type="button" class="btn btn-ghost hist-load" data-text="${escapeHtml(r.input_preview)}" data-domain="${escapeHtml(r.domain)}" style="padding:0.25rem 0.55rem;font-size:0.78rem">Load</button>
              <button type="button" class="btn btn-ghost hist-del" data-id="${escapeHtml(r.id)}" style="padding:0.25rem 0.55rem;font-size:0.78rem;color:var(--neg)">Delete</button>
            </td>
          </tr>
        `;
      })
      .join("");

    $$("#history-table .hist-load").forEach((btn) => {
      btn.addEventListener("click", () => {
        singleInput.value = btn.dataset.text || "";
        $("#domain-select").value = btn.dataset.domain || "general";
        singleInput.dispatchEvent(new Event("input"));
        $$(".tab").find((t) => t.dataset.tab === "single")?.click();
        runSingleAnalysis(false);
      });
    });

    $$("#history-table .hist-del").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await deleteAnalysisHistory(btn.dataset.id);
        await loadHistory();
      });
    });
  } catch (err) {
    $("#history-status").textContent = `History error: ${err.message}`;
  }
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function labelClass(label) {
  if (label.startsWith("Positive")) return "pos";
  if (label.startsWith("Negative")) return "neg";
  if (label === "Mixed") return "mix";
  return "";
}

async function runSingleAnalysis(allowAutosave = true) {
  const text = singleInput.value;
  if (!text.trim()) return;

  const payload = {
    text,
    domain: $("#domain-select").value,
    clean_noise: $("#toggle-noise").checked,
    redact_pii: $("#toggle-pii").checked,
  };

  const res = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) return;
  const data = await res.json();
  lastSingleResult = data;
  renderSingleResult(data);

  if (allowAutosave && currentUser && $("#toggle-autosave")?.checked) {
    const statusEl = $("#save-status");
    statusEl.textContent = "Saving to Supabase...";
    try {
      const saved = await saveAnalysisHistory(data);
      if (saved.saved) {
        statusEl.textContent = "Saved to Supabase ✓";
        loadHistory();
      } else {
        statusEl.textContent = "";
      }
    } catch (err) {
      statusEl.textContent = `Save failed: ${err.message}`;
    }
  }
}

function renderSingleResult(data) {
  $("#empty-state").classList.add("hidden");
  $("#verdict-content").classList.remove("hidden");
  $("#details-grid").classList.remove("hidden");

  $("#latency-badge").textContent = `Analyzed in ${data.latency_ms} ms`;

  const lbl = $("#verdict-label");
  lbl.textContent = data.label;
  lbl.className = `verdict-label ${labelClass(data.label)}`;

  $("#verdict-submeta").textContent = `Domain: ${data.domain} · ${data.word_count} words`;
  $("#polarity-number").textContent = (data.polarity >= 0 ? "+" : "") + data.polarity.toFixed(2);

  // Polarity gauge (-1 to +1 mapped around 50%)
  const fill = $("#gauge-fill");
  const pct = Math.min(50, Math.abs(data.polarity) * 50);
  if (data.polarity >= 0) {
    fill.style.left = "50%";
    fill.style.width = `${pct}%`;
    fill.style.background = "var(--pos)";
  } else {
    fill.style.left = `${50 - pct}%`;
    fill.style.width = `${pct}%`;
    fill.style.background = "var(--neg)";
  }

  // Sarcasm & spam banners
  const sarcasmBanner = $("#sarcasm-banner");
  if (data.sarcasm_detected) {
    sarcasmBanner.classList.remove("hidden");
    sarcasmBanner.innerHTML = `<strong>Sarcasm Override Active (${Math.round(data.sarcasm_confidence * 100)}%):</strong> ${escapeHtml(data.sarcasm_cues.join("; "))}`;
  } else {
    sarcasmBanner.classList.add("hidden");
  }

  const spamBanner = $("#spam-banner");
  if (data.spam && data.spam.is_spam_suspected) {
    spamBanner.classList.remove("hidden");
    spamBanner.innerHTML = `<strong>Bot / Spam Signals Flagged:</strong> ${escapeHtml(data.spam.reasons.join(", "))}`;
  } else {
    spamBanner.classList.add("hidden");
  }

  $("#metric-confidence").textContent = `${Math.round(data.confidence * 100)}%`;
  $("#metric-objectivity").textContent = `${data.objectivity_label} (${Math.round(data.subjectivity * 100)}% subj)`;
  $("#metric-languages").textContent = data.languages.join(", ");
  $("#metric-chunks").textContent = `${data.chunk_count} chunk(s)`;

  renderExplainability(data.cleaned_text, data.contributions);
  renderAspects($("#aspects-list"), data.aspects, false);
  renderHygiene(data.hygiene);
  renderDocumentArc(data.chunks);
}

function renderExplainability(cleanedText, contributions) {
  const container = $("#explain-text");
  if (!cleanedText) {
    container.textContent = "(Empty after sanitization)";
    return;
  }

  // Use Array.from so JS slicing aligns with Python Unicode code-point offsets (e.g., emojis)
  const chars = Array.from(cleanedText);
  let cursor = 0;
  let out = "";
  const sorted = [...contributions].sort((a, b) => a.start - b.start);

  sorted.forEach((c, idx) => {
    if (c.start < cursor || c.end > chars.length) return;
    out += escapeHtml(chars.slice(cursor, c.start).join(""));
    const isCtx = c.tags.includes("negated") || c.tags.includes("domain_override");
    const cls = isCtx ? "tok-ctx" : c.weight >= 0 ? "tok-pos" : "tok-neg";
    out += `<span class="tok-hl ${cls}" data-cidx="${idx}">${escapeHtml(chars.slice(c.start, c.end).join(""))}</span>`;
    cursor = c.end;
  });
  out += escapeHtml(chars.slice(cursor).join(""));
  container.innerHTML = out;

  const inspector = $("#token-inspector");
  $$("#explain-text .tok-hl").forEach((el) => {
    const show = () => {
      const c = sorted[Number(el.dataset.cidx)];
      if (!c) return;
      const sign = c.weight >= 0 ? "+" : "";
      inspector.innerHTML = `<strong>"${escapeHtml(c.text)}"</strong> · Weight: <strong>${sign}${c.weight}</strong> · Tags: <code>${escapeHtml(c.tags.join(", "))}</code> · Reason: ${escapeHtml(c.reason)}`;
    };
    el.addEventListener("mouseenter", show);
    el.addEventListener("click", show);
  });
}

function renderAspects(container, aspects, isBatch) {
  const entries = Object.entries(aspects || {});
  if (!entries.length) {
    container.innerHTML = `<span class="hint">No specific product/service aspects mentioned in this text.</span>`;
    return;
  }

  container.innerHTML = entries
    .map(([name, info]) => {
      const score = isBatch ? info.avg_score : info.score;
      const width = Math.max(6, Math.round(Math.abs(score) * 100));
      const color = score >= 0.15 ? "var(--pos)" : score <= -0.15 ? "var(--neg)" : "var(--muted)";
      const sign = score >= 0 ? "+" : "";
      return `
        <div class="aspect-row">
          <span>${escapeHtml(name)} <small class="hint">(${info.mentions})</small></span>
          <div class="aspect-bar-bg">
            <div class="aspect-bar-fill" style="width:${width}%;background:${color}"></div>
          </div>
          <strong style="color:${color};text-align:right">${sign}${score.toFixed(2)}</strong>
        </div>
      `;
    })
    .join("");
}

function renderHygiene(hygiene) {
  const box = $("#hygiene-report");
  const tags = [];
  if (hygiene.noise_actions.length) {
    hygiene.noise_actions.forEach((a) => tags.push(`<span class="tag">${escapeHtml(a)}</span>`));
  } else {
    tags.push(`<span class="tag">No HTML/URL noise detected</span>`);
  }
  const p = hygiene.pii_redacted;
  if (hygiene.total_pii_redacted > 0) {
    tags.push(
      `<span class="tag">PII Redacted: ${hygiene.total_pii_redacted} (emails: ${p.emails}, phones: ${p.phones}, cards: ${p.cards}, IPs: ${p.ips})</span>`
    );
  } else {
    tags.push(`<span class="tag">0 PII items found</span>`);
  }
  box.innerHTML = tags.join("");
}

function renderDocumentArc(chunks) {
  const arcCard = $("#arc-card");
  const chart = $("#arc-chart");
  const list = $("#chunks-list");
  $("#arc-hint").textContent = `${chunks.length} semantic window(s) analyzed without truncation`;

  if (!chunks.length) {
    arcCard.classList.add("hidden");
    return;
  }
  arcCard.classList.remove("hidden");

  if (chunks.length === 1) {
    chart.innerHTML = `<p class="hint">Single-window document (${chunks[0].word_count} words). Paste &gt;120 words to see the multi-chunk sentiment progression arc.</p>`;
  } else {
    const w = 800;
    const h = 120;
    const pad = 20;
    const step = (w - pad * 2) / (chunks.length - 1);
    const pts = chunks.map((c, i) => {
      const x = pad + i * step;
      const y = h / 2 - c.polarity * (h / 2 - 14);
      return { x, y, c };
    });
    const poly = pts.map((p) => `${p.x},${p.y}`).join(" ");
    const circles = pts
      .map((p) => {
        const col = p.c.polarity >= 0.15 ? "#22c55e" : p.c.polarity <= -0.15 ? "#f43f5e" : "#93a4c4";
        return `<circle cx="${p.x}" cy="${p.y}" r="5" fill="${col}"><title>Chunk ${p.c.index}: ${p.c.polarity}</title></circle>`;
      })
      .join("");
    chart.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
        <line x1="${pad}" y1="${h / 2}" x2="${w - pad}" y2="${h / 2}" stroke="var(--border)" stroke-dasharray="4 4" />
        <polyline fill="none" stroke="var(--accent)" stroke-width="3" points="${poly}" />
        ${circles}
      </svg>
    `;
  }

  list.innerHTML = chunks
    .map((c) => {
      const col = c.polarity >= 0.15 ? "var(--pos)" : c.polarity <= -0.15 ? "var(--neg)" : "var(--muted)";
      const sign = c.polarity >= 0 ? "+" : "";
      return `
        <div class="chunk-item">
          <div style="display:flex;justify-content:space-between;margin-bottom:4px">
            <strong>Chunk #${c.index} (${c.word_count}w)</strong>
            <strong style="color:${col}">${sign}${c.polarity.toFixed(2)}</strong>
          </div>
          <div class="hint">${escapeHtml(c.preview)}</div>
        </div>
      `;
    })
    .join("");
}

$("#analyze-btn").addEventListener("click", () => runSingleAnalysis(true));
$("#clear-btn").addEventListener("click", () => {
  singleInput.value = "";
  singleInput.dispatchEvent(new Event("input"));
  $("#empty-state").classList.remove("hidden");
  $("#verdict-content").classList.add("hidden");
  $("#details-grid").classList.add("hidden");
});

// Live re-analysis when domain or toggles change if text exists
["#domain-select", "#toggle-noise", "#toggle-pii"].forEach((sel) => {
  $(sel).addEventListener("change", () => {
    if (singleInput.value.trim() && lastSingleResult) {
      runSingleAnalysis();
    }
  });
});

// ---------------------------------------------------------------------------
// Batch Mode
// ---------------------------------------------------------------------------

$("#batch-sample-btn").addEventListener("click", () => {
  $("#batch-textarea").value = [
    "Build quality is stellar and setup took 2 minutes! 🔥",
    "Oh great, crashed right after update 🙃",
    "Build quality is stellar and setup took 2 minutes! 🔥",
    "BUY NOW FREE CRYPTO CLICK HERE https://spam1.test https://spam2.test",
    "Price is overpriced, however customer support was super polite and resolved my issue.",
    "Paisa vasool product, mast speed and zero bakwas!",
    "The box arrived on Monday and weighs 1.2 kg.",
    "Contact me at jane.doe@example.com — shipping was delayed and the screen is damaged :(",
  ].join("\n");
});

async function runBatchAnalysis() {
  const fileInput = $("#batch-file");
  const domain = $("#batch-domain").value;
  const clean_noise = true;
  const redact_pii = $("#batch-pii").checked;
  const filter_spam = $("#batch-spam").checked;
  const deduplicate = $("#batch-dedup").checked;

  let res;
  if (fileInput.files && fileInput.files.length > 0) {
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    fd.append("domain", domain);
    fd.append("clean_noise", String(clean_noise));
    fd.append("redact_pii", String(redact_pii));
    fd.append("filter_spam", String(filter_spam));
    fd.append("deduplicate", String(deduplicate));
    res = await fetch("/api/batch/upload", { method: "POST", body: fd });
  } else {
    const lines = $("#batch-textarea")
      .value.split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (!lines.length) return;
    res = await fetch("/api/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ texts: lines, domain, clean_noise, redact_pii, filter_spam, deduplicate }),
    });
  }

  if (!res.ok) return;
  const data = await res.json();
  lastBatchResult = data;
  renderBatchResult(data);
}

function renderBatchResult(data) {
  $("#batch-results").classList.remove("hidden");
  $("#export-csv-btn").classList.remove("hidden");
  $("#export-json-btn").classList.remove("hidden");

  const s = data.summary;
  $("#batch-kpis").innerHTML = `
    <div class="kpi"><span>Analyzed Rows</span><strong>${s.analyzed_count} / ${s.total_submitted}</strong></div>
    <div class="kpi"><span>Avg Polarity</span><strong>${s.avg_polarity >= 0 ? "+" : ""}${s.avg_polarity.toFixed(2)}</strong></div>
    <div class="kpi"><span>Duplicates Skipped</span><strong>${s.skipped_duplicates}</strong></div>
    <div class="kpi"><span>Spam / Bots Flagged</span><strong>${s.flagged_spam}</strong></div>
    <div class="kpi"><span>PII Redacted</span><strong>${s.total_pii_redacted}</strong></div>
    <div class="kpi"><span>Total Batch Latency</span><strong>${s.total_latency_ms} ms</strong></div>
  `;

  const totalLabels = Math.max(1, Object.values(s.label_counts).reduce((a, b) => a + b, 0));
  $("#batch-dist").innerHTML = Object.entries(s.label_counts)
    .map(([lbl, count]) => {
      const pct = Math.round((count / totalLabels) * 100);
      const col = lbl.startsWith("Positive")
        ? "var(--pos)"
        : lbl.startsWith("Negative")
        ? "var(--neg)"
        : lbl === "Mixed"
        ? "var(--warn)"
        : "var(--muted)";
      return `
        <div class="dist-row">
          <span>${escapeHtml(lbl)}</span>
          <div class="aspect-bar-bg"><div class="aspect-bar-fill" style="width:${pct}%;background:${col}"></div></div>
          <strong>${count}</strong>
        </div>
      `;
    })
    .join("");

  renderAspects($("#batch-aspects"), s.aspects, true);
  renderBatchTable(data.items);
}

function renderBatchTable(items) {
  const query = ($("#batch-filter").value || "").toLowerCase();
  const filtered = items.filter(
    (it) =>
      !query ||
      it.cleaned_text.toLowerCase().includes(query) ||
      it.label.toLowerCase().includes(query)
  );

  const tbody = $("#batch-table tbody");
  tbody.innerHTML = filtered
    .map((it) => {
      const aspSummary = Object.entries(it.aspects || {})
        .map(([k, v]) => `${k}: ${v.score >= 0 ? "+" : ""}${v.score}`)
        .join(", ");
      const flags = [];
      if (it.sarcasm_detected) flags.push("Sarcasm");
      if (it.is_mixed) flags.push("Mixed");
      if (it.filtered) flags.push(`Filtered (${it.filter_reason})`);
      if (it.objectivity_label) flags.push(it.objectivity_label);

      return `
        <tr>
          <td>${it.row}</td>
          <td>${escapeHtml(it.cleaned_text)}</td>
          <td><span class="verdict-label ${labelClass(it.label)}" style="font-size:0.78rem">${escapeHtml(it.label)}</span></td>
          <td><strong>${it.polarity >= 0 ? "+" : ""}${Number(it.polarity).toFixed(2)}</strong></td>
          <td>${escapeHtml(flags.join(" · ") || "—")}</td>
          <td>${escapeHtml(aspSummary || "—")}</td>
        </tr>
      `;
    })
    .join("");
}

$("#batch-run-btn").addEventListener("click", runBatchAnalysis);
$("#batch-filter").addEventListener("input", () => {
  if (lastBatchResult) renderBatchTable(lastBatchResult.items);
});

$("#export-json-btn").addEventListener("click", () => {
  if (!lastBatchResult) return;
  const blob = new Blob([JSON.stringify(lastBatchResult, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "nuancepulse-batch-report.json";
  a.click();
});

$("#export-csv-btn").addEventListener("click", () => {
  if (!lastBatchResult) return;
  const header = ["row", "label", "polarity", "confidence", "sarcasm_detected", "filtered", "cleaned_text"];
  const rows = lastBatchResult.items.map((it) =>
    [
      it.row,
      `"${String(it.label).replace(/"/g, '""')}"`,
      it.polarity,
      it.confidence,
      it.sarcasm_detected,
      it.filtered,
      `"${String(it.cleaned_text).replace(/"/g, '""')}"`,
    ].join(",")
  );
  const blob = new Blob([[header.join(","), ...rows].join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "nuancepulse-batch-report.csv";
  a.click();
});

init();
