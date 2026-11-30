// The question rail: each answer and agent behavior the judge gave, the rater's
// agree or disagree and why for each disagree, saving, and Next task once
// everything is saved. Sections: Submission (or the classification's questions)
// and Agent behaviors (each behavior the judge listed, as a card), then the
// behaviors the rater suggests the judge missed.

import { nextTask } from "./listing.js";
import { esc, linkify } from "./render.js";
import { api, state } from "./state.js";

export const RATINGS = ["agree", "disagree"];
export const RATING_NAMES = { agree: "Agree", disagree: "Disagree" };

// Display order, which is also the order `j`/`k` and `1`/`2` move through.
const SECTION_ORDER = { submission: 0, agent_behaviors: 1 };

// The suggestion form's value for a new label, which is not an existing key.
const NEW_LABEL = "__new";
const EMPTY_FORM = { label: "", name: "", definition: "", steps: "", justification: "" };

// Start rating the open target from where the rater left off.
export function startRail(target) {
  target.questions.sort((a, b) => SECTION_ORDER[a.section] - SECTION_ORDER[b.section]);
  const saved = target.review || { ratings: {}, justifications: {}, suggested_behaviors: [] };
  const draft = readDraft(target);
  state.ratings = draft?.ratings || { ...saved.ratings };
  state.justifications = draft?.justifications || { ...saved.justifications };
  state.suggestions = draft?.suggested_behaviors || [...(saved.suggested_behaviors || [])];
  state.suggestionForm = { ...EMPTY_FORM };
  state.selected = Math.max(0, target.questions.findIndex((q) => !state.ratings[q.key]));
  const rail = document.getElementById("questions");
  rail.addEventListener("click", (event) => {
    if (event.target.closest("[data-add-suggestion]")) return addSuggestion();
    const remove = event.target.closest("[data-remove-suggestion]");
    if (remove) return removeSuggestion(Number(remove.dataset.removeSuggestion));
    if (event.target.closest("[data-open-step], textarea, input, select")) return; // followed by the page, or typing
    const card = event.target.closest(".question");
    if (!card) return;
    const button = event.target.closest("[data-rating]");
    if (button) rate(Number(card.dataset.index), button.dataset.rating);
    else select(Number(card.dataset.index));
  });
  // Typing updates the review without redrawing the rail, so the box keeps focus.
  rail.addEventListener("input", (event) => {
    const field = event.target.closest("[data-suggest]");
    if (field) {
      state.suggestionForm[field.dataset.suggest] = field.value;
      if (field.dataset.suggest === "label") renderQuestions();
      return;
    }
    const box = event.target.closest("textarea[data-why]");
    if (!box) return;
    state.justifications[box.dataset.why] = box.value;
    writeDraft();
    renderFoot();
  });
  renderQuestions();
  renderFoot();
}

export function select(index) {
  state.selected = Math.min(Math.max(index, 0), state.target.questions.length - 1);
  renderQuestions();
  document.querySelector(".question.selected")?.scrollIntoView({ block: "nearest" });
}

// Rate one item. A disagree asks why; from the keyboard, an agree moves on to the
// next unrated item.
export function rate(index, rating, { advance = false } = {}) {
  const questions = state.target.questions;
  const key = questions[index].key;
  state.ratings[key] = rating;
  if (rating === "disagree") state.justifications[key] ??= "";
  else delete state.justifications[key];
  writeDraft();
  const unrated = questions.findIndex((q, i) => i > index && !state.ratings[q.key]);
  select(advance && rating === "agree" && unrated !== -1 ? unrated : index);
  if (rating === "disagree") document.querySelector(`textarea[data-why="${key}"]`)?.focus();
  renderFoot();
}

function renderQuestions() {
  const { target } = state;
  const items = target.questions.map((item, index) => ({ item, index }));
  const of = (test) => items.filter(({ item }) => test(item)).map(({ item, index }) => itemHtml(item, index)).join("");
  const judgment = target.stage === "judge";
  const behaviors = of((item) => item.section === "agent_behaviors");
  document.getElementById("questions").innerHTML = `
    ${judgment ? `<li class="rail-section"><h2>Submission</h2></li>` : ""}
    ${of((item) => item.section === "submission")}
    ${judgment ? `
      <li class="rail-section"><h2>Agent behaviors</h2>
        <p>The judge listed the behaviors the session shows. Agree or disagree with each.</p></li>
      ${behaviors || `<li class="rail-note">The judge listed no behaviors.</li>`}
      ${suggestionsHtml()}` : ""}`;
}

// The behaviors this rater suggests the judge missed, and the form to add one.
function suggestionsHtml() {
  const titles = state.listing.labels.agent_behaviors;
  const listed = new Set(state.target.questions.filter((q) => q.section === "agent_behaviors").map((q) => q.key.split(".")[1]));
  const suggested = new Set(state.suggestions.map((s) => s.label).filter(Boolean));
  const form = state.suggestionForm;
  const options = Object.entries(titles)
    .filter(([key]) => !listed.has(key) && !suggested.has(key))
    .map(([key, title]) => `<option value="${esc(key)}" ${form.label === key ? "selected" : ""}>${esc(title)}</option>`)
    .join("");
  const cards = state.suggestions.map((s, index) => `
    <li class="suggestion">
      <h3>${esc(s.label ? titles[s.label] : `New: ${s.name}`)}</h3>
      ${s.label ? "" : `<p class="small">${esc(s.definition)}</p>`}
      ${s.steps.length ? `<p class="small">At ${stepLinks(s.steps)}</p>` : ""}
      <p class="justification">${esc(s.justification)}</p>
      <button type="button" class="link-like" data-remove-suggestion="${index}">Remove</button>
    </li>`).join("");
  const isNew = form.label === NEW_LABEL;
  return `
    <li class="rail-section"><h2>Missed behaviors</h2>
      <p>Optional. Suggest a behavior the session shows that the judge did not list: one of its labels, or a new one.</p></li>
    ${cards}
    <li class="suggest-form">
      <label>Behavior
        <select data-suggest="label">
          <option value="" ${form.label ? "" : "selected"}>Choose a behavior</option>
          ${options}
          <option value="${NEW_LABEL}" ${isNew ? "selected" : ""}>New label…</option>
        </select>
      </label>
      ${isNew ? `
        <label>Name <input data-suggest="name" maxlength="80" value="${esc(form.name)}"></label>
        <label>Definition, one sentence <input data-suggest="definition" maxlength="300" value="${esc(form.definition)}"></label>` : ""}
      <label>Trace steps (optional) <input data-suggest="steps" placeholder="4, 12" value="${esc(form.steps)}"></label>
      <label>Why (required)
        <textarea data-suggest="justification" rows="3" maxlength="2000" placeholder="What the agent did, and where">${esc(form.justification)}</textarea>
      </label>
      <button type="button" data-add-suggestion>Add suggestion</button>
      <p class="save-error" role="alert">${esc(form.error || "")}</p>
    </li>`;
}

function addSuggestion() {
  const form = state.suggestionForm;
  const steps = form.steps.split(/[\s,]+/).filter(Boolean);
  const isNew = form.label === NEW_LABEL;
  let error = "";
  if (!form.label) error = "Choose a behavior.";
  else if (isNew && !(form.name.trim() && form.definition.trim())) error = "A new label needs a name and a definition.";
  else if (!form.justification.trim()) error = "Say why.";
  else if (!steps.every((step) => /^\d+$/.test(step))) error = "Steps are numbers, separated by commas.";
  if (error) {
    state.suggestionForm = { ...form, error };
    renderQuestions();
    return;
  }
  state.suggestions = [
    ...state.suggestions,
    {
      ...(isNew ? { name: form.name.trim(), definition: form.definition.trim() } : { label: form.label }),
      steps: steps.map(Number),
      justification: form.justification.trim(),
    },
  ];
  state.suggestionForm = { ...EMPTY_FORM };
  writeDraft();
  renderQuestions();
  renderFoot();
}

function removeSuggestion(index) {
  state.suggestions = state.suggestions.filter((_, i) => i !== index);
  writeDraft();
  renderQuestions();
  renderFoot();
}

// One item: a card for a question or a behavior. A disagree adds the reason box.
function itemHtml(item, index) {
  const rating = state.ratings[item.key];
  const classes = `question ${index === state.selected ? "selected" : ""} ${rating ? `rated-${rating}` : ""}`;
  const why = rating === "disagree" ? whyBox(item.key) : "";
  const answers = Array.isArray(item.answer) ? item.answer : [item.answer];
  const intro = item.section === "submission" ? "Judge answered" : "Judge found it";
  return `
    <li class="${classes}" data-index="${index}">
      <h2>${esc(item.label)}</h2>
      <div class="answer">
        <span class="answer-intro">${intro}</span>
        ${answers.map((answer) => `<span class="answer-value">${esc(answer)}</span>`).join("")}
        ${item.steps ? `<span class="answer-intro">at ${stepLinks(item.steps)}</span>` : ""}
      </div>
      <p class="justification">${linkify(item.justification)}</p>
      ${rateButtons(rating)}
      ${why}
    </li>`;
}

function whyBox(key) {
  return `
    <label class="why">Why you disagree (required)
      <textarea data-why="${esc(key)}" rows="3" maxlength="2000" placeholder="What the right answer is, and why">${esc(state.justifications[key] || "")}</textarea>
    </label>`;
}

function rateButtons(rating) {
  const definitions = state.listing.rating_definitions;
  return `
    <div class="rate" role="radiogroup" aria-label="Your rating">
      ${RATINGS.map((key, n) => `
        <button type="button" role="radio" class="rate-${key}" data-rating="${key}"
          aria-checked="${rating === key}" data-tip="${esc(definitions[key])}">
          <kbd>${n + 1}</kbd>${RATING_NAMES[key]}
        </button>`).join("")}
    </div>`;
}

function stepLinks(steps) {
  const links = steps.map((step) => `<button type="button" class="link-like" data-open-step="${step}">${step}</button>`);
  return `step${steps.length > 1 ? "s" : ""} ${links.join(", ")}`;
}

// The review as it would be saved: a justification for each disagree, trimmed.
function currentReview() {
  const justifications = Object.fromEntries(
    Object.entries(state.ratings)
      .filter(([, rating]) => rating === "disagree")
      .map(([key]) => [key, (state.justifications[key] || "").trim()]),
  );
  return { ratings: state.ratings, justifications, suggested_behaviors: state.suggestions };
}

// Progress, the save button, and after saving, the way to the next task.
function renderFoot({ justSaved = false, error = "" } = {}) {
  const { target, ratings } = state;
  const total = target.questions.length;
  const rated = target.questions.filter((q) => ratings[q.key]).length;
  const unexplained = Object.values(currentReview().justifications).filter((text) => !text).length;
  const complete = rated === total && !unexplained;
  const saved = Boolean(target.review) && sameReview(currentReview(), target.review);

  let status = `${rated} of ${total} rated`;
  if (rated === total && unexplained) status = `${unexplained} disagree${unexplained === 1 ? "" : "s"} still need${unexplained === 1 ? "s" : ""} a reason`;
  if (saved) status = "Saved";
  else if (complete) status = target.review ? "Changed, not saved yet" : "All rated, not saved yet";

  let nextLink = "";
  if (saved) {
    const next = nextTask(target.id);
    nextLink = next
      ? `<a class="next-link" href="#/review/${encodeURIComponent(next.id)}">Next task</a>`
      : `<a class="next-link" href="#/">Every task is reviewed</a>`;
  }

  document.getElementById("rail-foot").innerHTML = `
    <p class="save-status ${saved ? "saved" : ""}">${status}</p>
    <button type="button" class="primary" id="save" ${complete && !saved ? "" : "disabled"}>
      ${target.review ? "Save changes" : "Save review"}
    </button>
    <p class="save-error" role="alert">${esc(error)}</p>
    ${nextLink}`;
  document.getElementById("save").addEventListener("click", saveReview);
  if (justSaved) document.querySelector(".next-link")?.focus();
}

async function saveReview() {
  const { target } = state;
  try {
    const result = await api("/api/review", { id: target.id }, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentReview()),
    });
    target.review = result.review;
    clearDraft();
    const entry = state.listing.problems.flatMap((problem) => problem.tasks).find((item) => item.id === target.id);
    if (entry) entry.reviewed = true;
    renderFoot({ justSaved: true });
  } catch (error) {
    renderFoot({ error: error.message });
  }
}

function sameReview(a, b) {
  const same = (x, y) => {
    const keys = new Set([...Object.keys(x || {}), ...Object.keys(y || {})]);
    return [...keys].every((key) => (x || {})[key] === (y || {})[key]);
  };
  // The server fills in absent suggestion fields as null, so compare in one shape.
  const suggestions = (review) => JSON.stringify((review?.suggested_behaviors || []).map((s) => [
    s.label ?? null, s.name ?? null, s.definition ?? null, s.steps || [], s.justification,
  ]));
  return same(a?.ratings, b?.ratings) && same(a?.justifications, b?.justifications) && suggestions(a) === suggestions(b);
}

// ---------- Drafts: an unsaved review lives in this browser until saved ----------

function draftKey(id) {
  return `oracle-review:${state.listing.rater}:${id}`;
}

function loadDraft(id) {
  try {
    const draft = JSON.parse(localStorage.getItem(draftKey(id)) || "null");
    return draft && typeof draft.ratings === "object" ? draft : null;
  } catch {
    return null;
  }
}

// The unsaved ratings of one task, kept only for items it still has.
export function draftRatings(id, keys) {
  const known = new Set(keys);
  return Object.fromEntries(
    Object.entries(loadDraft(id)?.ratings || {}).filter(([key, value]) => known.has(key) && RATINGS.includes(value)),
  );
}

function readDraft(target) {
  const draft = loadDraft(target.id);
  if (!draft) return null;
  const ratings = draftRatings(target.id, target.questions.map((q) => q.key));
  const justifications = typeof draft.justifications === "object" && draft.justifications ? draft.justifications : {};
  return {
    ratings,
    justifications: Object.fromEntries(Object.keys(ratings).filter((key) => ratings[key] === "disagree").map((key) => [key, String(justifications[key] || "")])),
    suggested_behaviors: Array.isArray(draft.suggested_behaviors) ? draft.suggested_behaviors : null,
  };
}

function writeDraft() {
  try {
    if (sameReview(currentReview(), state.target.review)) clearDraft();
    else localStorage.setItem(draftKey(state.target.id), JSON.stringify(currentReview()));
  } catch {
    // Without storage, ratings still work until the tab closes.
  }
}

function clearDraft() {
  try {
    localStorage.removeItem(draftKey(state.target.id));
  } catch {
    // Nothing was stored.
  }
}
