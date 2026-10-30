"use strict";
const $ = (selector) => document.querySelector(selector);
const state = { files: [], incident: null, pending: false };
const el = (tag, className, content) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
};
const clear = (selector) => $(selector).replaceChildren();
const formatDate = (value) =>
  new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
const bytes = (value) => `${(value / 1000).toFixed(1)} KB`;

function showError(message) {
  $("#error").textContent = message;
  $("#error").hidden = false;
  $("#error").scrollIntoView({ block: "center", behavior: "smooth" });
}
async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (response.status === 204) return null;
  const result = await response.json();
  if (!response.ok) {
    const detail = result.detail;
    throw new Error(
      Array.isArray(detail)
        ? detail.map((item) => item.message).join("; ")
        : detail || "Request failed.",
    );
  }
  return result;
}
async function withBusy(task) {
  if (state.pending) return;
  state.pending = true;
  $("#busy").hidden = false;
  $("#error").hidden = true;
  try {
    await task();
  } catch (error) {
    showError(error.message || "Something went wrong.");
  } finally {
    state.pending = false;
    $("#busy").hidden = true;
  }
}
function drawFiles() {
  clear("#file-list");
  state.files.forEach((file, index) => {
    const row = el("div", "file-row");
    row.append(el("span", "", `${file.name} · ${bytes(file.size)}`));
    const remove = el("button", "", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove ${file.name}`);
    remove.addEventListener("click", () => {
      state.files.splice(index, 1);
      drawFiles();
    });
    row.append(remove);
    $("#file-list").append(row);
  });
  $("#analyze-button").disabled = !state.files.length;
}
function addFiles(files) {
  $("#error").hidden = true;
  const merged = [...state.files, ...Array.from(files)];
  if (merged.length > 16) return showError("Choose at most 16 files.");
  if (merged.some((file) => !/\.(json|ya?ml|log|txt)$/i.test(file.name)))
    return showError("Use JSON, YAML, LOG, or TXT files.");
  if (merged.some((file) => file.size > 200000 || !file.size))
    return showError("Each file must contain 1–200,000 bytes.");
  if (merged.reduce((sum, file) => sum + file.size, 0) > 1000000)
    return showError("The total bundle must be at most 1 MB.");
  if (new Set(merged.map((file) => file.name)).size !== merged.length)
    return showError("Each filename must be unique. Remove duplicates first.");
  state.files = merged;
  drawFiles();
}
function selectView(view, focus = false) {
  for (const name of ["findings", "timeline", "sources"]) {
    const selected = name === view;
    $(`#${name}-view`).hidden = !selected;
    const tab = $(`#${name}-tab`);
    tab.classList.toggle("selected", selected);
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    if (selected && focus) tab.focus();
  }
}
function drawFindings() {
  clear("#findings");
  const filter = $("#severity-filter").value;
  const findings = state.incident.findings.filter(
    (finding) => filter === "all" || finding.severity === filter,
  );
  if (!findings.length) {
    $("#findings").append(
      el(
        "div",
        "empty-state",
        state.incident.findings.length
          ? "No findings match this filter."
          : "No supported failure signals found. This snapshot does not establish cluster health. Check source completeness and collection time.",
      ),
    );
  }
  findings.forEach((finding) => {
    const card = el("article", "finding");
    const heading = el("div", "finding-title");
    heading.append(
      el("h3", "", finding.title),
      el("span", `severity ${finding.severity}`, finding.severity),
    );
    card.append(
      heading,
      el(
        "div",
        "resource-label",
        `${finding.resource}${finding.container ? " / " + finding.container : ""}`,
      ),
    );
    for (const [title, content] of [
      ["OBSERVED", finding.observation],
      ["POSSIBLE EXPLANATION", finding.hypothesis],
    ]) {
      const section = el("div", "finding-section");
      section.append(el("h4", "", title), el("p", "", content));
      card.append(section);
    }
    const checks = el("div", "finding-section");
    checks.append(el("h4", "", "NEXT CHECKS"));
    const list = el("ol");
    finding.checks.forEach((check) => list.append(el("li", "", check)));
    checks.append(list);
    card.append(checks);
    const proof = el("details", "evidence");
    proof.append(
      el(
        "summary",
        "",
        `View supporting evidence (${finding.evidence.length})`,
      ),
    );
    finding.evidence.forEach((item) => {
      proof.append(
        el("div", "evidence-source", `${item.source} · ${item.location}`),
        el("pre", "", item.excerpt),
      );
    });
    card.append(proof);
    $("#findings").append(card);
  });
}
function drawIncident(incident) {
  state.incident = incident;
  $("#results").hidden = false;
  $("#sample-section").hidden = true;
  $("#result-title").textContent = incident.title;
  $("#result-summary").textContent = incident.summary;
  $("#export-md").href = `/api/incidents/${incident.id}/report.md`;
  $("#export-json").href = `/api/incidents/${incident.id}/report.json`;
  clear("#metrics");
  for (const [label, value, color] of [
    [
      "CRITICAL FINDINGS",
      incident.findings.filter((f) => f.severity === "critical").length,
      "critical",
    ],
    [
      "WARNINGS",
      incident.findings.filter((f) => f.severity === "warning").length,
      "warning",
    ],
    ["SOURCE FILES", incident.sources.length, "teal"],
    ["TIMELINE ENTRIES", incident.timeline.length, ""],
  ]) {
    const metric = el("div", "metric");
    metric.append(
      el("span", "metric-label", label),
      el("span", `metric-value ${color}`, String(value)),
    );
    $("#metrics").append(metric);
  }
  $("#severity-filter").value = "all";
  drawFindings();
  clear("#timeline");
  incident.timeline.forEach((entry) => {
    const row = el("article", "timeline-item");
    row.append(
      el(
        "time",
        "timeline-time",
        entry.timestamp
          ? new Date(entry.timestamp)
              .toISOString()
              .replace("T", " ")
              .replace(".000Z", " UTC")
          : "UNKNOWN TIME",
      ),
      el("h3", "", entry.summary),
      el(
        "p",
        "",
        `${entry.resource} · ${entry.evidence.source} · ${entry.evidence.location}`,
      ),
    );
    const proof = el("details", "evidence");
    proof.append(
      el("summary", "", "View evidence"),
      el("pre", "", entry.evidence.excerpt),
    );
    row.append(proof);
    $("#timeline").append(row);
  });
  if (!incident.timeline.length)
    $("#timeline").append(
      el(
        "div",
        "empty-state",
        "No timeline entries were found in this snapshot.",
      ),
    );
  clear("#sources");
  incident.sources.forEach((source) => {
    const card = el("article", "source-card");
    card.append(
      el("strong", "", source.name),
      el(
        "p",
        "",
        `${source.kind} · ${bytes(source.bytes)} · ${source.resources} Kubernetes resources`,
      ),
    );
    $("#sources").append(card);
  });
  clear("#warnings");
  const notes = incident.warnings.length
    ? incident.warnings
    : [
        "Snapshot analysis only. Findings can describe historical failures; compare with current state.",
      ];
  notes.forEach((warning) => $("#warnings").append(el("li", "", warning)));
  selectView("findings");
  $("#results").scrollIntoView({ behavior: "smooth", block: "start" });
  document.title = `${incident.title} · DeployLens`;
}
async function loadHistory() {
  const history = await api("/api/incidents");
  clear("#history");
  $("#history-count").textContent = String(history.length);
  $("#mobile-history").replaceChildren();
  const placeholder = el("option", "", "Choose a recent report");
  placeholder.value = "";
  $("#mobile-history").append(placeholder);
  if (!history.length)
    $("#history").append(
      el("p", "muted small", "Your investigations will appear here."),
    );
  history.forEach((item) => {
    const option = el("option", "", item.title);
    option.value = item.id;
    option.selected = state.incident?.id === item.id;
    $("#mobile-history").append(option);
    const button = el(
      "button",
      `history-item${state.incident?.id === item.id ? " selected" : ""}`,
    );
    button.append(
      el("strong", "", item.title),
      el(
        "span",
        "",
        `${formatDate(item.created_at)} · ${item.finding_count} findings`,
      ),
    );
    button.addEventListener("click", () =>
      withBusy(async () => {
        drawIncident(await api(`/api/incidents/${item.id}`));
        await loadHistory();
      }),
    );
    $("#history").append(button);
  });
}
$("#file-input").addEventListener("change", (event) => {
  addFiles(event.target.files);
  event.target.value = "";
});
$("#drop-zone").addEventListener("dragover", (event) => {
  event.preventDefault();
  $("#drop-zone").classList.add("dragging");
});
$("#drop-zone").addEventListener("dragleave", () =>
  $("#drop-zone").classList.remove("dragging"),
);
$("#drop-zone").addEventListener("drop", (event) => {
  event.preventDefault();
  $("#drop-zone").classList.remove("dragging");
  addFiles(event.dataTransfer.files);
});
$("#analyze-button").addEventListener("click", () =>
  withBusy(async () => {
    const files = await Promise.all(
      state.files.map(async (file) => ({
        name: file.name,
        content: await file.text(),
      })),
    );
    const payload = {
      title: $("#incident-title").value.trim() || "Uploaded diagnostic bundle",
      files,
    };
    drawIncident(
      await api("/api/incidents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    );
    await loadHistory();
  }),
);
$("#severity-filter").addEventListener("change", drawFindings);
$("#mobile-history").addEventListener("change", (event) => {
  const id = event.target.value;
  if (id)
    withBusy(async () => {
      drawIncident(await api(`/api/incidents/${id}`));
      await loadHistory();
    });
});
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => selectView(tab.dataset.view));
  tab.addEventListener("keydown", (event) => {
    const tabs = [...document.querySelectorAll(".tab")];
    const index = tabs.indexOf(tab);
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      selectView(
        tabs[
          (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) %
            tabs.length
        ].dataset.view,
        true,
      );
    }
  });
});
$("#new-investigation").addEventListener("click", () => {
  state.incident = null;
  state.files = [];
  drawFiles();
  $("#results").hidden = true;
  $("#sample-section").hidden = false;
  $("#error").hidden = true;
  $("#incident-title").value = "";
  document.title = "DeployLens · Incident workspace";
  $("#incident-title").focus();
  loadHistory().catch((error) => showError(error.message));
});
$("#delete-incident").addEventListener("click", () => {
  if (
    !state.incident ||
    !window.confirm(
      "Delete this saved investigation? This removes its report from local history.",
    )
  )
    return;
  const id = state.incident.id;
  withBusy(async () => {
    await api(`/api/incidents/${id}`, { method: "DELETE" });
    state.incident = null;
    $("#results").hidden = true;
    $("#sample-section").hidden = false;
    await loadHistory();
    document.title = "DeployLens · Incident workspace";
  });
});
async function initialize() {
  const samples = await api("/api/samples");
  samples.forEach((sample, index) => {
    const button = el("button", "sample");
    const number = el("div", "sample-number");
    number.append(
      el("span", "", `SCENARIO ${String(index + 1).padStart(2, "0")}`),
      el("span", "", "↗"),
    );
    button.append(
      number,
      el("h3", "", sample.title),
      el("p", "", sample.description),
    );
    button.addEventListener("click", () =>
      withBusy(async () => {
        const payload = await api(`/api/samples/${sample.id}`);
        drawIncident(
          await api("/api/incidents", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          }),
        );
        await loadHistory();
      }),
    );
    $("#samples").append(button);
  });
  await loadHistory();
}
initialize().catch((error) => showError(error.message));
