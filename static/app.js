"use strict";

const form = document.querySelector("#zip-form");
const input = document.querySelector("#zip");
const submit = document.querySelector("#submit");
const statusText = document.querySelector("#status");
const results = document.querySelector("#results");
const mode = document.querySelector("#mode");
const endpoint = form.dataset.endpoint;

input.addEventListener("input", () => {
  results.hidden = true;
  statusText.hidden = true;
  const url = new URL(window.location.href);
  url.searchParams.delete("report");
  history.replaceState(null, "", url);
});

function showStatus(message, isError = false) {
  statusText.hidden = false;
  statusText.classList.toggle("error", isError);
  if (statusText.textContent !== message) {
    statusText.textContent = message;
  }
}

async function getReport(url, options) {
  const response = await fetch(url, { signal: AbortSignal.timeout(15000), ...options });
  const report = await response.json();
  if (!response.ok) {
    throw new Error(report.message || "The climate report service is unavailable.");
  }
  return report;
}

function renderReport(report) {
  const facts = report.facts;
  document.querySelector("#place").textContent = facts.site;
  document.querySelector("#period").textContent = facts.period;
  document.querySelector("#signal").textContent =
    `Main finding: ${facts.primary_signal}. Recommendations: ${facts.recommendations}.`;
  document.querySelector("#station").textContent = `${facts.station} (${facts.station_id})`;
  const point = facts.coordinates.join(", ");
  const gap = facts.elevation_difference_ft;
  const elevation = gap == null ? "" : ` The station is ${Math.round(Math.abs(gap))} ft ${gap < 0 ? "below" : "above"} the ZIP reference point.`;
  document.querySelector("#selection").textContent =
    `ZIP ${report.zip} uses the ${facts.coordinate_source} reference point at ${point}.${elevation} `
    + "The search checks the nearest international airport, then other airports and weather stations for a complete record. "
    + facts.station_selection.join(" ") + " Nearby ZIP codes can share a station and its trends.";
  document.querySelector("#distance").textContent = `${facts.station_distance_miles} miles`;
  const annual = facts.annual_average_temperature;
  document.querySelector("#trend").textContent = typeof annual === "string"
    ? "Unavailable"
    : `${annual.per_year.replace(/ F$/, " °F")}/year`;

  document.querySelector("#word").href = report.downloads.word;
  document.querySelector("#package").href = report.downloads.package;
  document.querySelector("#script").href = report.downloads.script;
  document.querySelector("#data").href = report.downloads.data;
  const pdf = document.querySelector("#pdf");
  if (report.downloads.pdf) {
    pdf.href = report.downloads.pdf;
  }
  pdf.hidden = !report.downloads.pdf;
  results.hidden = false;
  document.querySelector("#place").focus();
}

async function watchReport(load) {
  submit.disabled = true;
  input.readOnly = true;
  if (mode) mode.disabled = true;
  results.hidden = true;
  showStatus("Requesting your climate report…");
  try {
    let report = await load();
    const url = new URL(window.location.href);
    url.searchParams.set("report", report.id);
    history.replaceState(null, "", url);
    input.value = report.zip;

    while (report.state === "queued" || report.state === "running") {
      showStatus(report.message);
      await new Promise(resolve => setTimeout(resolve, 2500));
      report = await getReport(`${endpoint}/${report.id}`);
    }
    showStatus(report.message, report.state === "failed");
    if (report.state === "ready") {
      renderReport(report);
    }
  } catch (error) {
    const temporary = error instanceof TypeError || error instanceof SyntaxError || error.name === "TimeoutError";
    showStatus(temporary ? "The connection was interrupted. Reload this page or try again." : error.message, true);
  } finally {
    submit.disabled = false;
    input.readOnly = false;
    if (mode) mode.disabled = false;
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const zip = input.value.trim();
  if (/^[0-9]{5}$/.test(zip)) {
    watchReport(() => getReport(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zip, mode: mode?.value ?? "general" })
    }));
  }
});

if (mode) {
  mode.addEventListener("change", () => {
    document.querySelector("#plan").hidden = mode.value === "general";
  });
}

const connect = document.querySelector("[data-oai-siwc-button]");
connect?.addEventListener("click", () => sessionStorage.setItem("pendingZip", input.value));
const pendingZip = sessionStorage.getItem("pendingZip");
if (pendingZip) {
  input.value = pendingZip;
  sessionStorage.removeItem("pendingZip");
}

const savedReport = new URL(window.location.href).searchParams.get("report");
if (savedReport && /^[a-f0-9]{32}$/.test(savedReport)) {
  watchReport(() => getReport(`${endpoint}/${savedReport}`));
}
