"use strict";

(function () {
  const form = document.getElementById("audit-form");
  const urlInput = document.getElementById("url-input");
  const scopeSelect = document.getElementById("scope-select");
  const browserCheck = document.getElementById("browser-checks-input");
  const aiCheck = document.getElementById("ai-enable-input");
  const submitBtn = document.getElementById("submit-btn");

  const statusBanner = document.getElementById("status-banner");
  const statusStage = document.getElementById("status-stage");
  const statusMessage = document.getElementById("status-message");
  const errorBanner = document.getElementById("error-banner");

  const resultsSection = document.getElementById("results-section");
  const reportMeta = document.getElementById("report-meta");
  const exportJsonLink = document.getElementById("export-json-link");
  const exportHtmlLink = document.getElementById("export-html-link");
  const metricsGrid = document.getElementById("metrics-grid");

  const aiPanel = document.getElementById("ai-panel");
  const aiStatusPill = document.getElementById("ai-status-pill");
  const aiSummaryText = document.getElementById("ai-summary-text");
  const aiPrioritiesWrap = document.getElementById("ai-priorities-wrap");
  const aiPrioritiesList = document.getElementById("ai-priorities-list");
  const aiClustersWrap = document.getElementById("ai-clusters-wrap");
  const aiClustersList = document.getElementById("ai-clusters-list");

  const limitationsPanel = document.getElementById("limitations-panel");
  const limitationsList = document.getElementById("limitations-list");

  const filterSeverity = document.getElementById("filter-severity");
  const filterCategory = document.getElementById("filter-category");
  const filterSearch = document.getElementById("filter-search");
  const findingsCountLabel = document.getElementById("findings-count-label");
  const findingsTbody = document.getElementById("findings-tbody");
  const pagesTbody = document.getElementById("pages-tbody");

  let currentReport = null;
  let pollTimer = null;

  function clearChildren(el) {
    while (el.firstChild) {
      el.removeChild(el.firstChild);
    }
  }

  function showError(msg) {
    errorBanner.textContent = msg;
    errorBanner.classList.remove("hidden");
  }

  function hideError() {
    errorBanner.textContent = "";
    errorBanner.classList.add("hidden");
  }

  function showStatus(stage, message) {
    statusStage.textContent = stage;
    statusMessage.textContent = message;
    statusBanner.classList.remove("hidden");
  }

  function createMetricCard(label, value) {
    const card = document.createElement("div");
    card.className = "metric-card";
    const lbl = document.createElement("div");
    lbl.className = "metric-label";
    lbl.textContent = label;
    const val = document.createElement("div");
    val.className = "metric-value";
    val.textContent = String(value);
    card.appendChild(lbl);
    card.appendChild(val);
    return card;
  }

  function renderFindings() {
    if (!currentReport) return;
    const sevFilter = filterSeverity.value;
    const catFilter = filterCategory.value;
    const query = filterSearch.value.trim().toLowerCase();

    const filtered = currentReport.findings.filter((f) => {
      if (sevFilter !== "all" && f.severity !== sevFilter) return false;
      if (catFilter !== "all" && f.category !== catFilter) return false;
      if (query) {
        const hay = `${f.id} ${f.title} ${f.page_url} ${f.target_url || ""} ${f.evidence}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });

    findingsCountLabel.textContent = `Showing ${filtered.length} of ${currentReport.findings.length} finding(s)`;
    clearChildren(findingsTbody);

    if (filtered.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.textContent = "No findings match the current filter.";
      tr.appendChild(td);
      findingsTbody.appendChild(tr);
      return;
    }

    const annotationsById = new Map();
    const spellingById = new Map();
    if (currentReport.ai_enrichment) {
      for (const ann of currentReport.ai_enrichment.annotations || []) {
        annotationsById.set(ann.finding_id, ann);
      }
      for (const sp of currentReport.ai_enrichment.spelling_assessments || []) {
        spellingById.set(sp.finding_id, sp);
      }
    }

    for (const f of filtered) {
      const tr = document.createElement("tr");

      const tdId = document.createElement("td");
      const codeId = document.createElement("code");
      codeId.textContent = f.id;
      tdId.appendChild(codeId);

      const ann = annotationsById.get(f.id);
      if (ann) {
        const rankDiv = document.createElement("div");
        rankDiv.className = "muted";
        rankDiv.textContent = `AI Rank #${ann.priority_rank}`;
        tdId.appendChild(rankDiv);
      }

      const tdSev = document.createElement("td");
      const pill = document.createElement("span");
      pill.className = `pill pill-${f.severity}`;
      pill.textContent = f.severity.toUpperCase();
      const conf = document.createElement("div");
      conf.className = "muted";
      conf.textContent = f.confidence;
      tdSev.appendChild(pill);
      tdSev.appendChild(conf);

      const tdCat = document.createElement("td");
      tdCat.textContent = f.category;

      const tdIssue = document.createElement("td");
      const titleEl = document.createElement("strong");
      titleEl.textContent = f.title;
      const pageDiv = document.createElement("div");
      const pageCode = document.createElement("code");
      pageCode.textContent = f.page_url;
      pageDiv.appendChild(pageCode);
      tdIssue.appendChild(titleEl);
      tdIssue.appendChild(pageDiv);
      if (f.target_url) {
        const targetDiv = document.createElement("div");
        const targetSmall = document.createElement("small");
        targetSmall.textContent = `Target: ${f.target_url}`;
        targetDiv.appendChild(targetSmall);
        tdIssue.appendChild(targetDiv);
      }

      const tdEv = document.createElement("td");
      tdEv.textContent = f.evidence;
      const sp = spellingById.get(f.id);
      if (sp) {
        const spNote = document.createElement("div");
        spNote.className = "muted";
        spNote.textContent = `AI triage (${sp.likely_real_issue ? "likely issue" : "likely benign"}): ${sp.rationale}`;
        tdEv.appendChild(spNote);
      }

      const tdAct = document.createElement("td");
      tdAct.textContent = f.suggested_action;
      if (ann) {
        const aiNote = document.createElement("div");
        aiNote.className = "muted";
        aiNote.textContent = `AI guidance: ${ann.recommended_fix}`;
        tdAct.appendChild(aiNote);
      }

      tr.appendChild(tdId);
      tr.appendChild(tdSev);
      tr.appendChild(tdCat);
      tr.appendChild(tdIssue);
      tr.appendChild(tdEv);
      tr.appendChild(tdAct);
      findingsTbody.appendChild(tr);
    }
  }

  function renderReport(report) {
    currentReport = report;
    resultsSection.classList.remove("hidden");
    reportMeta.textContent = `Audit ID: ${report.audit_id} | Scope: ${report.scope || "site"} | Target: ${report.normalized_url} | Status: ${report.status}`;

    exportJsonLink.href = `/api/audits/${encodeURIComponent(report.audit_id)}/export?format=json`;
    exportHtmlLink.href = `/api/audits/${encodeURIComponent(report.audit_id)}/export?format=html`;

    const summary = report.summary || {};
    const bySev = summary.by_severity || {};
    clearChildren(metricsGrid);
    metricsGrid.appendChild(createMetricCard("Pages Discovered", summary.pages_discovered || 0));
    metricsGrid.appendChild(createMetricCard("Pages Audited", summary.pages_audited || 0));
    metricsGrid.appendChild(createMetricCard("Browser Checked", summary.browser_pages_checked || 0));
    metricsGrid.appendChild(createMetricCard("Total Findings", summary.total_findings || 0));
    metricsGrid.appendChild(
      createMetricCard("Critical / High", (bySev.critical || 0) + (bySev.high || 0))
    );

    // AI panel
    aiPanel.classList.remove("hidden");
    aiStatusPill.textContent = report.ai_status;
    clearChildren(aiPrioritiesList);
    clearChildren(aiClustersList);
    aiPrioritiesWrap.classList.add("hidden");
    aiClustersWrap.classList.add("hidden");

    if (report.ai_enrichment) {
      aiSummaryText.textContent = report.ai_enrichment.executive_summary;
      if (report.ai_enrichment.top_priorities && report.ai_enrichment.top_priorities.length) {
        aiPrioritiesWrap.classList.remove("hidden");
        for (const item of report.ai_enrichment.top_priorities) {
          const li = document.createElement("li");
          li.textContent = item;
          aiPrioritiesList.appendChild(li);
        }
      }
      if (report.ai_enrichment.clusters && report.ai_enrichment.clusters.length) {
        aiClustersWrap.classList.remove("hidden");
        for (const cl of report.ai_enrichment.clusters) {
          const li = document.createElement("li");
          li.textContent = `${cl.cluster_title} (${cl.finding_ids.join(", ")}): ${cl.summary}`;
          aiClustersList.appendChild(li);
        }
      }
    } else {
      aiSummaryText.textContent = report.ai_error
        ? `AI enrichment fell back cleanly (${report.ai_error}). Deterministic findings below remain complete.`
        : "Deterministic mode active (AI enrichment disabled or not configured).";
    }

    // Limitations
    clearChildren(limitationsList);
    if (report.limitations && report.limitations.length) {
      limitationsPanel.classList.remove("hidden");
      for (const note of report.limitations) {
        const li = document.createElement("li");
        li.textContent = note;
        limitationsList.appendChild(li);
      }
    } else {
      limitationsPanel.classList.add("hidden");
    }

    // Populate category filter options
    const existingCats = new Set(report.findings.map((f) => f.category));
    clearChildren(filterCategory);
    const allOpt = document.createElement("option");
    allOpt.value = "all";
    allOpt.textContent = "All categories";
    filterCategory.appendChild(allOpt);
    for (const cat of Array.from(existingCats).sort()) {
      const opt = document.createElement("option");
      opt.value = cat;
      opt.textContent = cat;
      filterCategory.appendChild(opt);
    }

    renderFindings();

    // Audited pages table
    clearChildren(pagesTbody);
    for (const p of report.pages || []) {
      const tr = document.createElement("tr");

      const tdUrl = document.createElement("td");
      const codeUrl = document.createElement("code");
      codeUrl.textContent = p.final_url || p.url;
      tdUrl.appendChild(codeUrl);

      const tdStatus = document.createElement("td");
      tdStatus.textContent = p.status_code !== null ? String(p.status_code) : p.error || "err";

      const tdTitle = document.createElement("td");
      tdTitle.textContent = p.title || "-";

      const tdH1 = document.createElement("td");
      tdH1.textContent = String(p.h1_count);

      const tdCounts = document.createElement("td");
      tdCounts.textContent = `${p.links_found} / ${p.images_found}`;

      const tdBrowser = document.createElement("td");
      tdBrowser.textContent = p.browser_checked ? "Yes" : "No";

      const tdCtas = document.createElement("td");
      if (p.ctas && p.ctas.length) {
        tdCtas.textContent = p.ctas
          .slice(0, 4)
          .map((c) => `${c.text} -> ${c.destination || "missing"}`)
          .join("; ");
      } else {
        tdCtas.textContent = "None";
      }

      tr.appendChild(tdUrl);
      tr.appendChild(tdStatus);
      tr.appendChild(tdTitle);
      tr.appendChild(tdH1);
      tr.appendChild(tdCounts);
      tr.appendChild(tdBrowser);
      tr.appendChild(tdCtas);
      pagesTbody.appendChild(tr);
    }
  }

  async function pollAudit(auditId) {
    try {
      const res = await fetch(`/api/audits/${encodeURIComponent(auditId)}`);
      if (!res.ok) {
        throw new Error(`Status check returned HTTP ${res.status}`);
      }
      const data = await res.json();
      const prog = data.progress || {};
      showStatus(prog.stage || data.status, prog.message || "");

      if (data.status === "completed") {
        submitBtn.disabled = false;
        renderReport(data);
        return;
      }
      if (data.status === "failed") {
        submitBtn.disabled = false;
        showError(data.error || "Audit failed.");
        return;
      }
      pollTimer = setTimeout(() => pollAudit(auditId), 450);
    } catch (err) {
      submitBtn.disabled = false;
      showError(err instanceof Error ? err.message : "Failed to fetch audit status.");
    }
  }

  form.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    if (pollTimer) clearTimeout(pollTimer);
    hideError();

    const rawUrl = urlInput.value.trim();
    if (!rawUrl) {
      showError("Please enter a public http:// or https:// URL.");
      urlInput.focus();
      return;
    }

    submitBtn.disabled = true;
    showStatus("submitting", "Validating URL and starting bounded audit...");

    try {
      const res = await fetch("/api/audits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: rawUrl,
          scope: scopeSelect ? scopeSelect.value : "site",
          run_browser_checks: browserCheck.checked,
          enable_ai: aiCheck.checked,
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        submitBtn.disabled = false;
        statusBanner.classList.add("hidden");
        showError(body.detail || "Audit submission rejected.");
        return;
      }
      pollAudit(body.audit_id);
    } catch (err) {
      submitBtn.disabled = false;
      statusBanner.classList.add("hidden");
      showError(err instanceof Error ? err.message : "Network error submitting audit.");
    }
  });

  filterSeverity.addEventListener("change", renderFindings);
  filterCategory.addEventListener("change", renderFindings);
  filterSearch.addEventListener("input", renderFindings);
})();
