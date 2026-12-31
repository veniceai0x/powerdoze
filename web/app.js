const state = { assessments: [], selected: null };

const byId = (id) => document.getElementById(id);
const escapeHtml = (value) => String(value ?? "")
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;")
  .replaceAll("'", "&#039;");

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.detail || `Request failed with status ${response.status}`);
  }
  return body;
}

function formatDate(value) {
  return new Date(value).toLocaleString();
}

function statusBadge(status) {
  return `<span class="badge ${escapeHtml(status)}">${escapeHtml(status.replaceAll("_", " "))}</span>`;
}

async function checkHealth() {
  try {
    const health = await api("/api/health");
    byId("health-text").textContent = `API ${health.version}`;
    byId("health-dot").classList.add("online");
  } catch {
    byId("health-text").textContent = "API unavailable";
    byId("health-dot").classList.add("offline");
  }
}

async function loadAssessments() {
  state.assessments = await api("/api/assessments");
  renderList();
  if (state.selected) {
    await selectAssessment(state.selected.id, false);
  }
}

function renderList() {
  const container = byId("assessment-list");
  if (!state.assessments.length) {
    container.innerHTML = '<p class="muted">No assessments yet. Create a proposal to begin.</p>';
    return;
  }
  container.innerHTML = state.assessments.map((item) => `
    <button class="assessment-card ${state.selected?.id === item.id ? "selected" : ""}" data-id="${escapeHtml(item.id)}" type="button">
      <span class="card-top">${statusBadge(item.status)}<time>${escapeHtml(formatDate(item.updated_at))}</time></span>
      <strong>${escapeHtml(item.goal)}</strong>
      <span class="muted">${escapeHtml(item.target)}</span>
      <span class="metrics">${item.completed_count}/${item.intent_count} intents · ${item.evidence_count} evidence</span>
    </button>
  `).join("");
}

async function selectAssessment(id, render = true) {
  state.selected = await api(`/api/assessments/${id}`);
  if (render) {
    renderList();
  }
  renderDetail();
}

function intentCard(intent, assessment) {
  const canDecide = assessment.status === "pending_approval" && intent.approval_status === "pending";
  const actions = canDecide ? `
    <div class="intent-actions">
      <button class="primary small" data-action="approve" data-intent="${escapeHtml(intent.id)}" type="button">Approve</button>
      <button class="danger small" data-action="reject" data-intent="${escapeHtml(intent.id)}" type="button">Reject</button>
    </div>` : "";
  return `
    <article class="intent-card">
      <div class="intent-heading">
        <span class="step">${intent.position + 1}</span>
        <div><strong>${escapeHtml(intent.tool)}</strong><p class="muted">Approval: ${escapeHtml(intent.approval_status)} · Status: ${escapeHtml(intent.status)}</p></div>
        ${statusBadge(intent.status)}
      </div>
      <pre>${escapeHtml(JSON.stringify(intent.input, null, 2))}</pre>
      ${intent.error ? `<p class="error">${escapeHtml(intent.error)}</p>` : ""}
      ${actions}
    </article>`;
}

function renderDetail() {
  const panel = byId("detail-panel");
  const assessment = state.selected;
  if (!assessment) {
    panel.innerHTML = '<div class="empty-state"><h2>Select an assessment</h2><p class="muted">Review planner intents and worker evidence.</p></div>';
    return;
  }
  const pending = assessment.intents.filter((intent) => intent.approval_status === "pending").length;
  const approved = assessment.intents.filter((intent) => intent.approval_status === "approved").length;
  const canStart = assessment.status === "pending_approval" && pending === 0 && approved > 0;
  const canCancel = ["pending_approval", "running"].includes(assessment.status);
  panel.innerHTML = `
    <div class="panel-heading detail-heading">
      <div>
        <p class="eyebrow">Assessment</p>
        <h2>${escapeHtml(assessment.goal)}</h2>
        <p class="muted">${escapeHtml(assessment.target)} · ${escapeHtml(assessment.authorized_by)}</p>
      </div>
      <div class="detail-actions">
        ${statusBadge(assessment.status)}
        <button class="ghost small" data-action="refresh-detail" type="button">Refresh</button>
        <button class="ghost small" data-action="report" type="button">Client report</button>
        <button class="ghost small" data-action="graph" type="button">Graph</button>
        ${canStart ? '<button class="primary small" data-action="start" type="button">Start worker</button>' : ""}
        ${canCancel ? '<button class="danger small" data-action="cancel" type="button">Cancel</button>' : ""}
      </div>
    </div>
    <div class="meta-grid">
      <div><span class="label">Scope</span><p>${escapeHtml(assessment.scope.join(", "))}</p></div>
      <div><span class="label">Client</span><p>${escapeHtml(assessment.client_name || "Not specified")}</p></div>
      <div><span class="label">Authorization reference</span><p>${escapeHtml(assessment.authorization_reference || "Not specified")}</p></div>
      <div><span class="label">Authorization</span><p>${escapeHtml(assessment.authorization)}</p></div>
      <div><span class="label">Rules of engagement</span><p>${escapeHtml(assessment.rules_of_engagement)}</p></div>
    </div>
    <div class="section-heading"><h3>Planner intents</h3><span class="muted">${pending} awaiting decision · ${approved} approved</span></div>
    <div class="intent-list">${assessment.intents.map((intent) => intentCard(intent, assessment)).join("")}</div>
    <div class="section-heading"><h3>Evidence</h3><span class="muted">${assessment.evidence.length} captured</span></div>
    <div class="evidence-list">
      ${assessment.evidence.length ? assessment.evidence.map((item) => `
        <article class="evidence-card">
          <div class="intent-heading"><strong>${escapeHtml(item.summary)}</strong>${statusBadge(item.tool)}</div>
          <pre>${escapeHtml(JSON.stringify(item.data, null, 2))}</pre>
        </article>`).join("") : '<p class="muted">Evidence appears here after an approved intent completes.</p>'}
    </div>
    <div class="section-heading"><h3>Event log</h3></div>
    <ol class="event-log">${assessment.events.map((event) => `<li class="${escapeHtml(event.level)}"><time>${escapeHtml(formatDate(event.created_at))}</time><span>${escapeHtml(event.message)}</span></li>`).join("")}</ol>
    <div id="client-report" class="client-report" hidden></div>
    <div id="assessment-graph" class="client-report" hidden></div>
    <p id="detail-error" class="error" role="alert"></p>
  `;
}

byId("assessment-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = byId("form-error");
  error.textContent = "";
  const scope = byId("scope").value.split(/[,\n]/).map((value) => value.trim()).filter(Boolean);
  const payload = {
    goal: byId("goal").value,
    target: byId("target").value,
    scope,
    authorized_by: byId("authorized_by").value,
    client_name: byId("client_name").value,
    authorization_reference: byId("authorization_reference").value,
    authorization: byId("authorization").value,
    rules_of_engagement: byId("rules").value,
    planner_mode: byId("planner_mode").value,
  };
  try {
    const created = await api("/api/assessments", { method: "POST", body: JSON.stringify(payload) });
    event.target.reset();
    await loadAssessments();
    await selectAssessment(created.id);
  } catch (err) {
    error.textContent = err.message;
  }
});

byId("assessment-list").addEventListener("click", (event) => {
  const card = event.target.closest("[data-id]");
  if (card) {
    selectAssessment(card.dataset.id).catch((err) => {
      byId("form-error").textContent = err.message;
    });
  }
});

byId("refresh").addEventListener("click", () => {
  loadAssessments().catch((err) => {
    byId("form-error").textContent = err.message;
  });
});

byId("detail-panel").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-action]");
  if (!button || !state.selected) {
    return;
  }
  const action = button.dataset.action;
  const error = byId("detail-error");
  if (error) {
    error.textContent = "";
  }
  try {
    if (action === "refresh-detail") {
      await selectAssessment(state.selected.id);
      return;
    }
    if (action === "graph") {
      const graph = await api(`/api/assessments/${state.selected.id}/graph`);
      const container = byId("assessment-graph");
      container.innerHTML = `<h3>Assessment graph</h3><pre>${escapeHtml(JSON.stringify(graph, null, 2))}</pre>`;
      container.hidden = false;
      return;
    }
    if (action === "report") {
      const report = await api(`/api/assessments/${state.selected.id}/report`);
      const container = byId("client-report");
      container.innerHTML = `<h3>Client report</h3><pre>${escapeHtml(report.markdown)}</pre>`;
      container.hidden = false;
      return;
    }
    if (action === "start") {
      await api(`/api/assessments/${state.selected.id}/start`, { method: "POST" });
    } else if (action === "cancel") {
      await api(`/api/assessments/${state.selected.id}/cancel`, { method: "POST" });
    } else if (action === "approve" || action === "reject") {
      const approver = window.prompt("Approver name", "operator");
      if (!approver) {
        return;
      }
      const decision = action === "approve" ? "approved" : "rejected";
      await api(`/api/assessments/${state.selected.id}/intents/${button.dataset.intent}/approval`, {
        method: "POST",
        body: JSON.stringify({ decision, approver }),
      });
    }
    await loadAssessments();
  } catch (err) {
    const currentError = byId("detail-error");
    if (currentError) {
      currentError.textContent = err.message;
    }
  }
});

setInterval(() => {
  if (state.selected && ["running", "pending_approval"].includes(state.selected.status)) {
    selectAssessment(state.selected.id, false).catch(() => {});
  }
}, 2000);

checkHealth();
loadAssessments().catch((err) => {
  byId("assessment-list").innerHTML = `<p class="error">${escapeHtml(err.message)}</p>`;
});
