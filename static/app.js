"use strict";

const form = document.querySelector("#zip-form");
const input = document.querySelector("#zip");
const submit = document.querySelector("#submit");
const statusText = document.querySelector("#status");
const results = document.querySelector("#results");
const promptField = document.querySelector("#prompt");
const copyStatus = document.querySelector("#copy-status");
const endpoint = form.dataset.endpoint;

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
  document.querySelector("#signal").textContent = `Main finding: ${facts.primary_signal}.`;
  document.querySelector("#station").textContent = facts.station;
  document.querySelector("#distance").textContent = `${facts.station_distance_miles} miles`;
  const annual = facts.annual_average_temperature;
  document.querySelector("#trend").textContent = typeof annual === "string"
    ? "Unavailable"
    : `${annual.per_year.replace(/ F$/, " °F")}/year`;

  document.querySelector("#word").href = report.downloads.word;
  document.querySelector("#package").href = report.downloads.package;
  document.querySelector("#json").href = report.downloads.results;
  const pdf = document.querySelector("#pdf");
  if (report.downloads.pdf) {
    pdf.href = report.downloads.pdf;
  }
  pdf.hidden = !report.downloads.pdf;
  promptField.value = "Use the climate report results below to explain the measured local trends "
    + "in plain English. Distinguish observations from projections. Suggest locally relevant "
    + "adaptation steps, cite sources for any facts you add, and flag anything the results "
    + "cannot establish.\n\n" + JSON.stringify(facts, null, 2);

  copyStatus.textContent = "";
  promptField.hidden = true;
  results.hidden = false;
  document.querySelector("#place").focus();
}

async function watchReport(load) {
  submit.disabled = true;
  input.readOnly = true;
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
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const zip = input.value.trim();
  if (/^[0-9]{5}$/.test(zip)) {
    watchReport(() => getReport(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zip })
    }));
  }
});

document.querySelector("#copy-prompt").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(promptField.value);
    copyStatus.textContent = "Prompt copied. Paste it into ChatGPT.";
  } catch {
    promptField.hidden = false;
    promptField.focus();
    promptField.select();
    copyStatus.textContent = "Copy the selected prompt, then paste it into ChatGPT.";
  }
});

const savedReport = new URL(window.location.href).searchParams.get("report");
if (savedReport && /^[a-f0-9]{32}$/.test(savedReport)) {
  watchReport(() => getReport(`${endpoint}/${savedReport}`));
}
