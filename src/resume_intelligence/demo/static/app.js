"use strict";

const OWN = "own";
const MAX_PDF_BYTES = 10 * 1024 * 1024;
const RESULT = {
  direct: "Shown", semantic: "Related", partial: "Partly shown", no_evidence: "Not shown",
};
const STRENGTH = {
  demonstrated: "Shown in use", related: "Related work", claimed: "Listed, not shown in use",
};
const GROUPS = {
  required: "Required", preferred: "Preferred", responsibility: "Responsibilities",
};
const ADVICE = {
  show_in_use: "Listed but never shown in use",
  name_explicitly: "Present, but not in the job's words",
  add_to_skills: "Shown in the work, missing from the skills list",
  move_up: "Relevant, but not first",
  strengthen_wording: "Weak opening words",
  rename_section: "Unclear section headings",
  confirm_gap: "Not on the resume: ask the candidate",
};
const CHANGE = {
  improved: "Stronger", unconfirmed: "Needs confirming", listed_only: "Keyword only",
  regressed: "Weaker", unchanged: "No change",
};
const VERDICT = {
  stronger: "Stronger evidence", unconfirmed: "Depends on unconfirmed claims",
  mixed: "Mixed result", weaker: "Weaker evidence", no_material_change: "No real change",
};

const $ = (id) => document.getElementById(id);
let samples = null;
let showTailored = null; // Redraws the compared version when its tab is reopened.
let reviewing = null; // Cancels a model review that no longer belongs to the page.
let current = null; // The request behind the results on screen, so a comparison matches them.

// All document text is added as text nodes, so a resume can never inject markup.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

function tag(kind, label) { return el("span", { className: `tag ${kind}` }, label); }

function quote(text, source, kind = "") {
  return el("blockquote", { className: kind }, el("span", {}, text),
    source ? el("cite", {}, source) : null);
}

function fail(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
  if (message) $("status").textContent = "";
}

async function post(path, body) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("The demo is not responding. Check that it is still running in the terminal.");
  }
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

async function busy(button, message, work) {
  fail("");
  $("status").textContent = message;
  // Keep the choices fixed, so that the results always belong to what is selected.
  const controls = [button, ...document.querySelectorAll("fieldset, #compare-form select")];
  for (const control of controls) control.disabled = true;
  try {
    await work();
  } catch (error) {
    fail(error.message);
  } finally {
    for (const control of controls) control.disabled = false;
  }
}

async function readDocument(prefix, key) {
  const file = $(`${prefix}-file`).files[0];
  if (!file) return { [`${key}_text`]: $(`${prefix}-text`).value };
  if (file.size > MAX_PDF_BYTES) throw new Error("The file is larger than 10 MB.");
  const name = file.name.toLowerCase();
  if (name.endsWith(".txt")) return { [`${key}_text`]: await file.text() };
  if (!name.endsWith(".pdf")) throw new Error("Choose a PDF or a text file.");
  const url = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("The file could not be read."));
    reader.readAsDataURL(file);
  });
  return { [`${key}_pdf_base64`]: url.slice(url.indexOf(",") + 1) };
}

// Resume with highlights

// Quotes from a PDF join a heading's lines with "|" or a comma, so separators are interchangeable.
function pattern(text) {
  const words = text.split(/[\s|,]+/).filter(Boolean).map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const bounded = (edge) => (/[\p{L}\p{N}]/u.test(edge) ? "[\\p{L}\\p{N}]" : null);
  const before = bounded(text.trim()[0]);
  const after = bounded(text.trim().slice(-1));
  return new RegExp(
    `${before ? `(?<!${before})` : ""}${words.join("[\\s|,]+(?:[•\\-]\\s+)?")}${after ? `(?!${after})` : ""}`,
    "u");
}

function locate(text, traces) {
  const ranges = [];
  for (const trace of traces) {
    // A listed skill is highlighted in the skills section, not in the first sentence that uses it.
    let from = 0;
    if (trace.source_section === "skills") {
      const heading = text.search(/^.*\bskills\b.*$/im);
      from = Math.max(heading, 0);
    }
    const match = pattern(trace.text).exec(text.slice(from));
    if (!match) continue;
    const range = {
      start: from + match.index, end: from + match.index + match[0].length, kind: trace.strength,
    };
    if (ranges.every((other) => range.end <= other.start || range.start >= other.end)) {
      ranges.push(range);
    }
  }
  return ranges.sort((a, b) => a.start - b.start);
}

// Text read from a PDF marks its headings, which only the parser needs to see.
function forReading(text) { return text.replace(/^#{1,6} /gm, ""); }

function showResume(source, traces = [], caption = "") {
  const view = $("resume-view");
  const text = forReading(source);
  $("resume-caption").textContent = caption;
  const nodes = [];
  let position = 0;
  for (const range of locate(text, traces)) {
    nodes.push(text.slice(position, range.start),
      el("mark", { className: range.kind }, text.slice(range.start, range.end)));
    position = range.end;
  }
  view.replaceChildren(...nodes, text.slice(position));
  const first = view.querySelector("mark");
  if (!first) view.scrollTop = 0;
  if (first) view.scrollTop += first.getBoundingClientRect().top - view.getBoundingClientRect().top - 90;
}

// Requirements

function sourceOf(trace) {
  if (trace.source_section === "education") return "Listed under education";
  if (trace.source_section === "certifications") return "Listed under certifications";
  return [STRENGTH[trace.strength], trace.source_title].filter(Boolean).join(": ");
}

function summaryOf(report) {
  const counts = report.summary.overall;
  return el("div", { id: "match-summary" },
    el("p", { className: "overview" }, report.summary.overview),
    el("ul", { className: "key" }, ...Object.entries(RESULT).map(([kind, label]) =>
      el("li", {}, tag(kind, label), " ", el("b", {}, String(counts[kind]))))),
    ...report.warnings.map((warning) => el("p", { className: "note" }, warning)));
}

function showRequirements(report) {
  const panel = $("panel-match");
  panel.replaceChildren(summaryOf(report));
  for (const [type, heading] of Object.entries(GROUPS)) {
    const matches = report.matches.filter((match) => match.requirement_type === type);
    if (!matches.length) continue;
    panel.append(el("h2", { className: "group" }, heading), ...matches.map(requirement));
  }
  const first = panel.querySelector(".requirement > button");
  if (first) first.click();
}

function requirement(match) {
  const detail = el("div", { className: "detail", hidden: true },
    el("p", {}, match.explanation),
    ...match.evidence_traces.map((trace) => quote(trace.text, sourceOf(trace), trace.strength)));
  const button = el("button", { type: "button" }, el("span", {}, match.requirement),
    tag(match.match_type, RESULT[match.match_type]));
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () => {
    const open = detail.hidden;
    for (const other of document.querySelectorAll('.requirement > button[aria-expanded="true"]')) {
      other.setAttribute("aria-expanded", "false");
      other.nextElementSibling.hidden = true;
    }
    button.setAttribute("aria-expanded", String(open));
    detail.hidden = !open;
    showResume(current.text, open ? match.evidence_traces : []);
  });
  const row = el("div", { className: "requirement" }, button, detail);
  row.dataset.id = match.requirement_id;
  return row;
}

function updateRequirement(match) {
  const old = [...document.querySelectorAll(".requirement")]
    .find((row) => row.dataset.id === match.requirement_id);
  const open = old.firstChild.getAttribute("aria-expanded") === "true";
  const row = requirement(match);
  old.replaceWith(row);
  if (open) row.firstChild.click();
}

// Model review

async function review(target, resumeText) {
  const started = performance.now();
  reviewing = new AbortController();
  const { signal } = reviewing;
  const label = samples.model.provider;
  const response = await fetch("/api/review", {
    method: "POST", signal, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume_text: resumeText, ...target }),
  });
  if (!response.ok) throw new Error((await response.json()).error);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const event of lines.map((line) => JSON.parse(line))) {
      if (signal.aborted) return;
      if (event.match) {
        updateRequirement(event.match);
        continue;
      }
      $("match-summary").replaceWith(summaryOf(event.report));
      showImprovements(event.report);
      const count = event.timing.accepted;
      const seconds = ((performance.now() - started) / 1000).toFixed(1);
      $("status").textContent = event.error
        ? `${event.error} The results from the rules are shown.`
        : `${label} reviewed ${event.timing.asked} open requirements in ${seconds} s and found ` +
          `related evidence for ${count}.`;
    }
  }
}

function startReview() {
  if (!samples.model || !$("use-model").checked) return;
  $("status").textContent += ` ${samples.model.provider} is reviewing what the rules left open…`;
  review(current.target, current.text).catch((error) => {
    if (error.name === "AbortError") return;
    $("status").textContent = "The model review failed. The results from the rules are shown.";
  });
}

// Improvements

function showImprovements(report) {
  const panel = $("panel-improve");
  panel.replaceChildren(el("p", { className: "overview" },
    "Each suggestion points to text already on the resume or asks the candidate a question. " +
    "None of them supplies new skills, results, or figures."));
  for (const [kind, heading] of Object.entries(ADVICE)) {
    const items = report.improvements.filter((item) => item.kind === kind);
    if (!items.length) continue;
    panel.append(el("h2", { className: "group" }, heading), ...items.map(advice));
  }
}

function advice(item) {
  let title = item.subject;
  if (item.current_text) {
    title = el("button", { type: "button", title: "Show on the resume" }, item.subject);
    title.addEventListener("click", () => showResume(current.text, [{
      text: item.current_text, strength: "claimed",
      source_section: item.kind === "show_in_use" && !item.source_title ? "skills" : "",
    }]));
  }
  const repeats = item.requirements.length === 1 && item.requirements[0] === item.subject;
  return el("article", { className: "advice" },
    el("h3", {}, title),
    el("p", {}, item.suggestion),
    item.current_text && item.current_text !== item.subject ? quote(item.current_text) : null,
    item.requirements.length && !repeats
      ? el("p", { className: "for" }, `Supports: ${item.requirements.join("; ")}`) : null);
}

// Comparison

function showComparison(report, tailoredText) {
  const summary = report.comparison_summary;
  const nodes = [el("div", { className: "verdict" },
    tag(summary.verdict, VERDICT[summary.verdict]),
    el("p", { className: "overview" }, summary.explanation))];
  if (summary.claims_to_confirm.length) {
    nodes.push(el("h2", { className: "group" }, "Not in the original: confirm with the candidate"),
      el("ul", { className: "claims" }, ...summary.claims_to_confirm.map((claim) =>
        el("li", {}, claim.text, el("cite", {}, `New: ${claim.details.join(", ")}`)))));
  }
  const changed = report.comparisons.filter((item) => item.change !== "unchanged");
  const same = report.comparisons.filter((item) => item.change === "unchanged");
  if (changed.length) {
    nodes.push(el("h2", { className: "group" }, "What changed for this job"), ...changed.map(change));
  }
  if (same.length) {
    nodes.push(el("details", {},
      el("summary", {}, `${same.length} requirement${same.length === 1 ? "" : "s"} with no change`),
      ...same.map(change)));
  }
  $("comparison").replaceChildren(...nodes);
  showTailored = () => showResume(tailoredText, summary.claims_to_confirm.map((claim) => ({
    text: claim.details.includes("position or title") || claim.details.includes("dates")
      ? claim.source_title : claim.text,
    strength: "claimed", source_section: "",
  })), "Tailored version. New claims are highlighted.");
  showTailored();
}

function change(item) {
  const reworded = item.reworded_evidence;
  const paired = new Set(reworded.flatMap((pair) => [pair.original, pair.revised]));
  const rest = (texts, label) => texts.filter((text) => !paired.has(text))
    .map((text) => quote(text, label));
  return el("article", { className: "change" },
    el("header", {}, el("h3", {}, item.requirement), tag(item.change, CHANGE[item.change])),
    el("p", {}, item.change_explanation),
    ...reworded.flatMap((pair) => [quote(pair.original, "Original"), quote(pair.revised, "Reworded")]),
    ...rest(item.omitted_evidence, "Removed"),
    ...rest(item.newly_surfaced_evidence, "Added"));
}

// Setup

function selected(kind) {
  const list = kind === "resume" ? samples.resumes : samples.jobs;
  return list.find((item) => item.id === $(`${kind}-choice`).value) || null;
}

function selectTab(name) {
  for (const tabButton of document.querySelectorAll('[role="tab"]')) {
    const active = tabButton.id === `tab-${name}`;
    tabButton.setAttribute("aria-selected", String(active));
    tabButton.tabIndex = active ? 0 : -1;
    $(tabButton.getAttribute("aria-controls")).hidden = !active;
  }
  if (name === "compare" && showTailored) showTailored();
  else if (current && $("resume-caption").textContent) showResume(current.text);
}

function clearResults() {
  if (reviewing) reviewing.abort();
  reviewing = null;
  current = null;
  showTailored = null;
  $("findings").hidden = true;
  $("status").textContent = "";
  fail("");
}

function resumeChosen() {
  const sample = selected("resume");
  $("resume-own").hidden = Boolean(sample);
  showResume(sample ? sample.text : "The resume appears here after the analysis.");
  if (sample) $("job-choice").value = sample.suggested_job;
  jobChosen();
}

function jobChosen() {
  const job = selected("job");
  $("job-own").hidden = Boolean(job);
  $("job-preview").hidden = !job;
  if (job) $("job-preview").querySelector("pre").textContent = job.text;
  clearResults();
}

function versionChosen() {
  showTailored = null;
  if (current) showResume(current.text);
  $("version-own").hidden = $("version-choice").value !== OWN;
  $("comparison").replaceChildren();
}

$("setup").addEventListener("submit", (event) => {
  event.preventDefault();
  busy($("analyze"), "Analyzing the resume…", async () => {
    clearResults();
    $("status").textContent = "Analyzing the resume…";
    const resume = selected("resume");
    const job = selected("job");
    const document_ = resume ? { resume_text: resume.text } : await readDocument("resume", "resume");
    const target = {
      job_description: job ? job.text : $("job-text").value,
      job_title: job ? job.title : $("job-title").value,
      company: job ? job.company : "",
    };
    const started = performance.now();
    const result = await post("/api/analyze", { ...document_, ...target });
    current = { text: result.resume_text, target };
    $("version-choice").replaceChildren(
      ...(resume ? resume.versions : []).map((item) => new Option(item.label, item.id)),
      new Option("Another version…", OWN));
    versionChosen();
    showResume(current.text);
    $("findings").hidden = false;
    selectTab("match");
    showRequirements(result.report);
    showImprovements(result.report);
    $("status").textContent =
      `${result.report.matches.length} requirements checked for ${result.report.job_title} in ` +
      `${((performance.now() - started) / 1000).toFixed(1)} s.`;
    startReview();
  });
});

$("compare-form").addEventListener("submit", (event) => {
  event.preventDefault();
  busy($("compare"), "Comparing the versions…", async () => {
    $("comparison").replaceChildren();
    const resume = selected("resume");
    const version = resume && resume.versions.find((item) => item.id === $("version-choice").value);
    const tailored = version ? { tailored_text: version.text }
      : await readDocument("version", "tailored");
    const result = await post("/api/compare",
      { resume_text: current.text, ...tailored, ...current.target });
    showComparison(result.report, result.tailored_text);
    $("status").textContent = "Comparison finished.";
  });
});

const tabs = [...document.querySelectorAll('[role="tab"]')];
tabs.forEach((button, index) => {
  button.addEventListener("click", () => selectTab(button.id.slice(4)));
  button.addEventListener("keydown", (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const next = tabs[(index + step + tabs.length) % tabs.length];
    next.focus();
    next.click();
  });
});
$("resume-choice").addEventListener("change", resumeChosen);
$("job-choice").addEventListener("change", jobChosen);
$("version-choice").addEventListener("change", versionChosen);

(async () => {
  try {
    samples = await (await fetch("/api/samples")).json();
  } catch {
    fail("The samples could not be loaded. Restart the demo and reload this page.");
    return;
  }
  if (samples.model) {
    const { provider, name, local } = samples.model;
    $("model-option").hidden = false;
    $("model-option").querySelector("span").textContent = `Review with ${name}`;
    $("privacy").textContent = local ? "Runs on this computer. Nothing is saved."
      : `Statements from the resume are sent to ${provider}, without name or contact details. ` +
        "Nothing is saved here.";
  }
  $("resume-choice").replaceChildren(
    ...samples.resumes.map((item) => new Option(`${item.name}: ${item.label}`, item.id)),
    new Option("Use another resume…", OWN));
  $("job-choice").replaceChildren(
    ...samples.jobs.map((item) => new Option(`${item.title}, ${item.company}`, item.id)),
    new Option("Use another job…", OWN));
  resumeChosen();
})();
