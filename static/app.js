/**
 * app.js — FinTrack Frontend Logic
 *
 * Features:
 *  - Section navigation
 *  - File upload with progress
 *  - View Mode: All Data / Particular Month / Monthly Track Record
 *  - Category / Domain filter for Charts, Audit, Health Report
 *  - API fetches (audit, report, charts, monthly-summary)
 *  - DOM population (KPI cards, tables, bars, monthly track table)
 *  - Score ring animation
 *  - Chart lightbox
 *  - Toast notifications
 */

"use strict";

/* ─────────────────────────────────────────────────────────────────────
   State
   ───────────────────────────────────────────────────────────────────── */
const state = {
  viewMode:         "all",       // "all" | "range" | "monthly" | "yearly"
  startDate:        "",          // YYYY-MM-DD
  endDate:          "",          // YYYY-MM-DD
  availableMonths:  [],
  availableYears:   [],
  monthsByYear:     {},          // { "2024": ["2024-01", ...] }
  availableCategories: [],
  hasUploads:       false,

  auditCategory:    "all",
  chartsCategory:   "all",
  reportCategory:   "all",

  auditData:        null,
  reportData:       null,
  chartsLoaded:     { pie: false, line: false },
};

/* ─────────────────────────────────────────────────────────────────────
   Helpers
   ───────────────────────────────────────────────────────────────────── */

/** Format a number as Rs.1,23,456.78 */
function fmtMoney(n) {
  if (n == null) return "—";
  return "Rs." + Number(n).toLocaleString("en-IN", {
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  });
}

/** Absolute value of money */
function fmtMoneyAbs(n) { return fmtMoney(Math.abs(n)); }

/** Get element by id */
const $ = (id) => document.getElementById(id);

/** Show a temporary toast */
function toast(msg, duration = 3000) {
  const el = $("toast");
  $("toast-msg").textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.add("hidden"), duration);
}

/** Set sidebar status indicator */
function setStatus(type, text) {
  const dot  = $("status-dot");
  const span = $("status-text");
  dot.className = "status-dot " + type;
  span.textContent = text;
}

/** Build query params string from current state */
function buildQueryParams({ category = "all" } = {}) {
  const params = new URLSearchParams();
  if (state.viewMode === "range") {
    if (state.startDate) params.set("start_date", state.startDate);
    if (state.endDate)   params.set("end_date", state.endDate);
  }
  if (category && category !== "all") {
    params.set("category", category);
  }
  const q = params.toString();
  return q ? "?" + q : "";
}

/* ─────────────────────────────────────────────────────────────────────
   Navigation
   ───────────────────────────────────────────────────────────────────── */

const SECTIONS = ["dashboard", "audit", "charts", "report"];

function showSection(name) {
  SECTIONS.forEach((s) => {
    $("section-" + s).classList.toggle("active", s === name);
    $("nav-"     + s).classList.toggle("active", s === name);
  });
  $("page-title").textContent = {
    dashboard: "Dashboard",
    audit:     "Statistical Audit",
    charts:    "Visual Analytics",
    report:    "Health Report",
  }[name] || name;

  // Lazy-load charts when first visiting that section
  if (name === "charts" && !state.chartsLoaded.pie)  loadChart("pie");
  if (name === "charts" && !state.chartsLoaded.line) loadChart("line");
}

document.querySelectorAll(".nav-item").forEach((el) => {
  el.addEventListener("click", (e) => {
    e.preventDefault();
    showSection(el.dataset.section);
    if (window.innerWidth <= 820) {
      $("sidebar").classList.remove("open");
    }
  });
});

$("sidebar-toggle").addEventListener("click", () => {
  $("sidebar").classList.toggle("open");
});

/* ─────────────────────────────────────────────────────────────────────
   View Mode (All / Month / Year / Monthly Report / Yearly Report)
   ───────────────────────────────────────────────────────────────────── */

document.querySelectorAll(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (btn.disabled) return;
    document.querySelectorAll(".mode-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    state.viewMode = btn.dataset.mode;
    applyViewMode();
  });
});

$("start-date").addEventListener("change", () => {
  state.startDate = $("start-date").value;
  if (state.viewMode === "range") {
    state.chartsLoaded = { pie: false, line: false };
    loadAllData();
  }
});

$("end-date").addEventListener("change", () => {
  state.endDate = $("end-date").value;
  if (state.viewMode === "range") {
    state.chartsLoaded = { pie: false, line: false };
    loadAllData();
  }
});

function applyViewMode() {
  const isRangeMode   = state.viewMode === "range";
  const isMonthlyMode = state.viewMode === "monthly";
  const isYearlyMode  = state.viewMode === "yearly";

  // Show/hide date pickers globally, they work for both uploads and sample data
  $("date-range-group").style.display = isRangeMode ? "flex" : "none";

  // Track table visibility
  const monthTrack = $("monthly-track-card");
  const yearTrack  = $("yearly-track-card");

  if (isMonthlyMode) {
    monthTrack.classList.remove("hidden");
    yearTrack.classList.add("hidden");
    loadMonthlyTrack();
  } else if (isYearlyMode) {
    yearTrack.classList.remove("hidden");
    monthTrack.classList.add("hidden");
    loadYearlyTrack();
  } else {
    monthTrack.classList.add("hidden");
    yearTrack.classList.add("hidden");
  }

  // Dashboard description
  const descEl = $("dashboard-desc");
  if (isRangeMode && (state.startDate || state.endDate)) {
    const formatDate = (dateStr) => {
        const d = new Date(dateStr);
        return `${String(d.getDate()).padStart(2, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${d.getFullYear()}`;
    };
    let text = "";
    if (state.startDate && state.endDate) text = `${formatDate(state.startDate)} to ${formatDate(state.endDate)}`;
    else if (state.startDate) text = `from ${formatDate(state.startDate)}`;
    else if (state.endDate) text = `until ${formatDate(state.endDate)}`;
    descEl.textContent = `Showing data ${text}.`;
  } else if (state.hasUploads) {
    descEl.textContent = "Financial snapshot from your uploaded files.";
  } else if (isMonthlyMode) {
    descEl.textContent = "Monthly track record — comparing all available months.";
  } else if (isYearlyMode) {
    descEl.textContent = "Yearly track record — comparing all available years.";
  } else {
    descEl.textContent = "Financial snapshot from your loaded transaction files (all months combined).";
  }

  // Reset chart cache and reload everything
  state.chartsLoaded = { pie: false, line: false };
  loadAllData();
}



/* ─────────────────────────────────────────────────────────────────────
   Months + Categories Bootstrap
   ───────────────────────────────────────────────────────────────────── */

async function fetchMonthsAndCategories() {
  try {
    const res  = await fetch("/api/months");
    const data = await res.json();
    state.availableMonths     = data.months       || [];
    state.availableYears      = data.years        || [];
    state.monthsByYear        = data.months_by_year || {};
    state.availableCategories = data.categories   || [];
    state.hasUploads          = data.has_uploads  || false;

    // Populate all category selects
    populateCategorySelects(state.availableCategories);

    // If uploads active, map restricted modes
    const restrictedModes = ["monthly", "yearly"];
    restrictedModes.forEach((m) => {
      const btn = $("mode-btn-" + m);
      if (!btn) return;
      btn.disabled = state.hasUploads;
      btn.title    = state.hasUploads ? "Not available when files are uploaded" : "";
    });
  } catch (err) {
    console.error("Failed to fetch months/categories:", err);
  }
}

function populateCategorySelects(cats) {
  const ids = ["audit-category-select", "charts-category-select", "report-category-select"];
  ids.forEach((id) => {
    const sel = $(id);
    // Keep "All" first, then append real categories
    const currentVal = sel.value;
    sel.innerHTML = '<option value="all">All Categories</option>';
    cats.forEach((c) => {
      const opt = document.createElement("option");
      opt.value       = c;
      opt.textContent = c.charAt(0).toUpperCase() + c.slice(1);
      sel.appendChild(opt);
    });
    // Restore selection if still valid
    if ([...sel.options].some(o => o.value === currentVal)) {
      sel.value = currentVal;
    }
  });
}

/* ─────────────────────────────────────────────────────────────────────
   Category Filters — Buttons
   ───────────────────────────────────────────────────────────────────── */

$("audit-apply-btn").addEventListener("click", () => {
  state.auditCategory = $("audit-category-select").value;
  fetchAudit();
});

$("charts-apply-btn").addEventListener("click", () => {
  state.chartsCategory = $("charts-category-select").value;
  state.chartsLoaded   = { pie: false, line: false };
  loadChart("pie");
  loadChart("line");
  toast("Charts refreshed for: " + (state.chartsCategory === "all" ? "All Categories" : state.chartsCategory));
});

$("report-apply-btn").addEventListener("click", () => {
  state.reportCategory = $("report-category-select").value;
  fetchReport();
});

/* ─────────────────────────────────────────────────────────────────────
   File Upload
   ───────────────────────────────────────────────────────────────────── */

$("file-input").addEventListener("change", async function () {
  if (!this.files.length) return;
  await uploadFiles(this.files);
  this.value = "";
});

$("reload-btn").addEventListener("click", async () => {
  setStatus("loading", "Reloading…");
  await fetchMonthsAndCategories();
  await loadAllData();
  toast("Sample data reloaded.");
});

$("clear-btn").addEventListener("click", async () => {
  if (!confirm("Clear all uploaded files and reset to sample data?")) return;
  setStatus("loading", "Clearing…");
  try {
    const res  = await fetch("/api/clear", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Clear failed");

    $("tx-badge").textContent = data.transaction_count + " txn";
    renderFileList(data.load_log || []);

    state.chartsLoaded = { pie: false, line: false };
    state.hasUploads   = false;

    // Re-enable mode buttons
    $("mode-btn-monthly").disabled = false;
    if ($("mode-btn-yearly")) $("mode-btn-yearly").disabled = false;

    await fetchMonthsAndCategories();
    await loadAllData();
    toast("Uploads cleared — showing sample data.");
  } catch (err) {
    toast("Clear failed: " + err.message, 5000);
    setStatus("error", "Clear failed");
  }
});

async function uploadFiles(files) {
  const wrapper = $("upload-bar-wrapper");
  const fill    = $("upload-bar-fill");
  const label   = $("upload-bar-label");

  wrapper.classList.remove("hidden");
  fill.style.width = "10%";
  label.textContent = "Uploading…";
  setStatus("loading", "Uploading files…");

  const form = new FormData();
  Array.from(files).forEach((f) => form.append("files", f));

  try {
    const res  = await fetch("/api/upload", { method: "POST", body: form });
    fill.style.width = "60%";
    label.textContent = "Processing…";
    const data = await res.json();

    if (!res.ok) throw new Error(data.error || "Upload failed");

    fill.style.width = "100%";
    label.textContent = `Loaded ${data.transaction_count} transactions`;

    state.chartsLoaded = { pie: false, line: false };
    state.hasUploads   = true;

    // Force to All mode when uploading
    switchMode("all");

    await fetchMonthsAndCategories();
    await loadAllData();
    toast(`✓ ${data.uploaded.length} file(s) uploaded — ${data.transaction_count} transactions loaded.`);

    setTimeout(() => wrapper.classList.add("hidden"), 1500);
  } catch (err) {
    fill.style.width = "100%";
    fill.style.background = "var(--danger)";
    label.textContent = "Upload failed: " + err.message;
    setStatus("error", "Upload failed");
    toast("Upload error: " + err.message, 5000);
    setTimeout(() => { wrapper.classList.add("hidden"); fill.style.background = ""; }, 3000);
  }
}

/** Programmatically switch mode and update UI */
function switchMode(mode) {
  state.viewMode = mode;
  document.querySelectorAll(".mode-btn").forEach(b => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  applyViewMode();
}

/* ─────────────────────────────────────────────────────────────────────
   Data Loading
   ───────────────────────────────────────────────────────────────────── */

async function loadAllData() {
  setStatus("loading", "Loading data…");
  try {
    if (state.viewMode === "monthly") {
      // Monthly mode: load monthly summary + audit/report with no month filter
      await Promise.all([fetchAudit(), fetchReport(), loadMonthlyTrack()]);
    } else {
      await Promise.all([fetchAudit(), fetchReport()]);
    }
    setStatus("ok", "Data loaded");
  } catch (err) {
    setStatus("error", "Load error");
    console.error(err);
  }
}

/* ── Audit ────────────────────────────────────────────────────────── */

async function fetchAudit() {
  const params = buildQueryParams({ category: state.auditCategory });
  const res    = await fetch("/api/audit" + params);
  const data   = await res.json();
  if (!res.ok) { console.warn("Audit error:", data.error); return; }
  state.auditData = data;
  renderAudit(data);
  renderDashboardCards(data);
}

function renderDashboardCards(d) {
  $("val-income").textContent   = fmtMoneyAbs(d.total_income);
  $("val-expenses").textContent = fmtMoneyAbs(d.total_expenses);
  $("val-balance").textContent  = fmtMoney(d.net_balance);
  $("tx-badge").textContent     = d.transaction_count + " txn";

  $("stat-mean").textContent  = fmtMoneyAbs(d.mean_expense);
  $("stat-std").textContent   = fmtMoneyAbs(d.std_expense);
  $("stat-count").textContent = d.expense_count;

  renderFileList(d.load_log || []);
}

function renderFileList(log) {
  const ul = $("file-list");
  if (!log.length) {
    ul.innerHTML = '<li class="file-item muted">No files loaded.</li>';
    return;
  }
  ul.innerHTML = log.map((f) => {
    const ok  = f.status === "ok";
    const ext = f.file.split(".").pop().toUpperCase();
    return `<li class="file-item ${ok ? "ok" : "error"}">
      <span style="font-size:10px;color:var(--muted);min-width:36px">[${ext}]</span>
      <span style="flex:1;overflow:hidden;text-overflow:ellipsis">${f.file}</span>
      <span class="file-records">${ok ? f.records + " rows" : ""}</span>
      <span class="file-tag">${ok ? "OK" : "ERR"}</span>
    </li>`;
  }).join("");
}

function renderAudit(d) {
  // Category filter badge
  const badge = $("audit-filter-badge");
  if (state.auditCategory !== "all") {
    badge.textContent = "Filtered: " + state.auditCategory;
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }

  // Category table
  const tbody    = $("cat-tbody");
  const totalExp = d.total_expenses || 1;
  if (!d.categories.length) {
    tbody.innerHTML = '<tr><td colspan="4" class="empty-row">No data.</td></tr>';
  } else {
    tbody.innerHTML = d.categories.map((c) => {
      const pct = ((c.total / totalExp) * 100).toFixed(1);
      return `<tr>
        <td>${c.category}</td>
        <td>${fmtMoneyAbs(c.avg)}</td>
        <td>${fmtMoneyAbs(c.total)}</td>
        <td>
          <div class="share-bar-cell">
            <div class="share-bar">
              <div class="share-bar-fill" style="width:${Math.min(pct, 100)}%"></div>
            </div>
            <span class="share-pct">${pct}%</span>
          </div>
        </td>
      </tr>`;
    }).join("");
  }

  // Outliers table
  const otbody = $("outlier-tbody");
  const obadge = $("outlier-badge");
  const count  = d.outliers.length;
  obadge.textContent = count;
  obadge.className   = "badge" + (count === 0 ? " zero" : "");

  if (!count) {
    otbody.innerHTML = '<tr><td colspan="6" class="empty-row">No anomalies detected. All transactions are within 2 standard deviations.</td></tr>';
  } else {
    otbody.innerHTML = d.outliers.map((o) => {
      const absZ      = Math.abs(o.z_score);
      const risk      = absZ > 3.5 ? "high" : "medium";
      const riskLabel = absZ > 3.5 ? "HIGH" : "MEDIUM";
      return `<tr>
        <td>${o.date}</td>
        <td>${o.category}</td>
        <td>${o.description}</td>
        <td style="color:var(--danger);font-weight:600">${fmtMoneyAbs(o.amount)}</td>
        <td><span class="z-value">${o.z_score > 0 ? "+" : ""}${o.z_score.toFixed(2)}</span></td>
        <td><span class="pill ${risk}">${riskLabel}</span></td>
      </tr>`;
    }).join("");
  }
}

/* ── Report ───────────────────────────────────────────────────────── */

async function fetchReport() {
  const params = buildQueryParams();
  const res    = await fetch("/api/report" + params);
  const data   = await res.json();
  if (!res.ok) { console.warn("Report error:", data.error); return; }
  state.reportData = data;
  renderReport(data);
}

function renderReport(d) {
  const score = d.health_score ?? 0;
  const label = d.label ?? "N/A";

  // Dashboard health section
  $("val-score").textContent    = score != null ? score.toFixed(1) : "N/A";
  $("health-label").textContent = label;
  $("detail-burn").textContent  = fmtMoney(d.burn.daily_burn);
  $("detail-monthly").textContent = fmtMoney(d.burn.monthly_burn);
  $("detail-runway").textContent  = d.burn.months_left + " mo";

  const scorePct = Math.min(Math.max(score, 0), 100);
  $("score-bar-fill").style.width = scorePct + "%";

  // Ring (circumference = 2π×50 ≈ 314.16)
  const circ = 314.16;
  $("ring-fg").style.strokeDashoffset = circ - (circ * scorePct / 100);
  $("ring-value").textContent      = score != null ? score.toFixed(0) : "—";
  $("score-card-label").textContent = label;

  // Burn bullets
  $("burn-daily").textContent   = fmtMoney(d.burn.daily_burn);
  $("burn-monthly").textContent = fmtMoney(d.burn.monthly_burn);
  $("burn-savings").textContent = fmtMoney(d.burn.savings);
  $("burn-runway").textContent  = d.burn.months_left + " month(s)";

  // Category filter badge + domain spotlight
  const cat          = state.reportCategory;
  const repBadge     = $("report-filter-badge");
  const spotlight    = $("domain-spotlight");
  const spotLabel    = $("domain-spot-label");
  const spotAmount   = $("domain-spot-amount");
  const spotPct      = $("domain-spot-pct");

  if (cat !== "all") {
    repBadge.textContent = "Filtered: " + cat;
    repBadge.classList.remove("hidden");

    // Find the matching breakdown item
    const item = (d.breakdown || []).find(b => b.category.toLowerCase() === cat.toLowerCase());
    if (item) {
      spotlight.classList.remove("hidden");
      spotLabel.textContent  = item.category.charAt(0).toUpperCase() + item.category.slice(1);
      spotAmount.textContent = fmtMoneyAbs(item.total);
      spotPct.textContent    = `${item.pct}% of total expenses (Rs.${Number(d.total_expenses).toLocaleString("en-IN", {maximumFractionDigits: 0})})`;
    } else {
      spotlight.classList.add("hidden");
    }
  } else {
    repBadge.classList.add("hidden");
    spotlight.classList.add("hidden");
  }

  // Breakdown bars — highlight selected category
  const maxTotal = d.breakdown.length ? d.breakdown[0].total : 1;
  $("breakdown-list").innerHTML = d.breakdown.map((b) => {
    const barW      = Math.min((b.total / maxTotal) * 100, 100).toFixed(1);
    const highlight = (cat !== "all" && b.category.toLowerCase() === cat.toLowerCase());
    return `<div class="breakdown-row ${highlight ? "highlighted" : ""}">
      <span class="breakdown-cat" title="${b.category}">${b.category}</span>
      <div class="breakdown-bar-track">
        <div class="breakdown-bar-fill ${highlight ? "highlight-fill" : ""}" style="width:${barW}%"></div>
      </div>
      <span class="breakdown-pct">${b.pct}%</span>
      <span class="breakdown-amt">${fmtMoneyAbs(b.total)}</span>
    </div>`;
  }).join("");
}

/* ── Monthly Track ────────────────────────────────────────────────── */

async function loadMonthlyTrack() {
  const tbody = $("monthly-track-tbody");
  tbody.innerHTML = '<tr><td colspan="6" class="empty-row">Loading…</td></tr>';
  try {
    const res  = await fetch("/api/monthly-summary");
    const data = await res.json();
    const rows = data.months || [];
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-row">No monthly data available.</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map((m) => {
      // Top category for this month
      const cats = m.categories || {};
      const topCat = Object.entries(cats).sort((a, b) => b[1] - a[1])[0];
      const topCatText = topCat
        ? `${topCat[0]} (${fmtMoneyAbs(topCat[1])})`
        : "—";
      const netClass = m.net >= 0 ? "net-positive" : "net-negative";
      return `<tr>
        <td><span class="month-badge">${m.month}</span></td>
        <td>${m.transactions}</td>
        <td class="income-cell">${fmtMoneyAbs(m.income)}</td>
        <td class="expense-cell">${fmtMoneyAbs(m.expenses)}</td>
        <td class="${netClass}">${fmtMoney(m.net)}</td>
        <td><span class="top-cat-chip">${topCatText}</span></td>
      </tr>`;
    }).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-row" style="color:var(--danger)">Error: ${err.message}</td></tr>`;
  }
}

/* ── Yearly Track ─────────────────────────────────────────────────── */

async function loadYearlyTrack() {
  const tbody = $("yearly-track-tbody");
  tbody.innerHTML = '<tr><td colspan="6" class="empty-row">Loading…</td></tr>';
  try {
    const res  = await fetch("/api/yearly-summary");
    const data = await res.json();
    const rows = data.years || [];
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-row">No yearly data available.</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map((y) => {
      const cats = y.categories || {};
      const topCat = Object.entries(cats).sort((a, b) => b[1] - a[1])[0];
      const topCatText = topCat ? `${topCat[0]} (${fmtMoneyAbs(topCat[1])})` : "—";
      const netClass = y.net >= 0 ? "net-positive" : "net-negative";
      return `<tr>
        <td><span class="year-badge">${y.year}</span></td>
        <td>${y.transactions}</td>
        <td class="income-cell">${fmtMoneyAbs(y.income)}</td>
        <td class="expense-cell">${fmtMoneyAbs(y.expenses)}</td>
        <td class="${netClass}">${fmtMoney(y.net)}</td>
        <td><span class="top-cat-chip">${topCatText}</span></td>
      </tr>`;
    }).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-row" style="color:var(--danger)">Error: ${err.message}</td></tr>`;
  }
}

/* ─────────────────────────────────────────────────────────────────────
   Charts
   ───────────────────────────────────────────────────────────────────── */


async function loadChart(type) {
  const img         = $(type + "-img");
  const placeholder = $(type + "-placeholder");

  placeholder.classList.remove("hidden");
  img.classList.add("hidden");

  try {
    const catParam = state.chartsCategory !== "all" ? state.chartsCategory : "all";
    const params   = buildQueryParams({ category: catParam });
    const res      = await fetch("/api/chart/" + type + params);
    const data     = await res.json();
    if (!res.ok || !data.image) throw new Error(data.error || "Chart error");

    img.src = "data:image/png;base64," + data.image;
    img.onload = () => {
      placeholder.classList.add("hidden");
      img.classList.remove("hidden");
      state.chartsLoaded[type] = true;
    };
  } catch (err) {
    placeholder.innerHTML = `<p style="color:var(--danger)">Chart error: ${err.message}</p>`;
  }
}

$("refresh-pie").addEventListener("click",  () => { state.chartsLoaded.pie  = false; loadChart("pie"); });
$("refresh-line").addEventListener("click", () => { state.chartsLoaded.line = false; loadChart("line"); });

// Lightbox
function openLightbox(src) {
  $("lightbox-img").src = src;
  $("lightbox").classList.remove("hidden");
}
function closeLightbox() {
  $("lightbox").classList.add("hidden");
}

$("pie-img").addEventListener("click",  () => openLightbox($("pie-img").src));
$("line-img").addEventListener("click", () => openLightbox($("line-img").src));
$("lightbox-close").addEventListener("click", closeLightbox);
$("lightbox-backdrop").addEventListener("click", closeLightbox);

/* ─────────────────────────────────────────────────────────────────────
   Export
   ───────────────────────────────────────────────────────────────────── */

$("export-btn").addEventListener("click", async () => {
  $("export-note").textContent = "Generating…";
  try {
    const params = buildQueryParams();
    const res    = await fetch("/api/export" + params, { method: "POST" });
    if (!res.ok) throw new Error("Export failed");

    const blob     = await res.blob();
    const url      = URL.createObjectURL(blob);
    const a        = document.createElement("a");
    const filename = (res.headers.get("content-disposition") || "")
      .match(/filename="?([^"]+)"?/)?.[1] || "fintrack_report.txt";

    a.href     = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
    $("export-note").textContent = "Report downloaded: " + filename;
    toast("Report downloaded: " + filename);
  } catch (err) {
    $("export-note").textContent = "Error: " + err.message;
    toast("Export failed: " + err.message, 5000);
  }
});

/* ─────────────────────────────────────────────────────────────────────
   Keyboard shortcuts
   ───────────────────────────────────────────────────────────────────── */
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeLightbox();
});

/* ─────────────────────────────────────────────────────────────────────
   Boot
   ───────────────────────────────────────────────────────────────────── */
(async function init() {
  showSection("dashboard");
  await fetchMonthsAndCategories();
  await loadAllData();
})();
