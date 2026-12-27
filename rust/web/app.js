"use strict";

const app = document.querySelector("#app");
const pageTitle = document.querySelector("#page-title");
const pageEyebrow = document.querySelector("#page-eyebrow");
const continueButton = document.querySelector("#continue-button");
const reviewBadge = document.querySelector("#review-badge");
const toastElement = document.querySelector("#toast");

const cache = new Map();
let toastTimer;

function element(tag, className, text) {
  const result = document.createElement(tag);
  if (className) result.className = className;
  if (text !== undefined && text !== null) result.textContent = text;
  return result;
}

function add(parent, ...children) {
  for (const child of children.flat()) {
    if (child !== null && child !== undefined) parent.append(child);
  }
  return parent;
}

function headingBlock(title, detail) {
  const wrapper = element("div", "section-heading");
  add(wrapper, element("h2", "", title));
  if (detail) add(wrapper, element("p", "", detail));
  return wrapper;
}

function list(items, ordered = false, className = "") {
  const result = element(ordered ? "ol" : "ul", className);
  for (const item of items || []) add(result, element("li", "", item));
  return result;
}

function pill(text, variant) {
  return element("span", `pill ${variant || "locked"}`, text);
}

function codeBlock(text) {
  const pre = element("pre");
  add(pre, element("code", "", text));
  return pre;
}

function card(...classes) {
  return element("section", ["card", ...classes].filter(Boolean).join(" "));
}

function buttonLink(label, href, secondary = false) {
  const link = element("a", `button${secondary ? " secondary" : ""}`, label);
  link.href = href;
  return link;
}

function setHeader(eyebrow, title) {
  pageEyebrow.textContent = eyebrow;
  pageTitle.textContent = title;
}

function toast(message) {
  clearTimeout(toastTimer);
  toastElement.textContent = message;
  toastElement.classList.add("visible");
  toastTimer = setTimeout(() => toastElement.classList.remove("visible"), 3500);
}

async function api(path, options = {}) {
  const response = await fetch("." + path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`);
  return payload;
}

async function cached(path) {
  if (!cache.has(path)) cache.set(path, api(path));
  return cache.get(path);
}

function invalidate(...paths) {
  for (const path of paths) cache.delete(path);
}

function allLessons(curriculum) {
  return curriculum.phases.flatMap((phase) => phase.lessons);
}

function lessonStatus(lesson, state) {
  const recorded = state.lesson_progress[lesson.id];
  if (lesson.id === state.current_lesson_id && recorded?.status === "revalidation_required") return "revalidation";
  if (lesson.id === state.current_lesson_id && recorded?.status === "revalidation_preparation_required") return "revalidation-preparation";
  if (lesson.id === state.current_lesson_id && recorded?.status === "content_preparation_required") return "preparation";
  if (recorded?.status === "complete") return "complete";
  if (lesson.id === state.current_lesson_id) return "current";
  if (recorded?.status === "revalidation_required") return "queued";
  if (recorded?.status === "revalidation_preparation_required") return "queued";
  const prerequisitesComplete = lesson.prerequisites.every(
    (id) => state.lesson_progress[id]?.status === "complete",
  );
  return prerequisitesComplete ? "available" : "locked";
}

function statusLabel(status) {
  return {
    complete: "Complete",
    current: "Current",
    available: "Available",
    revalidation: "Revalidate",
    preparation: "Trainer preparation",
    "revalidation-preparation": "Refresh before revalidation",
    queued: "Revalidation queued",
    locked: "Planned",
  }[status] || status;
}

function formatDate(dateText) {
  if (!dateText) return "-";
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  }).format(new Date(`${dateText}T12:00:00`));
}

function scorePercent(state, curriculum) {
  const lessons = allLessons(curriculum);
  const complete = lessons.filter(
    (lesson) => state.lesson_progress[lesson.id]?.status === "complete",
  ).length;
  return { complete, total: lessons.length, percent: Math.round((complete / lessons.length) * 100) };
}

function renderEmpty(title, detail) {
  const empty = card("empty");
  add(
    empty,
    element("div", "empty-mark", "✓"),
    element("h2", "", title),
    element("p", "", detail),
  );
  return empty;
}

function renderHeatmap(activity) {
  const wrapper = card("flat", "heatmap-card");
  const header = element("div", "heatmap-header");
  const copy = element("div");
  add(copy, element("h2", "", "Practice consistency"), element("p", "muted", "Submissions, reviews, evaluations, completions, and recorded dojo sessions"));
  const summary = element("div", "heatmap-summary");
  add(
    summary,
    element("strong", "", `${activity.total_events} event${activity.total_events === 1 ? "" : "s"}`),
    element("span", "", `${activity.active_days} active day${activity.active_days === 1 ? "" : "s"} · ${activity.current_streak} day streak`),
  );
  add(header, copy, summary);

  const body = element("div", "heatmap-body");
  const weekdays = element("div", "heatmap-weekdays");
  for (const label of ["", "Mon", "", "Wed", "", "Fri", ""]) add(weekdays, element("span", "", label));
  const scroll = element("div", "heatmap-scroll");
  const grid = element("div", "heatmap-grid");
  for (const day of activity.days) {
    const cell = element("span", `heat-cell level-${day.level}`);
    cell.title = `${formatDate(day.date)}: ${day.count} activit${day.count === 1 ? "y" : "ies"}`;
    cell.setAttribute("aria-label", cell.title);
    add(grid, cell);
  }
  add(scroll, grid);
  add(body, weekdays, scroll);
  const legend = element("div", "heatmap-legend");
  add(legend, element("span", "", "Less"));
  for (let level = 0; level <= 4; level += 1) add(legend, element("span", `heat-cell level-${level}`));
  add(legend, element("span", "", "More"));
  add(wrapper, header, body, legend);
  return wrapper;
}

async function renderDashboard() {
  const [dashboard, curriculum] = await Promise.all([
    api("/api/dashboard"),
    cached("/api/curriculum"),
  ]);
  const { state, current_lesson: lesson } = dashboard;
  const currentPhase = curriculum.phases.find((phase) => phase.id === state.current_phase_id);
  const progress = scorePercent(state, curriculum);
  setHeader("Rust training", "Dashboard");
  continueButton.href = `#lesson/${lesson.id}`;
  reviewBadge.hidden = dashboard.due_reviews.length === 0;
  reviewBadge.textContent = dashboard.due_reviews.length;

  const hero = card("hero");
  const heroCopy = element("div");
  add(
    heroCopy,
    element("p", "eyebrow", `${currentPhase.id} · ${currentPhase.title}`),
    element("h2", "", `${lesson.id} · ${lesson.title}`),
    element("p", "", lesson.objectives.join(" · ")),
  );
  const heroButtons = element("div", "button-row");
  add(
    heroButtons,
    buttonLink("Open current lesson", `#lesson/${lesson.id}`),
    buttonLink("Practice completed lessons", "#practice", true),
    buttonLink("View curriculum", "#curriculum", true),
  );
  add(heroCopy, heroButtons);
  add(hero, heroCopy, element("div", "hero-number", lesson.id.replace("L", "")));

  const metrics = element("div", "grid four");
  const reviewMetric = card("metric", "flat");
  add(
    reviewMetric,
    element("span", "metric-label", "Due reviews"),
    element("strong", "metric-value", String(dashboard.due_reviews.length)),
    element(
      "span",
      "metric-detail",
      dashboard.due_reviews.length ? "Recall before new material" : `${dashboard.upcoming_review_count} scheduled ahead`,
    ),
  );
  const submissionMetric = card("metric", "flat");
  add(
    submissionMetric,
    element("span", "metric-label", "Awaiting evaluation"),
    element("strong", "metric-value", String(dashboard.pending_submissions.length)),
    element("span", "metric-detail", "Submit in a lesson, then ask Codex to grade it"),
  );
  const pacingMetric = card("metric", "flat");
  const pacing = dashboard.pacing;
  add(
    pacingMetric,
    element("span", "metric-label", "Learning pace"),
    element("strong", "metric-value", `${pacing.daily_used}/${pacing.daily_limit}`),
    element("span", "metric-detail", `${pacing.weekly_used}/${pacing.weekly_limit} lessons this ISO week`),
  );
  const progressMetric = card("metric", "flat");
  const track = element("div", "progress-track");
  const fill = element("div", "progress-fill");
  fill.style.width = `${Math.max(progress.percent, 1)}%`;
  add(track, fill);
  add(
    progressMetric,
    element("span", "metric-label", "Curriculum progress"),
    element("strong", "metric-value", `${progress.percent}%`),
    element("span", "metric-detail", `${progress.complete} of ${progress.total} lessons mastered`),
    track,
  );
  add(metrics, reviewMetric, submissionMetric, pacingMetric, progressMetric);

  const lower = element("div", "grid two");
  const next = card("flat", "next-action");
  add(
    next,
    element("p", "eyebrow", "Next action"),
    element("h2", "", "One clear step"),
    element("p", "", state.next_action),
  );
  if (!pacing.can_complete_lesson) {
    add(
      next,
      element("p", "muted", "The lesson completion quota is reached. Reviews, corrections, and fresh completed-lesson practice remain open."),
      buttonLink("Open practice gym", "#practice", true),
    );
  }
  const destination = card("flat");
  add(
    destination,
    element("p", "eyebrow", "Why this matters"),
    element("h2", "", "The long arc"),
    element("p", "", lesson.backend_connection),
    buttonLink("See the capstone architecture", "#capstone", true),
  );
  add(lower, next, destination);

  app.replaceChildren(hero, metrics, renderHeatmap(dashboard.activity), lower);
}

async function renderCurriculum() {
  const [curriculum, state] = await Promise.all([
    cached("/api/curriculum"),
    cached("/api/state"),
  ]);
  setHeader("Learning path", "Curriculum");
  const intro = card("flat");
  add(
    intro,
    element("h2", "", curriculum.title),
    element("p", "muted", curriculum.approach),
  );
  if (curriculum.dependency_selection_policy) {
    add(intro, element("div", "gate", `Dependency policy: ${curriculum.dependency_selection_policy}`));
  }
  const phases = curriculum.phases.map((phase) => {
    const wrapper = card("phase");
    const phaseHeader = element("div", "phase-header");
    const copy = element("div");
    add(copy, element("h2", "", phase.title), element("p", "", phase.outcome));
    add(phaseHeader, element("div", "phase-id", phase.id), copy);
    add(wrapper, phaseHeader, element("div", "gate", `Phase gate: ${phase.gate}`));
    const lessonList = element("div", "lesson-list");
    for (const lesson of phase.lessons) {
      const status = lessonStatus(lesson, state);
      const row = element("a", "lesson-row");
      row.href = `#lesson/${lesson.id}`;
      const detail = element("div");
      add(
        detail,
        element("div", "lesson-title", lesson.title),
        element("div", "lesson-meta", `${lesson.duration} · ${lesson.exercises.length} exercise${lesson.exercises.length === 1 ? "" : "s"}`),
      );
      add(row, element("span", "lesson-code", lesson.id), detail, pill(statusLabel(status), status));
      add(lessonList, row);
    }
    add(wrapper, lessonList);
    return wrapper;
  });
  app.replaceChildren(intro, ...phases);
}

function renderRubric(curriculum) {
  const wrapper = card("flat");
  add(wrapper, element("h3", "", "How this is evaluated"));
  const grid = element("div", "rubric-grid");
  for (const dimension of curriculum.grading.dimensions) {
    const item = element("div", "rubric-item");
    add(item, element("strong", "", dimension.name), element("span", "", "0–4 points"));
    add(grid, item);
  }
  add(wrapper, grid, element("p", "muted", curriculum.grading.pass_rule));
  return wrapper;
}

function renderExercise(exercise, lesson, allowSubmission) {
  const wrapper = card("exercise");
  add(
    wrapper,
    element("div", "exercise-label", exercise.id),
    element("h3", "", exercise.title),
    element("p", "", exercise.brief),
    element("h4", "", "Requirements"),
    list(exercise.requirements, true),
    element("h4", "", "Required checks"),
    list(exercise.checks, false, "check-list"),
    element("h4", "", "Explain in your submission"),
    list(exercise.submission_questions),
  );
  if (allowSubmission) {
    const openForm = element("button", "button secondary", "Prepare submission");
    openForm.type = "button";
    openForm.addEventListener("click", () => {
      document.querySelector("#submission-panel")?.scrollIntoView({ behavior: "smooth" });
      document.querySelector("#exercise-id").value = exercise.id;
    });
    add(wrapper, openForm);
  }
  return wrapper;
}

function renderPracticeBank(practice) {
  const wrapper = element("section", "practice-bank");
  const intro = card("flat", "practice-intro");
  const intensity = practice.intensity === "high" ? "High-intensity topic" : "Standard practice";
  add(
    intro,
    element("p", "eyebrow", intensity),
    element("h2", "", `${practice.total_questions} deliberate-practice questions`),
    element("p", "muted", `${practice.mastered_total}/${practice.total_questions} mastered · ${practice.required_per_category} required in each category. Complete them in manageable batches; every category must be demonstrated before lesson mastery.`),
  );
  add(wrapper, intro);
  for (const [categoryIndex, category] of practice.categories.entries()) {
    const section = element("details", "practice-category");
    section.open = categoryIndex === 0;
    const summary = element("summary");
    const summaryCopy = element("span");
    add(summaryCopy, element("strong", "", category.title), element("small", "", category.description));
    add(summary, summaryCopy, pill(`${category.mastered_count}/${category.questions.length}`, category.mastered_count === category.questions.length ? "complete" : practice.intensity === "high" ? "developing" : "new"));
    add(section, summary);
    const questions = element("div", "practice-questions");
    for (const question of category.questions) {
      const label = element("label", "practice-question");
      const checkbox = element("input");
      checkbox.type = "checkbox";
      checkbox.value = question.id;
      checkbox.dataset.practiceQuestion = "true";
      checkbox.checked = question.mastered;
      checkbox.disabled = question.mastered;
      if (question.mastered) label.classList.add("mastered");
      const content = element("span");
      add(content, element("code", "practice-id", question.id), element("span", "practice-prompt", question.prompt));
      add(label, checkbox, content);
      add(questions, label);
    }
    add(section, questions);
    add(wrapper, section);
  }
  return wrapper;
}

function submissionForm(lesson) {
  const wrapper = card("submission-form");
  wrapper.id = "submission-panel";
  add(
    wrapper,
    element("p", "eyebrow", "When your attempt is ready"),
    element("h2", "", "Submit for trainer evaluation"),
    element("p", "muted", "Select every practice question included in this attempt. The site records the batch; then tell Codex so it can inspect the files, run the checks, and publish an evaluation."),
  );
  const form = element("form", "form-grid");

  const exerciseLabel = element("label", "", "Exercise");
  const select = element("select");
  select.id = "exercise-id";
  select.name = "exercise_id";
  for (const exercise of lesson.exercises) {
    const option = element("option", "", `${exercise.id} · ${exercise.title}`);
    option.value = exercise.id;
    add(select, option);
  }
  add(exerciseLabel, select);

  const pathLabel = element("label", "", "Exercise path");
  const pathHint = element("small", "", "Repository-relative directory containing your Cargo crate");
  const pathInput = element("input");
  pathInput.name = "path";
  pathInput.required = true;
  pathInput.placeholder = `exercises/${lesson.id.toLowerCase().replace("l", "")}-your-crate`;
  add(pathLabel, pathHint, pathInput);

  const resultsLabel = element("label", "", "Command results");
  const resultsHint = element("small", "", "Paste output or state which required commands succeeded and include every failure");
  const resultsInput = element("textarea");
  resultsInput.name = "command_results";
  resultsInput.required = true;
  add(resultsLabel, resultsHint, resultsInput);

  const explanationLabel = element("label", "", "Reasoning and answers");
  const explanationHint = element("small", "", "Answer the exercise questions in your own words and mention where you needed help");
  const explanationInput = element("textarea");
  explanationInput.name = "explanation";
  explanationInput.required = true;
  explanationInput.style.minHeight = "190px";
  add(explanationLabel, explanationHint, explanationInput);

  const submit = element("button", "button", "Record submission");
  submit.type = "submit";
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    submit.textContent = "Recording…";
    const formData = new FormData(form);
    try {
      await api("/api/submissions", {
        method: "POST",
        body: JSON.stringify({
          lesson_id: lesson.id,
          exercise_id: formData.get("exercise_id"),
          path: formData.get("path"),
          command_results: formData.get("command_results"),
          explanation: formData.get("explanation"),
          practice_question_ids: Array.from(document.querySelectorAll("input[data-practice-question]:checked:not(:disabled)"), (item) => item.value),
        }),
      });
      form.reset();
      document.querySelectorAll("input[data-practice-question]:not(:disabled)").forEach((item) => {
        item.checked = false;
      });
      invalidate("/api/dashboard");
      toast("Submission recorded. Tell Codex it is ready for evaluation.");
    } catch (error) {
      toast(error.message);
    } finally {
      submit.disabled = false;
      submit.textContent = "Record submission";
    }
  });
  add(form, exerciseLabel, pathLabel, resultsLabel, explanationLabel, submit);
  add(wrapper, form);
  return wrapper;
}

async function renderLesson(lessonId) {
  const [curriculum, state, practice] = await Promise.all([
    cached("/api/curriculum"),
    cached("/api/state"),
    api(`/api/practice/${encodeURIComponent(lessonId)}`),
  ]);
  const lesson = allLessons(curriculum).find((item) => item.id === lessonId);
  if (!lesson) throw new Error(`Unknown lesson ${lessonId}`);
  const status = lessonStatus(lesson, state);
  const accessible = !["locked", "queued", "preparation", "revalidation-preparation"].includes(status);
  setHeader("Lesson", `${lesson.id} · ${lesson.title}`);

  const intro = card("flat", "lesson-intro");
  const meta = element("div", "meta-line");
  add(meta, pill(statusLabel(status), status), element("span", "", lesson.duration));
  if (lesson.prerequisites.length) add(meta, element("span", "", `Prerequisites: ${lesson.prerequisites.join(", ")}`));
  add(
    intro,
    meta,
    element("h2", "", lesson.title),
    element("p", "muted", lesson.backend_connection),
    element("h3", "", "Learning objectives"),
    list(lesson.objectives),
  );
  const topics = element("ul", "topic-list");
  for (const topic of lesson.topics) add(topics, element("li", "", topic));
  add(intro, topics);
  if (accessible) window.attachTrainer(intro, lesson, practice);

  if (!accessible) {
    const planned = card("flat", "empty");
    const needsPreparation = ["preparation", "revalidation-preparation"].includes(status);
    add(
      planned,
      element("div", "empty-mark", "→"),
      element("h2", "", needsPreparation ? "Current dependency fixtures are being prepared" : "This lesson is planned, not assigned"),
      element("p", "", needsPreparation
        ? "The trainer must select compatible crate versions and publish concrete build, debug, lint, and application fixtures before this lesson accepts work. Your position is preserved while that material is prepared."
        : `Master ${lesson.prerequisites.join(", ")} first. Its full teaching material and exercises will open when prerequisites are secure, and may be adapted to your evidence.`),
      buttonLink("Return to current lesson", `#lesson/${state.current_lesson_id}`),
    );
    app.replaceChildren(intro, planned);
    return;
  }

  const content = [];
  for (const block of lesson.teaching || []) {
    const section = element("section", "content-block");
    add(section, element("h3", "", block.title), element("p", "", block.body));
    if (block.code) add(section, codeBlock(block.code));
    content.push(section);
  }

  const connection = element("aside", "callout", `Backend connection: ${lesson.backend_connection}`);
  const exercisesHeading = headingBlock("Exercises", "Attempt before asking for a full solution");
  const canSubmit = ["current", "revalidation"].includes(status);
  const exercises = lesson.exercises.map((exercise) => renderExercise(exercise, lesson, canSubmit));
  const gate = card("flat");
  add(gate, element("h3", "", "Mastery gate"), list(lesson.mastery_gate));
  const items = [intro, ...content, connection, exercisesHeading, ...exercises, renderPracticeBank(practice), gate, renderRubric(curriculum)];
  if (canSubmit) items.push(submissionForm(lesson));
  if (status === "complete") {
    const fresh = card("flat", "next-action");
    add(
      fresh,
      element("h2", "", "Generate fresh practice"),
      element("p", "muted", "A new six-category maintenance set reinforces this completed lesson without consuming lesson quota or unlocking new material."),
      buttonLink("Open the practice gym", "#practice"),
    );
    items.push(fresh);
  }
  app.replaceChildren(...items);
}

function practiceSessionCard(session) {
  const wrapper = card("flat", "maintenance-session");
  const header = element("div", "maintenance-header");
  const copy = element("div");
  add(
    copy,
    element("p", "eyebrow", `${session.lesson_id} · round ${session.sequence}`),
    element("h2", "", `${session.total_questions} fresh questions`),
    element("p", "muted", `Created ${session.created_at} · mastery epoch ${session.mastery_epoch}`),
  );
  add(header, copy, pill(session.status.replaceAll("_", " "), session.status));
  add(wrapper, header);

  const canSubmit = ["open", "needs_evidence"].includes(session.status);
  const form = canSubmit ? element("form", "form-grid maintenance-form") : null;
  for (const category of session.categories) {
    const section = element("section", "maintenance-category");
    add(section, element("h3", "", category.title), element("p", "muted", category.description));
    for (const question of category.questions) {
      const label = element("label", "maintenance-question");
      add(label, element("code", "practice-id", question.id), element("span", "practice-prompt", question.prompt));
      if (canSubmit) {
        const answer = element("textarea");
        answer.dataset.questionId = question.id;
        answer.required = true;
        answer.placeholder = "Answer, code excerpt, diagnosis, or evidence for this question";
        add(label, answer);
      }
      add(section, label);
    }
    add(form || wrapper, section);
  }

  if (form) {
    const pathLabel = element("label", "", "Related exercise path (optional)");
    const pathInput = element("input");
    pathInput.name = "path";
    pathInput.placeholder = "exercises/completed-lesson-practice";
    add(pathLabel, pathInput);
    const checksLabel = element("label", "", "Command results");
    const checks = element("textarea");
    checks.name = "command_results";
    checks.required = true;
    checks.placeholder = "List every command run and its result, or explain why this set required no command.";
    add(checksLabel, checks);
    const explanationLabel = element("label", "", "Overall reasoning and help used");
    const explanation = element("textarea");
    explanation.name = "explanation";
    explanation.required = true;
    explanation.placeholder = "Summarize your approach, uncertainty, and any hints or references used.";
    add(explanationLabel, explanation);
    const submit = element("button", "button", "Submit maintenance practice");
    submit.type = "submit";
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      submit.disabled = true;
      submit.textContent = "Recording…";
      const formData = new FormData(form);
      const answers = Object.fromEntries(
        Array.from(form.querySelectorAll("textarea[data-question-id]"), (textarea) => [
          textarea.dataset.questionId,
          textarea.value,
        ]),
      );
      try {
        await api("/api/submissions", {
          method: "POST",
          body: JSON.stringify({
            kind: "maintenance",
            practice_session_id: session.id,
            lesson_id: session.lesson_id,
            path: formData.get("path"),
            command_results: formData.get("command_results"),
            explanation: formData.get("explanation"),
            answers,
          }),
        });
        invalidate("/api/dashboard");
        toast("Practice submitted. Tell Codex it is ready for retention evaluation.");
        await renderPracticeGym();
      } catch (error) {
        toast(error.message);
      } finally {
        submit.disabled = false;
        submit.textContent = "Submit maintenance practice";
      }
    });
    add(form, pathLabel, checksLabel, explanationLabel, submit);
    add(wrapper, form);
  } else if (session.status === "pending") {
    add(wrapper, element("p", "callout", "This set is awaiting trainer evaluation."));
  } else if (session.status === "retention_failure") {
    add(wrapper, element("p", "callout", "A graded retention failure returned this lesson and later completed lessons to ordered revalidation."));
  }
  return wrapper;
}

function practiceHistoryPanel(payload) {
  const panel = element("section", "practice-history-panel");
  const history = element("div", "practice-history-list");
  for (const session of payload.sessions) add(history, practiceSessionCard(session));
  add(
    panel,
    headingBlock("Practice history", payload.sessions.length ? "Prompt snapshots stay fixed for reliable evaluation" : "No completed rounds yet"),
    history,
  );
  if (!payload.has_more_sessions) return panel;

  let nextOffset = payload.history_offset + payload.sessions.length;
  const loadMore = element("button", "button secondary", "Load older rounds");
  loadMore.type = "button";
  loadMore.addEventListener("click", async () => {
    loadMore.disabled = true;
    try {
      const page = await api(`/api/maintenance-practice?offset=${nextOffset}&limit=${payload.history_limit}`);
      for (const session of page.sessions) add(history, practiceSessionCard(session));
      nextOffset += page.sessions.length;
      if (!page.has_more_sessions) loadMore.remove();
    } catch (error) {
      toast(error.message);
    } finally {
      loadMore.disabled = false;
    }
  });
  add(panel, loadMore);
  return panel;
}

async function renderPracticeGym() {
  const payload = await api("/api/maintenance-practice");
  const activeSessions = (payload.active_sessions || []).map(practiceSessionCard);
  setHeader("Unlimited retention work", "Practice gym");
  const intro = card("flat", "practice-intro");
  add(
    intro,
    element("h2", "", "Fresh practice without skipping ahead"),
    element("p", "muted", "Generate new exercises from any currently completed lesson. Practice never consumes the two-per-day or five-per-week completion quota, never unlocks a lesson, and never substitutes for required mastery questions. A genuine graded retention failure triggers the normal consistency rollback."),
  );

  if (!payload.eligible_lessons.length) {
    app.replaceChildren(
      intro,
      renderEmpty("The gym opens after your first lesson pass", "Complete L00 with evaluated evidence. Fresh practice will then remain available at any pace."),
      headingBlock("Active rounds", activeSessions.length ? "Every actionable round remains visible" : "No active rounds"),
      ...activeSessions,
      practiceHistoryPanel(payload),
    );
    return;
  }

  const availableLessons = payload.eligible_lessons.filter((lesson) => !lesson.has_active_session);
  const generator = card("flat", "maintenance-generator");
  add(generator, element("h2", "", "Start a fresh round"));
  const form = element("form", "maintenance-controls");
  const lessonLabel = element("label", "", "Completed lesson");
  const lessonSelect = element("select");
  lessonSelect.name = "lesson_id";
  for (const lesson of availableLessons) {
    const option = element("option", "", `${lesson.id} · ${lesson.title}`);
    option.value = lesson.id;
    add(lessonSelect, option);
  }
  add(lessonLabel, lessonSelect);
  const sizeLabel = element("label", "", "Questions in each category");
  const sizeSelect = element("select");
  sizeSelect.name = "questions_per_category";
  for (const size of [1, 2, 4]) {
    const option = element("option", "", `${size} each · ${size * 6} total`);
    option.value = String(size);
    add(sizeSelect, option);
  }
  add(sizeLabel, sizeSelect);
  const generate = element("button", "button", "Generate fresh practice");
  generate.type = "submit";
  generate.disabled = availableLessons.length === 0;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    generate.disabled = true;
    try {
      const formData = new FormData(form);
      await api("/api/maintenance-practice", {
        method: "POST",
        body: JSON.stringify({
          lesson_id: formData.get("lesson_id"),
          questions_per_category: Number(formData.get("questions_per_category")),
        }),
      });
      toast("A fresh six-category practice round is ready.");
      await renderPracticeGym();
    } catch (error) {
      toast(error.message);
    } finally {
      generate.disabled = false;
    }
  });
  add(form, lessonLabel, sizeLabel, generate);
  add(generator, form);
  if (!availableLessons.length) {
    add(generator, element("p", "muted", "Finish or receive evaluation for the active round before generating another round for that lesson."));
  }
  app.replaceChildren(
    intro,
    generator,
    headingBlock("Active rounds", activeSessions.length ? "Every actionable round remains visible" : "No active rounds"),
    ...activeSessions,
    practiceHistoryPanel(payload),
  );
}

async function renderReviews() {
  const reviews = await api("/api/reviews");
  const now = new Date();
  const today = [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0"),
  ].join("-");
  const due = reviews.filter((item) => item.active && item.due_on <= today);
  const upcoming = reviews.filter((item) => item.active && item.due_on > today);
  setHeader("Spaced repetition", "Reviews");
  reviewBadge.hidden = due.length === 0;
  reviewBadge.textContent = due.length;

  const intro = card("flat");
  add(
    intro,
    element("h2", "", "Recall before rereading"),
    element("p", "muted", "Answer from memory, reveal the expected points, then rate the result honestly. Again resets to one day; Hard repeats the current interval; Good advances one interval; Easy advances two."),
  );
  if (!due.length) {
    const detail = upcoming.length
      ? `${upcoming.length} item${upcoming.length === 1 ? " is" : "s are"} scheduled for a future date.`
      : "Your first successful exercise will seed practical recall prompts here.";
    app.replaceChildren(intro, renderEmpty("Nothing due today", detail));
    return;
  }

  const cards = due.map((review) => {
    const wrapper = card("review-card");
    add(
      wrapper,
      element("p", "eyebrow", `${review.concept_name} · stage ${review.stage + 1}`),
      element("h2", "", review.prompt),
    );
    const response = element("textarea");
    response.placeholder = "Answer from memory before checking…";
    const check = element("button", "button", "Check answer");
    check.type = "button";
    check.addEventListener("click", async () => {
      if (!response.value.trim()) {
        toast("Write an answer before revealing the expected points.");
        return;
      }
      check.disabled = true;
      try {
        const result = await api("/api/review-attempts", {
          method: "POST",
          body: JSON.stringify({ review_id: review.id, response: response.value }),
        });
        const answer = element("div", "review-answer");
        add(answer, element("strong", "", "Expected points"), list(result.expected_points));
        const instruction = element("p", "muted", "Compare your answer, then rate the quality of your recall:");
        const rating = element("div", "rating-row");
        const labels = {
          again: "Again · incorrect",
          hard: "Hard · hesitant",
          good: "Good · correct",
          easy: "Easy · immediate",
        };
        for (const [value, label] of Object.entries(labels)) {
          const ratingButton = element("button", "", label);
          ratingButton.type = "button";
          ratingButton.addEventListener("click", async () => {
            try {
              const scheduled = await api(`/api/review-attempts/${result.attempt_id}/rate`, {
                method: "POST",
                body: JSON.stringify({ rating: value }),
              });
              invalidate("/api/dashboard", "/api/state");
              if (scheduled.rollback) {
                toast(`Incorrect recall: returning to ${scheduled.rollback.source_lesson_id} for revalidation.`);
                window.location.hash = `lesson/${scheduled.rollback.source_lesson_id}`;
                return;
              }
              toast(`Next review: ${formatDate(scheduled.due_on)}`);
              await renderReviews();
            } catch (error) {
              toast(error.message);
            }
          });
          add(rating, ratingButton);
        }
        response.disabled = true;
        check.remove();
        add(wrapper, answer, instruction, rating);
      } catch (error) {
        check.disabled = false;
        toast(error.message);
      }
    });
    add(wrapper, response, element("div", "button-row", null));
    wrapper.querySelector(".button-row").append(check);
    return wrapper;
  });
  app.replaceChildren(intro, ...cards);
}

async function renderProgress() {
  const [dashboard, curriculum] = await Promise.all([
    api("/api/dashboard"),
    cached("/api/curriculum"),
  ]);
  const state = dashboard.state;
  setHeader("Mastery evidence", "Progress");
  const progress = scorePercent(state, curriculum);
  const summary = element("div", "grid three");
  const values = [
    ["Current phase", state.current_phase_id, curriculum.phases.find((p) => p.id === state.current_phase_id)?.title],
    ["Lessons mastered", String(progress.complete), `of ${progress.total} planned`],
    ["Current lesson", state.current_lesson_id, state.current_status],
  ];
  for (const [label, value, detail] of values) {
    const metric = card("metric", "flat");
    add(metric, element("span", "metric-label", label), element("strong", "metric-value", value), element("span", "metric-detail", detail));
    add(summary, metric);
  }

  const mastery = card("flat");
  add(mastery, element("h2", "", "Concept mastery"));
  for (const concept of state.concept_mastery) {
    const row = element("div", "mastery-row");
    const detail = element("div");
    add(
      detail,
      element("div", "mastery-name", concept.name),
      element("div", "mastery-evidence", concept.evidence.length ? concept.evidence.join(" · ") : "No graded evidence yet"),
    );
    add(row, detail, pill(concept.level, concept.level), element("span", "muted", concept.last_demonstrated_on ? formatDate(concept.last_demonstrated_on) : "Not yet"));
    add(mastery, row);
  }

  const history = card("flat");
  add(history, element("h2", "", "Session history"));
  const timeline = element("ul", "timeline");
  for (const entry of [...state.session_log].reverse()) {
    const item = element("li");
    add(
      item,
      element("time", "", formatDate(entry.date)),
      element("div", "mastery-name", entry.activity),
      element("div", "muted", `${entry.result} · ${entry.follow_up}`),
    );
    add(timeline, item);
  }
  add(history, timeline);
  app.replaceChildren(summary, renderHeatmap(dashboard.activity), mastery, history);
}

function renderEvaluation(evaluation) {
  const wrapper = card("evaluation");
  const status = evaluation.applied_outcome || evaluation.outcome || evaluation.status || "evaluated";
  const sourceId = evaluation.exercise_id || evaluation.practice_session_id || "trainer evidence";
  add(
    wrapper,
    element("p", "eyebrow", `${evaluation.lesson_id} · ${sourceId}`),
    element("h2", "", evaluation.title || (evaluation.kind === "maintenance" ? "Retention evaluation" : "Trainer evaluation")),
    pill(status, status === "pass" ? "complete" : "developing"),
  );
  if (evaluation.summary) add(wrapper, element("p", "", evaluation.summary));
  if (evaluation.correct_practice_question_ids?.length) {
    add(wrapper, element("p", "muted", `${evaluation.correct_practice_question_ids.length} practice questions credited as correct in this evaluation.`));
  }
  if (evaluation.scores) {
    const grid = element("div", "score-grid");
    for (const [name, score] of Object.entries(evaluation.scores)) {
      const item = element("div", "score");
      add(item, element("strong", "", `${score}/4`), element("span", "", name.replaceAll("_", " ")));
      add(grid, item);
    }
    add(wrapper, grid);
  }
  if (evaluation.strengths?.length) add(wrapper, element("h3", "", "What is secure"), list(evaluation.strengths));
  if (evaluation.corrections?.length) add(wrapper, element("h3", "", "Corrections and growth"), list(evaluation.corrections));
  if (evaluation.evidence?.length) add(wrapper, element("h3", "", "Evidence"), list(evaluation.evidence));
  if (evaluation.next_action) {
    const next = element("div", "callout", `Next action: ${evaluation.next_action}`);
    add(wrapper, next);
  }
  if (evaluation.evaluated_at) add(wrapper, element("p", "muted", `Evaluated ${evaluation.evaluated_at}`));
  return wrapper;
}

async function renderEvaluations() {
  const workflow = await api("/api/evaluation-workflow");
  const { submissions, evaluations } = workflow;
  setHeader("Trainer feedback", "Evaluations");
  const pending = submissions.filter((submission) => submission.status === "pending");
  const intro = card("flat");
  add(
    intro,
    element("h2", "", "Evidence, not just completion"),
    element("p", "muted", "Each evaluation separates correctness, mental model, idiomatic Rust, tool workflow, and independent reasoning. Passing work seeds future recall prompts."),
  );
  if (pending.length) {
    const pendingCard = card("flat", "next-action");
    add(pendingCard, element("h3", "", `${pending.length} submission${pending.length === 1 ? " is" : "s are"} awaiting evaluation`));
    for (const submission of pending) {
      const questionCount = submission.practice_question_ids?.length || 0;
      add(pendingCard, element("p", "", `${submission.exercise_id} · ${questionCount} practice questions · ${submission.path} · submitted ${submission.submitted_at}`));
    }
    add(pendingCard, element("p", "muted", "Tell Codex: “Review my pending dojo submission.”"));
    if (!evaluations.length) {
      app.replaceChildren(intro, pendingCard);
      return;
    }
    app.replaceChildren(intro, pendingCard, ...[...evaluations].reverse().map(renderEvaluation));
    return;
  }
  if (!evaluations.length) {
    app.replaceChildren(intro, renderEmpty("No evaluations yet", "Complete and submit the current lesson. Detailed feedback will appear here after Codex reviews the actual code and explanations."));
    return;
  }
  app.replaceChildren(intro, ...[...evaluations].reverse().map(renderEvaluation));
}

async function renderCapstone() {
  const capstone = await cached("/api/capstone");
  setHeader("Destination", "Capstone architecture");
  const hero = card("hero");
  const copy = element("div");
  add(copy, element("p", "eyebrow", "Long-term project"), element("h2", "", capstone.title), element("p", "", capstone.purpose));
  add(hero, copy, element("div", "hero-number", "ML"));

  const principles = card("flat");
  add(principles, element("h2", "", "Engineering principles"), list(capstone.principles));
  const apiContract = card("flat");
  const prediction = capstone.initial_api_contract.prediction_endpoint;
  add(
    apiContract,
    element("h2", "", "Initial API contract"),
    element("p", "", `${prediction.method} ${prediction.path}`),
    codeBlock(JSON.stringify({ request: prediction.request_example, response: prediction.success_example }, null, 2)),
    element("h3", "", "Operational endpoints"),
    list(capstone.initial_api_contract.operational_endpoints, false, "check-list"),
  );
  const top = element("div", "grid two");
  add(top, principles, apiContract);

  const architecture = element("div", "architecture");
  for (const subsystem of capstone.subsystems) {
    const item = card("flat", "subsystem");
    const detail = element("div");
    add(detail, element("h3", "", subsystem.name), element("p", "", subsystem.deliverables.join(" · ")));
    add(item, element("div", "subsystem-id", subsystem.id), detail, pill(subsystem.built_during, "locked"));
    add(architecture, item);
  }
  const decisions = card("flat");
  add(decisions, element("h2", "", "Decisions intentionally deferred"));
  for (const decision of capstone.deferred_decisions) {
    add(decisions, element("h3", "", `${decision.decision} · ${decision.decide_by}`), element("p", "muted", decision.inputs));
  }
  app.replaceChildren(hero, top, headingBlock("Subsystem path", "Each output becomes an input to the next stage"), architecture, decisions);
}

async function renderRoute() {
  const raw = window.location.hash.slice(1) || "dashboard";
  const [route, parameter] = raw.split("/");
  document.querySelectorAll(".nav a").forEach((link) => {
    link.classList.toggle("active", link.dataset.route === route);
  });
  app.replaceChildren(element("p", "muted", "Loading…"));
  try {
    if (route === "dashboard") await renderDashboard();
    else if (route === "curriculum") await renderCurriculum();
    else if (route === "lesson" && parameter) await renderLesson(parameter);
    else if (route === "reviews") await renderReviews();
    else if (route === "practice") await renderPracticeGym();
    else if (route === "progress") await renderProgress();
    else if (route === "evaluations") await renderEvaluations();
    else if (route === "capstone") await renderCapstone();
    else {
      window.location.hash = "dashboard";
      return;
    }
    app.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "auto" });
  } catch (error) {
    setHeader("Problem", "The dojo could not load this page");
    const errorCard = card("error-card");
    add(errorCard, element("h2", "", "Something went wrong"), element("p", "", error.message));
    app.replaceChildren(errorCard);
  }
}

document.querySelector("#today").textContent = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
}).format(new Date());

window.addEventListener("hashchange", renderRoute);
renderRoute();
