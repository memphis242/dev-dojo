(() => {
  "use strict";

  /* ------------------------------------------------------------------ *
   * Static chrome handles                                              *
   * ------------------------------------------------------------------ */

  const app = document.querySelector("#app");
  const pageEyebrow = document.querySelector("#page-eyebrow");
  const pageTitle = document.querySelector("#page-title");
  const brandLink = document.querySelector("#brand-link");
  const brandMark = document.querySelector("#brand-mark");
  const brandTitle = document.querySelector("#brand-title");
  const brandSubtitle = document.querySelector("#brand-subtitle");
  const continueButton = document.querySelector("#continue-button");
  const reviewBadge = document.querySelector("#review-badge");
  const todayChip = document.querySelector("#today");
  const toastElement = document.querySelector("#toast");

  const RATINGS = [
    ["again", "Again - incorrect"],
    ["hard", "Hard - hesitant"],
    ["good", "Good - correct"],
    ["easy", "Easy - immediate"],
  ];

  let toastTimer = null;

  /* ------------------------------------------------------------------ *
   * Generic DOM helpers. Every node is built from createElement and     *
   * textContent so no markup is ever parsed from a string.              *
   * ------------------------------------------------------------------ */

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function add(parent, ...children) {
    for (const child of children.flat(Infinity)) {
      if (child === null || child === undefined || child === false || child === "") continue;
      parent.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return parent;
  }

  function card(...classes) {
    return element("section", ["card", ...classes].filter(Boolean).join(" "));
  }

  function pill(text, variant) {
    return element("span", `pill ${variant || "locked"}`, text);
  }

  function list(items, ordered = false, className = "") {
    const node = element(ordered ? "ol" : "ul", className);
    for (const item of items || []) add(node, element("li", "", item));
    return node;
  }

  function codeList(items) {
    const node = element("ul", "check-list");
    for (const item of items || []) {
      const entry = element("li");
      add(entry, element("code", "", item));
      add(node, entry);
    }
    return node;
  }

  function codeBlock(text) {
    const pre = element("pre");
    add(pre, element("code", "", text));
    return pre;
  }

  function buttonLink(label, href, secondary = false) {
    const link = element("a", `button${secondary ? " secondary" : ""}`, label);
    link.href = href;
    return link;
  }

  function buttonRow(...actions) {
    return add(element("div", "button-row"), actions);
  }

  function headingBlock(title, detail) {
    const wrapper = element("div", "section-heading");
    add(wrapper, element("h2", "", title));
    if (detail) add(wrapper, element("p", "", detail));
    return wrapper;
  }

  function field(labelText, hint, control) {
    const label = element("label", "", labelText);
    if (hint) add(label, element("small", "", hint));
    add(label, control);
    return label;
  }

  function select(name, options, { required = false } = {}) {
    const node = element("select");
    node.name = name;
    node.required = required;
    for (const [value, text] of options) {
      const option = element("option", "", text);
      option.value = String(value);
      add(node, option);
    }
    return node;
  }

  function textarea(name, placeholder, { required = false } = {}) {
    const node = element("textarea");
    node.name = name;
    node.required = required;
    if (placeholder) node.placeholder = placeholder;
    return node;
  }

  function textInput(name, placeholder, { required = false } = {}) {
    const node = element("input");
    node.type = "text";
    node.name = name;
    node.required = required;
    if (placeholder) node.placeholder = placeholder;
    return node;
  }

  function metricCard(label, value, detail, extra) {
    const wrapper = card("metric", "flat");
    add(
      wrapper,
      element("span", "metric-label", label),
      element("strong", "metric-value", value),
      detail ? element("span", "metric-detail", detail) : null,
      extra || null,
    );
    return wrapper;
  }

  function progressTrack(percent, label) {
    const track = element("div", "progress-track");
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", "100");
    track.setAttribute("aria-valuenow", String(percent));
    track.setAttribute("aria-label", label);
    const fill = element("div", "progress-fill");
    fill.style.width = `${Math.max(percent, 1)}%`;
    add(track, fill);
    return track;
  }

  function emptyCard(title, detail, actions = []) {
    const wrapper = card("flat", "empty");
    add(wrapper, element("div", "empty-mark", "✓"), element("h2", "", title), element("p", "", detail));
    if (actions.length) add(wrapper, buttonRow(actions));
    return wrapper;
  }

  function noticeCard(eyebrow, title, message, actions = []) {
    const wrapper = card("flat", "next-action");
    add(wrapper, element("p", "eyebrow", eyebrow), element("h2", "", title), element("p", "", message));
    if (actions.length) add(wrapper, buttonRow(actions));
    return wrapper;
  }

  function callout(text) {
    return element("aside", "callout", text);
  }

  function setHeader(eyebrow, title) {
    pageEyebrow.textContent = eyebrow;
    pageTitle.textContent = title;
  }

  function toast(message) {
    window.clearTimeout(toastTimer);
    toastElement.textContent = message;
    toastElement.classList.add("visible");
    toastTimer = window.setTimeout(() => toastElement.classList.remove("visible"), 4000);
  }

  /* ------------------------------------------------------------------ *
   * Formatting                                                          *
   * ------------------------------------------------------------------ */

  function humanize(value) {
    if (typeof value !== "string" || !value.trim()) return "";
    const spaced = value.replace(/[_-]+/g, " ").trim();
    return spaced.charAt(0).toUpperCase() + spaced.slice(1);
  }

  function formatDate(value, fallback = "unscheduled") {
    if (typeof value !== "string" || !value.trim()) return fallback;
    const parsed = new Date(`${value.slice(0, 10)}T12:00:00`);
    if (Number.isNaN(parsed.getTime())) return value;
    return new Intl.DateTimeFormat(undefined, { year: "numeric", month: "short", day: "numeric" }).format(parsed);
  }

  function formatMoment(value, fallback = "time unavailable") {
    if (typeof value !== "string" || !value.trim()) return fallback;
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return formatDate(value, fallback);
    return new Intl.DateTimeFormat(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    }).format(parsed);
  }

  function plural(count, singular, many) {
    return `${count} ${count === 1 ? singular : many}`;
  }

  /* ------------------------------------------------------------------ *
   * API access. The deployment platform exposes one bootstrap document   *
   * plus three focused endpoints, so the model is fetched once per       *
   * navigation and invalidated after every successful mutation.          *
   * ------------------------------------------------------------------ */

  async function api(path, options = {}) {
    const response = await fetch("." + path, {
      cache: "no-store",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    let payload = {};
    try {
      payload = await response.json();
    } catch {
      payload = {};
    }
    if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`);
    return payload;
  }

  let modelPromise = null;
  const practiceCache = new Map();

  function loadModel() {
    if (!modelPromise) {
      modelPromise = api("/api/bootstrap").catch((error) => {
        modelPromise = null;
        throw error;
      });
    }
    return modelPromise;
  }

  function loadPractice(lessonId) {
    if (!practiceCache.has(lessonId)) {
      const pending = api(`/api/practice/${encodeURIComponent(lessonId)}`).catch((error) => {
        practiceCache.delete(lessonId);
        throw error;
      });
      practiceCache.set(lessonId, pending);
    }
    return practiceCache.get(lessonId);
  }

  function invalidate() {
    modelPromise = null;
    practiceCache.clear();
  }

  async function refresh() {
    invalidate();
    await renderRoute();
  }

  /* ------------------------------------------------------------------ *
   * Curriculum and state helpers                                        *
   * ------------------------------------------------------------------ */

  function phases(curriculum) {
    return (curriculum && curriculum.phases) || [];
  }

  function allLessons(curriculum) {
    return phases(curriculum).map((phase) => phase.lessons || []).flat(Infinity);
  }

  function findLesson(curriculum, lessonId) {
    if (!lessonId) return null;
    return allLessons(curriculum).find((lesson) => lesson.id === lessonId) || null;
  }

  function phaseOfLesson(curriculum, lessonId) {
    return phases(curriculum).find((phase) => (phase.lessons || []).some((lesson) => lesson.id === lessonId)) || null;
  }

  function phaseById(curriculum, phaseId) {
    return phases(curriculum).find((phase) => phase.id === phaseId) || null;
  }

  function progressOf(state, lessonId) {
    const records = (state && state.lesson_progress) || {};
    return Object.prototype.hasOwnProperty.call(records, lessonId) ? records[lessonId] : null;
  }

  /**
   * Map the platform progress vocabulary onto the shared pill vocabulary.
   * Platform statuses are locked, available, content_preparation_required,
   * complete, revalidation_required and revalidation_preparation_required.
   */
  function lessonStatus(lesson, state) {
    const recorded = progressOf(state, lesson.id);
    const status = recorded && recorded.status;
    const isCurrent = lesson.id === state.current_lesson_id;
    if (isCurrent && status === "revalidation_required") return "revalidation";
    if (isCurrent && status === "revalidation_preparation_required") return "revalidation-preparation";
    if (isCurrent && status === "content_preparation_required") return "preparation";
    if (status === "complete") return "complete";
    if (isCurrent) return "current";
    if (status === "revalidation_required") return "queued";
    if (status === "revalidation_preparation_required") return "queued";
    const prerequisitesComplete = (lesson.prerequisites || []).every((id) => {
      const prerequisite = progressOf(state, id);
      return Boolean(prerequisite) && prerequisite.status === "complete";
    });
    return prerequisitesComplete ? "available" : "locked";
  }

  function statusLabel(status) {
    const labels = {
      complete: "Complete",
      current: "Current",
      available: "Available",
      revalidation: "Revalidate",
      preparation: "Trainer preparation",
      "revalidation-preparation": "Refresh before revalidation",
      queued: "Revalidation queued",
      locked: "Planned",
    };
    return Object.prototype.hasOwnProperty.call(labels, status) ? labels[status] : humanize(status);
  }

  function sessionVariant(status) {
    return status === "open" ? "available" : status || "locked";
  }

  function completionSummary(state, curriculum) {
    const lessons = allLessons(curriculum);
    const complete = lessons.filter((lesson) => {
      const record = progressOf(state, lesson.id);
      return Boolean(record) && record.status === "complete";
    }).length;
    const total = lessons.length;
    return { complete, total, percent: total ? Math.round((complete / total) * 100) : 0 };
  }

  function phaseCompletion(phase, state) {
    const lessons = phase.lessons || [];
    const complete = lessons.filter((lesson) => {
      const record = progressOf(state, lesson.id);
      return Boolean(record) && record.status === "complete";
    }).length;
    return { complete, total: lessons.length, percent: lessons.length ? Math.round((complete / lessons.length) * 100) : 0 };
  }

  function pendingSubmissions(model) {
    return (model.submissions || []).filter((item) => item.status === "pending");
  }

  /**
   * Practice questions credited correct by a trainer inside the lesson's
   * current mastery epoch. A completed lesson opens a new epoch, so prior
   * credit deliberately stops counting toward the next attempt.
   */
  function creditedQuestionIds(model, lesson) {
    const record = progressOf(model.state || {}, lesson.id) || {};
    const current = record.mastery_epoch || 0;
    // Completion opens the next epoch, so a mastered lesson proves its
    // evidence in the epoch immediately before the current one.
    const epoch = record.status === "complete" ? Math.max(current - 1, 0) : current;
    const credited = new Set();
    for (const item of model.evaluations || []) {
      if (item.lesson_id !== lesson.id) continue;
      if ((item.mastery_epoch || 0) !== epoch) continue;
      for (const id of item.correct_practice_question_ids || []) credited.add(id);
    }
    return credited;
  }

  function lessonHref(lessonId) {
    return lessonId ? `#lesson/${encodeURIComponent(lessonId)}` : "#lesson";
  }

  /* ------------------------------------------------------------------ *
   * Shared view blocks                                                  *
   * ------------------------------------------------------------------ */

  function renderHeatmap(activity, title, detail) {
    const summaryData = activity || {};
    const days = summaryData.days || [];
    const wrapper = card("flat", "heatmap-card");

    const header = element("div", "heatmap-header");
    const copy = element("div");
    add(copy, element("h2", "", title), element("p", "muted", detail));
    const summary = element("div", "heatmap-summary");
    add(
      summary,
      element("strong", "", plural(summaryData.total_events || 0, "event", "events")),
      element(
        "span",
        "",
        `${plural(summaryData.active_days || 0, "active day", "active days")} | ${plural(summaryData.current_streak || 0, "day streak", "day streak")}`,
      ),
    );
    add(header, copy, summary);

    const body = element("div", "heatmap-body");
    const weekdays = element("div", "heatmap-weekdays");
    for (const label of ["", "Mon", "", "Wed", "", "Fri", ""]) add(weekdays, element("span", "", label));
    const scroll = element("div", "heatmap-scroll");
    const grid = element("div", "heatmap-grid");
    grid.setAttribute("role", "img");
    grid.setAttribute(
      "aria-label",
      days.length
        ? `Recorded dojo activity for each day from ${formatDate(days[0].date)} to ${formatDate(days[days.length - 1].date)}: ${plural(summaryData.total_events || 0, "event", "events")} across ${plural(summaryData.active_days || 0, "day", "days")}.`
        : "No recorded dojo activity yet.",
    );
    for (const day of days) {
      const cell = element("span", `heat-cell level-${day.level || 0}`);
      cell.title = `${formatDate(day.date)}: ${plural(day.count || 0, "recorded event", "recorded events")}`;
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

  function blockingNotices(model) {
    const state = model.state || {};
    const pacing = model.pacing || {};
    const notices = [];
    const status = state.current_status;

    if (status === "content_preparation_required" || status === "revalidation_preparation_required") {
      notices.push(
        noticeCard(
          "Blocked",
          "Trainer preparation is required",
          "Concrete practice fixtures stay hidden until the trainer records a current preparation context for this lesson. The teaching material and exercises remain readable while that content is prepared.",
          [buttonLink("Open the current lesson", lessonHref(state.current_lesson_id), true)],
        ),
      );
    }

    if (pacing.can_complete_lesson === false) {
      const reasons = (pacing.blocked_by || []).map(humanize).filter(Boolean).join(", ");
      notices.push(
        noticeCard(
          "Pacing",
          "Lesson completion is pacing-blocked",
          `${pacing.daily_used || 0} of ${pacing.daily_limit || 0} completions today and ${pacing.weekly_used || 0} of ${pacing.weekly_limit || 0} this ISO week.${reasons ? ` Blocked by ${reasons}.` : ""} Reviews, corrections and fresh maintenance practice remain open.`,
          [buttonLink("Open the practice gym", "#maintenance", true)],
        ),
      );
    }

    if (status === "revalidation_required") {
      notices.push(
        noticeCard(
          "Retention",
          "Ordered revalidation is required",
          "A graded retention failure returned this lesson and every later completed lesson to revalidation. Rebuild the evidence in curriculum order before new material opens.",
          [buttonLink("Open the current lesson", lessonHref(state.current_lesson_id), true)],
        ),
      );
    }

    return notices;
  }

  function phaseBlock(phase, state, { withLessons = true } = {}) {
    const wrapper = card("phase");
    const header = element("div", "phase-header");
    const copy = element("div");
    add(copy, element("h2", "", phase.title), element("p", "", phase.outcome));
    add(header, element("div", "phase-id", phase.id), copy);
    add(wrapper, header, element("div", "gate", `Phase gate: ${phase.gate}`));
    if (!withLessons) return wrapper;

    const lessonList = element("div", "lesson-list");
    for (const lesson of phase.lessons || []) {
      const status = lessonStatus(lesson, state);
      const row = element("a", "lesson-row");
      row.href = lessonHref(lesson.id);
      const detail = element("div");
      const exercises = (lesson.exercises || []).length;
      add(
        detail,
        element("div", "lesson-title", lesson.title),
        element(
          "div",
          "lesson-meta",
          `${lesson.duration || "duration unrecorded"} | ${plural(exercises, "exercise", "exercises")} | ${lesson.practice_intensity === "high" ? "high-intensity" : "standard"} practice`,
        ),
      );
      add(row, element("span", "lesson-code", lesson.id), detail, pill(statusLabel(status), status));
      add(lessonList, row);
    }
    add(wrapper, lessonList);
    return wrapper;
  }

  function rubricCard(curriculum) {
    const grading = (curriculum && curriculum.grading) || {};
    const wrapper = card("flat");
    add(wrapper, element("h3", "", "How this is evaluated"));
    const grid = element("div", "rubric-grid");
    for (const dimension of grading.dimensions || []) {
      const item = element("div", "rubric-item");
      add(item, element("strong", "", humanize(dimension.name || dimension.id)), element("span", "", "0 to 4 points"));
      add(grid, item);
    }
    add(
      wrapper,
      grid,
      element(
        "p",
        "muted",
        `A trainer scores every dimension from the recorded artifacts and explanation. ${grading.pass_percent || 70} percent is the pass threshold, and every required check must also pass.`,
      ),
    );
    return wrapper;
  }

  /* ------------------------------------------------------------------ *
   * Practice bank                                                       *
   * ------------------------------------------------------------------ */

  function practiceQuestionRow(question, credited, answerable) {
    if (credited || !answerable) {
      const row = element("label", `practice-question${credited ? " mastered" : ""}`);
      const box = element("input");
      box.type = "checkbox";
      box.checked = Boolean(credited);
      box.disabled = true;
      const content = element("span");
      add(content, element("code", "practice-id", question.id), element("span", "practice-prompt", question.prompt));
      add(row, box, content);
      return row;
    }
    const row = element("label", "maintenance-question");
    add(row, element("code", "practice-id", question.id), element("span", "practice-prompt", question.prompt));
    const answer = element("textarea");
    answer.dataset.practiceQuestion = question.id;
    answer.placeholder = "Evidence, command output, diagnosis, or explanation for this question";
    add(row, answer);
    return row;
  }

  function renderPracticeBank(practice, credited, answerable) {
    const wrapper = element("section", "practice-bank");
    const categories = practice.categories || [];
    const questions = categories.map((category) => category.questions || []).flat(Infinity);
    const total = practice.total_questions || questions.length;
    const creditedTotal = questions.filter((question) => credited.has(question.id)).length;

    const intro = card("flat", "practice-intro");
    add(
      intro,
      element("p", "eyebrow", practice.intensity === "high" ? "High-intensity topic" : "Standard practice"),
      element("h2", "", `${plural(total, "deliberate-practice question", "deliberate-practice questions")}`),
      element(
        "p",
        "muted",
        `${creditedTotal} of ${total} credited correct in the current mastery epoch. ${practice.required_per_category || 0} are required in every category. ${answerable ? "Answer them in manageable batches; the submission below records exactly the questions you answered." : "Answers open when this lesson is the assigned lesson."} Every category must be demonstrated before lesson mastery.`,
      ),
    );
    add(wrapper, intro);

    categories.forEach((category, index) => {
      const section = element("details", "practice-category");
      section.open = index === 0;
      const summary = element("summary");
      const summaryCopy = element("span");
      add(
        summaryCopy,
        element("strong", "", category.title || humanize(category.id)),
        element("small", "", category.description || ""),
      );
      const categoryQuestions = category.questions || [];
      const categoryCredited = categoryQuestions.filter((question) => credited.has(question.id)).length;
      const complete = categoryQuestions.length > 0 && categoryCredited === categoryQuestions.length;
      add(
        summary,
        summaryCopy,
        pill(
          `${categoryCredited}/${categoryQuestions.length}`,
          complete ? "complete" : practice.intensity === "high" ? "developing" : "new",
        ),
      );
      add(section, summary);

      const body = element("div", "practice-questions");
      for (const question of categoryQuestions) {
        add(body, practiceQuestionRow(question, credited.has(question.id), answerable));
      }
      add(section, body);
      add(wrapper, section);
    });

    return wrapper;
  }

  /* ------------------------------------------------------------------ *
   * Mastery submission                                                  *
   * ------------------------------------------------------------------ */

  function answeredPracticeFields() {
    return Array.from(document.querySelectorAll("textarea[data-practice-question]")).filter(
      (node) => node.value.trim() !== "",
    );
  }

  function submissionForm(lesson) {
    const wrapper = card("submission-form");
    wrapper.id = "submission-panel";
    add(
      wrapper,
      element("p", "eyebrow", "When your attempt is ready"),
      element("h2", "", "Submit for trainer evaluation"),
      element(
        "p",
        "muted",
        "Each practice question you answered above is recorded with its exact prompt snapshot, so a trainer grades the same wording you saw. Answer at least one question before submitting.",
      ),
    );

    const form = element("form", "form-grid");
    const exerciseSelect = select(
      "exercise_id",
      (lesson.exercises || []).map((exercise) => [exercise.id, `${exercise.id} - ${exercise.title}`]),
      { required: true },
    );
    exerciseSelect.id = "exercise-id";

    const submit = element("button", "button", "Record submission");
    submit.type = "submit";

    add(
      form,
      field("Exercise", "The exercise this attempt demonstrates", exerciseSelect),
      field(
        "Artifact path",
        "Repository-relative path to the artifact this attempt produced",
        textInput("path", `exercises/${String(lesson.id || "lesson").toLowerCase()}-artifact`, { required: true }),
      ),
      field(
        "Command results",
        "Paste output or state which required checks succeeded, and include every failure",
        textarea("command_results", "sh -n exercises/first-lab.sh -> exit 0", { required: true }),
      ),
      field(
        "Explanation",
        "Answer the exercise questions in your own words and name where you needed help",
        textarea("explanation", "Target, hypothesis, evidence, repair, cleanup, and remaining uncertainty", { required: true }),
      ),
      submit,
    );

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const answered = answeredPracticeFields();
      if (!answered.length) {
        toast("Answer at least one practice question before submitting.");
        return;
      }
      const data = new FormData(form);
      submit.disabled = true;
      submit.textContent = "Recording...";
      try {
        await api("/api/submissions", {
          method: "POST",
          body: JSON.stringify({
            lesson_id: lesson.id,
            exercise_id: data.get("exercise_id"),
            practice_question_ids: answered.map((node) => node.dataset.practiceQuestion),
            answers: Object.fromEntries(answered.map((node) => [node.dataset.practiceQuestion, node.value])),
            path: data.get("path"),
            command_results: data.get("command_results"),
            explanation: data.get("explanation"),
          }),
        });
        toast(`Submission recorded with ${plural(answered.length, "answer", "answers")}. Ask the trainer to evaluate it.`);
        await refresh();
      } catch (error) {
        toast(error.message);
        submit.disabled = false;
        submit.textContent = "Record submission";
      }
    });

    add(wrapper, form);
    return wrapper;
  }

  function exerciseCard(exercise, canSubmit) {
    const wrapper = card("exercise");
    add(
      wrapper,
      element("div", "exercise-label", exercise.id),
      element("h3", "", exercise.title),
      element("p", "", exercise.brief),
      element("h4", "", "Steps"),
      list(exercise.steps, true),
      element("h4", "", "Required checks"),
      codeList(exercise.checks),
      element("h4", "", "Explain in your submission"),
      list(exercise.submission_questions),
    );
    if (canSubmit) {
      const prepare = element("button", "button secondary", "Prepare submission");
      prepare.type = "button";
      prepare.addEventListener("click", () => {
        const panel = document.querySelector("#submission-panel");
        const chooser = document.querySelector("#exercise-id");
        if (chooser) chooser.value = exercise.id;
        if (panel) panel.scrollIntoView({ behavior: "smooth" });
      });
      add(wrapper, buttonRow(prepare));
    }
    return wrapper;
  }

  /* ------------------------------------------------------------------ *
   * View: dashboard                                                     *
   * ------------------------------------------------------------------ */

  function currentPill(model) {
    const state = model.state || {};
    if (state.current_status === "curriculum_complete") return pill("Curriculum complete", "complete");
    const lesson = model.current_lesson || findLesson(model.curriculum, state.current_lesson_id);
    if (!lesson) return pill(humanize(state.current_status) || "Unknown", "locked");
    const status = lessonStatus(lesson, state);
    return pill(statusLabel(status), status);
  }

  async function renderDashboard(model) {
    const curriculum = model.curriculum || {};
    const dojo = curriculum.dojo || {};
    const state = model.state || {};
    const pacing = model.pacing || {};
    const lesson = model.current_lesson || findLesson(curriculum, state.current_lesson_id);
    const phase = phaseById(curriculum, state.current_phase_id) || (lesson ? phaseOfLesson(curriculum, lesson.id) : null);
    const summary = completionSummary(state, curriculum);
    setHeader(dojo.short_title || "Deployment training", "Dashboard");

    const hero = card("hero");
    const heroCopy = element("div");
    add(
      heroCopy,
      element("p", "eyebrow", dojo.title || "Deployment dojo"),
      element("h2", "", lesson ? `${lesson.id} - ${lesson.title}` : "No lesson is currently assigned"),
    );
    const heroMeta = element("div", "meta-line");
    add(heroMeta, currentPill(model));
    if (phase) add(heroMeta, element("span", "", `${phase.id} - ${phase.title}`));
    if (lesson && lesson.duration) add(heroMeta, element("span", "", lesson.duration));
    add(heroCopy, heroMeta, element("p", "", state.next_action || "Choose a section to begin."));
    add(
      heroCopy,
      buttonRow(
        buttonLink("Open current lesson", lessonHref(state.current_lesson_id)),
        buttonLink("Practice completed lessons", "#maintenance", true),
        buttonLink("View curriculum", "#curriculum", true),
      ),
    );
    add(hero, heroCopy, element("div", "hero-number", String(lesson ? lesson.id : "").replace(/[^0-9]/g, "")));

    const due = (model.due_reviews || []).length;
    const scheduled = (model.reviews || []).filter((item) => item.active !== false).length - due;
    const metrics = element("div", "grid four");
    add(
      metrics,
      metricCard(
        "Curriculum progress",
        `${summary.percent}%`,
        `${summary.complete} of ${summary.total} lessons mastered`,
        progressTrack(summary.percent, "Curriculum progress"),
      ),
      metricCard(
        "Due reviews",
        String(due),
        due ? "Recall before new material" : `${Math.max(scheduled, 0)} scheduled ahead`,
      ),
      metricCard(
        "Learning pace",
        `${pacing.daily_used || 0}/${pacing.daily_limit || 0}`,
        `${pacing.weekly_used || 0}/${pacing.weekly_limit || 0} lessons this ISO week`,
      ),
      metricCard(
        "Awaiting evaluation",
        String(pendingSubmissions(model).length),
        "Submit in a lesson, then ask the trainer to grade it",
      ),
    );

    const lower = element("div", "grid two");
    const next = card("flat", "next-action");
    add(
      next,
      element("p", "eyebrow", "Next action"),
      element("h2", "", "One clear step"),
      element("p", "", state.next_action || "Open the current lesson and begin."),
    );
    const destination = card("flat");
    add(
      destination,
      element("p", "eyebrow", "Why this matters"),
      element("h2", "", "The long arc"),
      element("p", "", (lesson && lesson.capstone_connection) || (model.capstone || {}).purpose || dojo.description || ""),
      buttonRow(buttonLink("See the capstone architecture", "#capstone", true)),
    );
    add(lower, next, destination);

    const blocks = [hero, metrics, ...blockingNotices(model), lower];
    if (phase) {
      blocks.push(headingBlock("Current phase", phase.outcome ? "Every lesson in this phase feeds one gate" : ""));
      blocks.push(phaseBlock(phase, state));
    }
    blocks.push(
      renderHeatmap(
        model.activity,
        "Practice consistency",
        "Submissions, evaluations, recall attempts, and lesson completions",
      ),
    );
    app.replaceChildren(...blocks);
  }

  /* ------------------------------------------------------------------ *
   * View: curriculum                                                    *
   * ------------------------------------------------------------------ */

  async function renderCurriculum(model) {
    const curriculum = model.curriculum || {};
    const dojo = curriculum.dojo || {};
    const state = model.state || {};
    setHeader("Learning path", "Curriculum");

    const intro = card("flat");
    add(intro, element("h2", "", dojo.title || "Curriculum"), element("p", "muted", dojo.description || ""));
    if (dojo.scope) add(intro, element("p", "", `Scope: ${dojo.scope}`));
    if ((dojo.entry_requirements || []).length) {
      add(intro, element("h3", "", "Entry requirements"), list(dojo.entry_requirements));
    }
    if (dojo.safety_boundary) add(intro, element("div", "gate", `Safety boundary: ${dojo.safety_boundary}`));

    const summary = completionSummary(state, curriculum);
    add(
      intro,
      element("p", "muted", `${summary.complete} of ${summary.total} lessons mastered. The server owns order, prerequisites, and learner status.`),
      progressTrack(summary.percent, "Curriculum progress"),
    );

    app.replaceChildren(intro, ...phases(curriculum).map((phase) => phaseBlock(phase, state)));
  }

  /* ------------------------------------------------------------------ *
   * View: lesson                                                        *
   * ------------------------------------------------------------------ */

  async function renderLesson(model, parameter) {
    const curriculum = model.curriculum || {};
    const state = model.state || {};
    const lessonId = parameter || state.current_lesson_id;
    const lesson = findLesson(curriculum, lessonId);

    if (!lesson) {
      setHeader("Lesson", "Unknown lesson");
      app.replaceChildren(
        emptyCard(
          "No lesson is assigned",
          "This dojo has no lesson at that address. Open the curriculum to pick an unlocked lesson.",
          [buttonLink("Open the curriculum", "#curriculum")],
        ),
      );
      return;
    }

    const phase = phaseOfLesson(curriculum, lesson.id);
    const status = lessonStatus(lesson, state);
    const preparationBlocked = status === "preparation" || status === "revalidation-preparation";
    const accessible = status !== "locked" && status !== "queued";
    const canSubmit = status === "current" || status === "revalidation";
    setHeader("Lesson", `${lesson.id} - ${lesson.title}`);

    const intro = card("flat", "lesson-intro");
    const meta = element("div", "meta-line");
    add(meta, pill(statusLabel(status), status), element("span", "", lesson.id));
    if (lesson.duration) add(meta, element("span", "", lesson.duration));
    if (phase) add(meta, element("span", "", `${phase.id} - ${phase.title}`));
    add(meta, element("span", "", `${lesson.practice_intensity === "high" ? "High-intensity" : "Standard"} practice`));
    if ((lesson.prerequisites || []).length) {
      add(meta, element("span", "", `Prerequisites: ${lesson.prerequisites.join(", ")}`));
    }
    add(
      intro,
      meta,
      element("h2", "", lesson.title),
      element("p", "muted", lesson.capstone_connection || ""),
      element("h3", "", "Learning objectives"),
      list(lesson.objectives),
    );
    const topics = element("ul", "topic-list");
    for (const topic of lesson.topics || []) add(topics, element("li", "", topic));
    add(intro, topics);
    if ((lesson.tools || []).length) {
      const tools = element("ul", "chip-list");
      for (const tool of lesson.tools) add(tools, element("li", "chip", tool));
      add(intro, tools);
    }

    if (!accessible) {
      const planned = card("flat", "empty");
      add(
        planned,
        element("div", "empty-mark", "→"),
        element("h2", "", status === "queued" ? "This lesson is queued for revalidation" : "This lesson is planned, not assigned"),
        element(
          "p",
          "",
          status === "queued"
            ? "A retention rollback returned this lesson to revalidation. Revalidate the earlier lessons in curriculum order and it will reopen in turn."
            : `Master ${(lesson.prerequisites || []).join(", ") || "the preceding lessons"} first. The teaching material, exercises, and practice fixtures open when the prerequisites are secure.`,
        ),
        buttonRow(buttonLink("Return to the current lesson", lessonHref(state.current_lesson_id))),
      );
      app.replaceChildren(intro, planned);
      return;
    }

    const teaching = (lesson.teaching || []).map((block) => {
      const section = element("section", "content-block");
      add(section, element("h3", "", block.title), element("p", "", block.body));
      if (block.code) add(section, codeBlock(block.code));
      return section;
    });

    const blocks = [intro, ...teaching];
    if (lesson.capstone_connection) blocks.push(callout(`Capstone connection: ${lesson.capstone_connection}`));
    blocks.push(headingBlock("Exercises", "Attempt the work before asking for a full solution"));
    for (const exercise of lesson.exercises || []) blocks.push(exerciseCard(exercise, canSubmit && !preparationBlocked));

    const checks = card("flat");
    add(checks, element("h3", "", "Required checks"), codeList(lesson.required_checks));
    blocks.push(checks);

    const gate = card("flat");
    add(gate, element("h3", "", "Mastery gate"), list(lesson.mastery_gate));
    blocks.push(gate);

    if (preparationBlocked) {
      blocks.push(
        noticeCard(
          "Blocked",
          "Practice fixtures are being prepared",
          "Concrete practice fixtures and the mastery submission stay closed until the trainer records a current preparation context with exact tool versions and category fixtures. Your position in the curriculum is preserved while that happens.",
          [buttonLink("Open the practice gym", "#maintenance", true)],
        ),
      );
      blocks.push(rubricCard(curriculum));
      app.replaceChildren(...blocks);
      return;
    }

    let practice = null;
    let practiceError = null;
    try {
      practice = await loadPractice(lesson.id);
    } catch (error) {
      practiceError = error;
    }

    window.attachTrainer(intro, lesson, practice);
    if (practice) {
      blocks.push(renderPracticeBank(practice, creditedQuestionIds(model, lesson), canSubmit));
    } else {
      blocks.push(
        noticeCard(
          "Blocked",
          "Practice fixtures are unavailable",
          (practiceError && practiceError.message) || "The practice bank for this lesson could not be generated.",
          [],
        ),
      );
    }

    blocks.push(rubricCard(curriculum));

    if (canSubmit && practice) {
      blocks.push(submissionForm(lesson));
    } else if (!canSubmit) {
      blocks.push(
        noticeCard(
          "Read only",
          "Mastery submission is closed for this lesson",
          status === "complete"
            ? "This lesson is already mastered. Generate a fresh maintenance round to keep the evidence current without consuming completion quota."
            : "The mastery submission opens only for the assigned lesson while it is available or awaiting revalidation.",
          [buttonLink("Open the practice gym", "#maintenance", true)],
        ),
      );
    }

    app.replaceChildren(...blocks);
  }

  /* ------------------------------------------------------------------ *
   * View: reviews                                                       *
   * ------------------------------------------------------------------ */

  function ratingBlock(attempt, review) {
    const answer = element("div", "review-answer");
    add(
      answer,
      element("strong", "", "Trainer assessment"),
      element(
        "p",
        "muted",
        "Correctness is judged separately from the scheduling rating. An incorrect recall returns this lesson and every later completed lesson to ordered revalidation.",
      ),
    );
    const correctness = select("correct", [
      ["true", "The recall was correct"],
      ["false", "The recall was incorrect"],
    ]);
    add(answer, field("Was the response correct?", "", correctness));

    const row = element("div", "rating-row");
    for (const [value, label] of RATINGS) {
      const button = element("button", "", label);
      button.type = "button";
      button.addEventListener("click", async () => {
        const buttons = Array.from(row.querySelectorAll("button"));
        for (const item of buttons) item.disabled = true;
        try {
          const scheduled = await api(`/api/review-attempts/${encodeURIComponent(attempt.attempt_id || attempt.id)}/rate`, {
            method: "POST",
            body: JSON.stringify({ rating: value, correct: correctness.value === "true" }),
          });
          invalidate();
          if (scheduled.rollback) {
            const source = scheduled.rollback.source_lesson_id;
            toast(`Incorrect recall recorded. ${source} and later completed lessons return to revalidation.`);
            window.location.hash = `lesson/${encodeURIComponent(source)}`;
            return;
          }
          toast(`Assessment saved. The next review of this item is due ${formatDate(scheduled.due_on)}.`);
          await renderRoute();
        } catch (error) {
          toast(error.message);
          for (const item of buttons) item.disabled = false;
        }
      });
      add(row, button);
    }
    add(answer, element("p", "muted", `Rate the recall for ${review.concept_name || review.id}:`), row);
    return answer;
  }

  function reviewCard(review) {
    const wrapper = card("review-card");
    add(
      wrapper,
      element(
        "p",
        "eyebrow",
        `${review.concept_name || review.concept_id || review.source_lesson_id || "Recall"} - stage ${(review.stage || 0) + 1}`,
      ),
      element("h2", "", review.prompt || review.concept_name || review.id),
      element("p", "muted", `Due ${formatDate(review.due_on)} | source lesson ${review.source_lesson_id || "unrecorded"}`),
    );

    const response = textarea("response", "Answer from memory before recording the attempt.");
    const recallField = field("Your recall", "Explain the idea, predict one failure, and name the safe diagnostic boundary", response);
    const record = element("button", "button", "Record attempt");
    record.type = "button";
    const actions = buttonRow(record);

    record.addEventListener("click", async () => {
      if (!response.value.trim()) {
        toast("Write a recall answer before recording the attempt.");
        response.focus();
        return;
      }
      record.disabled = true;
      record.textContent = "Recording...";
      try {
        const attempt = await api("/api/review-attempts", {
          method: "POST",
          body: JSON.stringify({ review_id: review.id, response: response.value }),
        });
        response.disabled = true;
        actions.remove();
        add(wrapper, ratingBlock(attempt, review));
        toast("Attempt recorded. The trainer assessment controls the next due date.");
      } catch (error) {
        toast(error.message);
        record.disabled = false;
        record.textContent = "Record attempt";
      }
    });

    add(wrapper, recallField, actions);
    return wrapper;
  }

  async function renderReviews(model) {
    setHeader("Spaced repetition", "Reviews");
    const due = model.due_reviews || [];
    const dueIds = new Set(due.map((item) => item.id));
    const upcoming = (model.reviews || []).filter((item) => item.active !== false && !dueIds.has(item.id));

    const intro = card("flat");
    add(
      intro,
      element("h2", "", "Recall before rereading"),
      element(
        "p",
        "muted",
        "Answer from memory, record the attempt, then record the trainer assessment. Again resets the interval, Hard repeats it, Good advances one step, and Easy advances two. The server owns every due date.",
      ),
    );

    if (!due.length) {
      app.replaceChildren(
        intro,
        emptyCard(
          "Nothing is due today",
          upcoming.length
            ? `${plural(upcoming.length, "item is", "items are")} scheduled for a future date. The next one is due ${formatDate(upcoming.map((item) => item.due_on).sort()[0])}.`
            : "Your first evaluated lesson seeds practical recall prompts here.",
          [buttonLink("Open the current lesson", lessonHref((model.state || {}).current_lesson_id), true)],
        ),
      );
      return;
    }

    app.replaceChildren(intro, ...due.map(reviewCard));
  }

  /* ------------------------------------------------------------------ *
   * View: maintenance (practice gym)                                    *
   * ------------------------------------------------------------------ */

  function maintenanceAnswerForm(session) {
    const questions = (session.categories || []).map((category) => category.questions || []).flat(Infinity);
    const form = element("form", "form-grid maintenance-form");

    for (const category of session.categories || []) {
      const section = element("section", "maintenance-category");
      add(
        section,
        element("h3", "", category.title || humanize(category.id)),
        element("p", "muted", category.description || ""),
      );
      for (const question of category.questions || []) {
        const label = element("label", "maintenance-question");
        add(label, element("code", "practice-id", question.id), element("span", "practice-prompt", question.prompt));
        add(
          label,
          textarea(`answer-${question.id}`, "Answer, command excerpt, diagnosis, or evidence for this question", {
            required: true,
          }),
        );
        add(section, label);
      }
      add(form, section);
    }

    const submit = element("button", "button", "Submit exact round answers");
    submit.type = "submit";
    add(
      form,
      field("Related artifact path (optional)", "Repository-relative path, if this round produced one", textInput("path", "exercises/completed-lesson-practice")),
      field("Command results", "List every command run and its result, or explain why this round required none", textarea("command_results", "", { required: true })),
      field("Explanation", "Summarize your approach, uncertainty, and any hints or references used", textarea("explanation", "", { required: true })),
      submit,
    );

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = new FormData(form);
      submit.disabled = true;
      submit.textContent = "Recording...";
      try {
        await api("/api/submissions", {
          method: "POST",
          body: JSON.stringify({
            kind: "maintenance",
            lesson_id: session.lesson_id,
            practice_session_id: session.id,
            practice_question_ids: questions.map((question) => question.id),
            answers: Object.fromEntries(questions.map((question) => [question.id, data.get(`answer-${question.id}`)])),
            path: data.get("path"),
            command_results: data.get("command_results"),
            explanation: data.get("explanation"),
          }),
        });
        invalidate();
        toast("Round submitted. Ask the trainer for a retention evaluation.");
        await renderRoute();
      } catch (error) {
        toast(error.message);
        submit.disabled = false;
        submit.textContent = "Submit exact round answers";
      }
    });

    return form;
  }

  const SESSION_NOTES = {
    pending: "This round is awaiting trainer evaluation.",
    secure: "Retention evidence for this round was graded correct.",
    needs_replacement: "A trainer marked a question invalid. Generate a replacement round for this lesson.",
    retention_failure: "A graded retention failure returned this lesson and later completed lessons to ordered revalidation.",
    superseded: "A rollback or a new mastery epoch superseded this round.",
  };

  function maintenanceSessionCard(session) {
    const wrapper = card("flat", "maintenance-session");
    const header = element("div", "maintenance-header");
    const copy = element("div");
    add(
      copy,
      element("p", "eyebrow", `${session.lesson_id} - round ${session.sequence}`),
      element("h2", "", plural(session.total_questions || 0, "fresh question", "fresh questions")),
      element("p", "muted", `Created ${formatMoment(session.created_at)} | mastery epoch ${session.mastery_epoch}`),
    );
    add(header, copy, pill(humanize(session.status), sessionVariant(session.status)));
    add(wrapper, header);

    if (session.status === "open" || session.status === "needs_evidence") {
      add(wrapper, maintenanceAnswerForm(session));
      return wrapper;
    }

    const note = Object.prototype.hasOwnProperty.call(SESSION_NOTES, session.status)
      ? SESSION_NOTES[session.status]
      : "This round is closed.";
    add(wrapper, callout(note));
    for (const category of session.categories || []) {
      const section = element("section", "maintenance-category");
      add(section, element("h3", "", category.title || humanize(category.id)));
      for (const question of category.questions || []) {
        const item = element("div", "maintenance-question");
        add(item, element("code", "practice-id", question.id), element("span", "practice-prompt", question.prompt));
        add(section, item);
      }
      add(wrapper, section);
    }
    return wrapper;
  }

  function maintenanceHistory(payload) {
    const panel = element("section", "practice-history-panel");
    const history = element("div", "practice-history-list");
    for (const session of payload.sessions || []) add(history, maintenanceSessionCard(session));
    add(
      panel,
      headingBlock(
        "Practice history",
        (payload.sessions || []).length ? "Prompt snapshots stay fixed so evaluation stays reliable" : "No closed rounds yet",
      ),
      history,
    );
    if (!payload.has_more_sessions) return panel;

    let nextOffset = (payload.history_offset || 0) + (payload.sessions || []).length;
    const loadMore = element("button", "button secondary", "Load older rounds");
    loadMore.type = "button";
    loadMore.addEventListener("click", async () => {
      loadMore.disabled = true;
      try {
        const page = await api(`/api/maintenance?offset=${nextOffset}&limit=${payload.history_limit || 12}`);
        for (const session of page.sessions || []) add(history, maintenanceSessionCard(session));
        nextOffset += (page.sessions || []).length;
        if (!page.has_more_sessions) loadMore.remove();
      } catch (error) {
        toast(error.message);
      } finally {
        loadMore.disabled = false;
      }
    });
    add(panel, buttonRow(loadMore));
    return panel;
  }

  function maintenanceGenerator(payload) {
    const available = (payload.eligible_lessons || []).filter((lesson) => !lesson.has_active_session);
    const generator = card("flat", "maintenance-generator");
    add(generator, element("h2", "", "Start a fresh round"));

    const form = element("form", "maintenance-controls");
    const lessonSelect = select(
      "lesson_id",
      available.map((lesson) => [lesson.id, `${lesson.id} - ${lesson.title}`]),
      { required: true },
    );
    const sizeSelect = select("questions_per_category", [1, 2, 4].map((size) => [size, `${size} each - ${size * 6} total`]));
    const generate = element("button", "button", "Generate fresh practice");
    generate.type = "submit";
    generate.disabled = available.length === 0;
    lessonSelect.disabled = available.length === 0;

    add(form, field("Completed lesson", "", lessonSelect), field("Questions in each category", "", sizeSelect), generate);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      generate.disabled = true;
      try {
        const data = new FormData(form);
        await api("/api/maintenance", {
          method: "POST",
          body: JSON.stringify({
            lesson_id: data.get("lesson_id"),
            questions_per_category: Number(data.get("questions_per_category")),
          }),
        });
        invalidate();
        toast("A fresh six-category practice round is ready.");
        await renderRoute();
      } catch (error) {
        toast(error.message);
        generate.disabled = false;
      }
    });

    add(generator, form);
    if (!available.length) {
      add(
        generator,
        element(
          "p",
          "muted",
          (payload.eligible_lessons || []).length
            ? "Finish or receive an evaluation for the active round before generating another round for that lesson."
            : "The gym opens after your first evaluated lesson completion.",
        ),
      );
    }
    return generator;
  }

  async function renderMaintenance(model) {
    setHeader("Unlimited retention work", "Practice gym");
    const payload = await api("/api/maintenance");
    const policy = payload.policy || {};

    const intro = card("flat", "practice-intro");
    add(
      intro,
      element("h2", "", "Fresh practice without skipping ahead"),
      element(
        "p",
        "muted",
        "Generate new six-category questions from any completed lesson. Every prompt is freshly derived, so no earlier answer can be reused.",
      ),
    );

    const activeSessions = (payload.active_sessions || []).map(maintenanceSessionCard);

    const policyCard = card("flat");
    add(
      policyCard,
      element("h2", "", "Practice policy"),
      list([
        policy.counts_toward_completion_quota
          ? "Maintenance practice counts toward the completion quota."
          : "Maintenance practice never counts toward the daily or weekly completion quota.",
        policy.can_unlock_lessons
          ? "Maintenance practice can unlock lessons."
          : "Maintenance practice never unlocks a lesson and never substitutes for required mastery questions.",
        policy.retention_failure_triggers_rollback
          ? "A graded retention failure returns this lesson and every later completed lesson to ordered revalidation."
          : "A graded retention failure is recorded without rollback.",
      ]),
    );

    const pacing = model.pacing || {};
    const pacingNotice =
      pacing.can_complete_lesson === false
        ? [
            noticeCard(
              "Pacing",
              "Lesson completion is pacing-blocked",
              `${pacing.daily_used || 0} of ${pacing.daily_limit || 0} completions today and ${pacing.weekly_used || 0} of ${pacing.weekly_limit || 0} this ISO week. Maintenance practice is unaffected by the completion quota.`,
              [],
            ),
          ]
        : [];

    app.replaceChildren(
      intro,
      ...pacingNotice,
      maintenanceGenerator(payload),
      headingBlock(
        "Active rounds",
        activeSessions.length ? "Every actionable round stays visible" : "No active rounds",
      ),
      ...activeSessions,
      maintenanceHistory(payload),
      policyCard,
    );
  }

  /* ------------------------------------------------------------------ *
   * View: submissions                                                   *
   * ------------------------------------------------------------------ */

  function submissionRow(item) {
    const row = element("div", "mastery-row");
    const detail = element("div");
    const snapshots = (item.practice_question_ids || []).length;
    const redaction = item.redaction || {};
    const parts = [
      item.lesson_id,
      humanize(item.kind),
      item.exercise_id || item.practice_session_id || "no exercise recorded",
      plural(snapshots, "question snapshot", "question snapshots"),
      formatMoment(item.submitted_at),
    ].filter(Boolean);
    add(detail, element("div", "mastery-name", item.id), element("div", "mastery-evidence", parts.join(" | ")));
    if (redaction.marker) {
      add(
        detail,
        element(
          "div",
          "mastery-evidence",
          redaction.applied
            ? `Redaction: ${redaction.marker} (${(redaction.fields || []).join(", ") || "fields withheld"})`
            : `Redaction: ${redaction.marker}`,
        ),
      );
    }
    add(
      row,
      detail,
      pill(humanize(item.status), item.status === "evaluated" ? "complete" : "pending"),
      element("span", "muted", item.evaluation_id ? `Evaluation ${item.evaluation_id}` : "Awaiting evaluation"),
    );
    return row;
  }

  async function renderSubmissions(model) {
    setHeader("Recorded evidence", "Submissions");
    const submissions = [...(model.submissions || [])].reverse();

    const intro = card("flat");
    add(
      intro,
      element("h2", "", "Immutable question snapshots"),
      element(
        "p",
        "muted",
        "Every submission stores the exact prompt wording it answered and links to its trainer evaluation. Private answers stay out of this interface.",
      ),
    );

    if (!submissions.length) {
      app.replaceChildren(
        intro,
        emptyCard("No submissions yet", "Answer practice questions inside the current lesson and record a submission.", [
          buttonLink("Open the current lesson", lessonHref((model.state || {}).current_lesson_id)),
        ]),
      );
      return;
    }

    const pending = pendingSubmissions(model);
    const table = card("flat");
    add(table, element("h2", "", plural(submissions.length, "submission", "submissions")));
    for (const item of submissions) add(table, submissionRow(item));

    const blocks = [intro];
    if (pending.length) {
      blocks.push(
        noticeCard(
          "Awaiting evaluation",
          `${plural(pending.length, "submission is", "submissions are")} awaiting trainer evaluation`,
          "Ask the trainer to inspect the artifacts, run the required checks, and publish an evaluation.",
          [buttonLink("See evaluations", "#evaluations", true)],
        ),
      );
    }
    blocks.push(table);
    app.replaceChildren(...blocks);
  }

  /* ------------------------------------------------------------------ *
   * View: progress                                                      *
   * ------------------------------------------------------------------ */

  function historyTimeline(state) {
    const events = [];
    for (const item of state.lesson_completion_events || []) {
      events.push({
        date: item.date,
        title: `${item.lesson_id} completed`,
        detail: `${humanize(item.mode) || "Completion"} | evaluation ${item.evaluation_id} | mastery epoch ${item.mastery_epoch}`,
      });
    }
    for (const item of state.rollbacks || []) {
      events.push({
        date: item.date,
        title: `Rollback from ${item.source_lesson_id}`,
        detail: `${item.reason || "Retention failure"} | impacted ${(item.impacted_lesson_ids || []).join(", ") || "no lessons"}`,
      });
    }
    events.sort((left, right) => String(right.date).localeCompare(String(left.date)));

    const wrapper = card("flat");
    add(wrapper, element("h2", "", "Completion and rollback history"));
    if (!events.length) {
      add(wrapper, element("p", "muted", "No completion or rollback record exists yet. Both appear here once a trainer evaluates work."));
      return wrapper;
    }
    const timeline = element("ul", "timeline");
    for (const event of events) {
      const item = element("li");
      add(
        item,
        element("time", "", formatDate(event.date)),
        element("div", "mastery-name", event.title),
        element("div", "muted", event.detail),
      );
      add(timeline, item);
    }
    add(wrapper, timeline);
    return wrapper;
  }

  async function renderProgress(model) {
    const curriculum = model.curriculum || {};
    const state = model.state || {};
    setHeader("Mastery evidence", "Progress");
    const summary = completionSummary(state, curriculum);
    const phase = phaseById(curriculum, state.current_phase_id);

    const metrics = element("div", "grid three");
    add(
      metrics,
      metricCard("Current phase", state.current_phase_id || "-", phase ? phase.title : "No phase assigned"),
      metricCard("Lessons mastered", String(summary.complete), `of ${summary.total} planned`, progressTrack(summary.percent, "Curriculum progress")),
      metricCard("Current lesson", state.current_lesson_id || "-", humanize(state.current_status) || "Status unrecorded"),
    );

    const byPhase = card("flat");
    add(byPhase, element("h2", "", "Phase progress"));
    for (const item of phases(curriculum)) {
      const completion = phaseCompletion(item, state);
      const row = element("div", "mastery-row");
      const detail = element("div");
      add(
        detail,
        element("div", "mastery-name", `${item.id} - ${item.title}`),
        element("div", "mastery-evidence", item.gate || ""),
        progressTrack(completion.percent, `${item.id} progress`),
      );
      add(
        row,
        detail,
        pill(`${completion.complete}/${completion.total}`, completion.total && completion.complete === completion.total ? "complete" : completion.complete ? "developing" : "locked"),
        element("span", "muted", `${completion.percent}%`),
      );
      add(byPhase, row);
    }

    const table = card("flat");
    add(table, element("h2", "", "Lesson status"));
    for (const lesson of allLessons(curriculum)) {
      const record = progressOf(state, lesson.id) || {};
      const status = lessonStatus(lesson, state);
      const row = element("div", "mastery-row");
      const detail = element("div");
      const evidence = [
        plural(record.attempts || 0, "attempt", "attempts"),
        record.best_score_percent === null || record.best_score_percent === undefined
          ? "no score recorded"
          : `best ${record.best_score_percent}%`,
        `mastery epoch ${record.mastery_epoch || 0}`,
      ];
      add(
        detail,
        element("div", "mastery-name", `${lesson.id} - ${lesson.title}`),
        element("div", "mastery-evidence", evidence.join(" | ")),
      );
      add(row, detail, pill(statusLabel(status), status), element("span", "muted", record.completed_on ? formatDate(record.completed_on) : "Not yet"));
      add(table, row);
    }

    const blocks = [metrics, byPhase, table];

    const concepts = state.concept_mastery || [];
    if (concepts.length) {
      const mastery = card("flat");
      add(mastery, element("h2", "", "Concept mastery"));
      for (const concept of concepts) {
        const row = element("div", "mastery-row");
        const detail = element("div");
        const evidence = Array.isArray(concept.evidence) ? concept.evidence.join(", ") : concept.evidence;
        add(
          detail,
          element("div", "mastery-name", concept.name || concept.concept_name || concept.id || "Concept"),
          element("div", "mastery-evidence", evidence || "No graded evidence yet"),
        );
        add(
          row,
          detail,
          pill(humanize(concept.level) || "New", concept.level || "new"),
          element("span", "muted", concept.last_demonstrated_on ? formatDate(concept.last_demonstrated_on) : "Not yet"),
        );
        add(mastery, row);
      }
      blocks.push(mastery);
    }

    blocks.push(historyTimeline(state));
    blocks.push(
      renderHeatmap(model.activity, "Practice consistency", "Submissions, evaluations, recall attempts, and lesson completions"),
    );
    app.replaceChildren(...blocks);
  }

  /* ------------------------------------------------------------------ *
   * View: calendar                                                      *
   * ------------------------------------------------------------------ */

  async function renderCalendar(model) {
    setHeader("Descriptive record", "Activity calendar");
    const activity = model.activity || {};
    const days = activity.days || [];

    const intro = card("flat");
    add(
      intro,
      element("h2", "", "A record of contact, never a target"),
      element(
        "p",
        "muted",
        "Each cell counts the recorded submissions, evaluations, recall attempts, and lesson completions for one day. Empty days and active days are equally compatible with deliberate learning; retention evidence controls progression, not streaks.",
      ),
    );

    const metrics = element("div", "grid three");
    add(
      metrics,
      metricCard("Recorded events", String(activity.total_events || 0), days.length ? `across ${plural(days.length, "day", "days")}` : "no window recorded"),
      metricCard("Active days", String(activity.active_days || 0), "days with at least one recorded event"),
      metricCard("Current streak", String(activity.current_streak || 0), "consecutive days ending today"),
    );

    app.replaceChildren(
      intro,
      metrics,
      renderHeatmap(activity, "The past year", "One cell per day, oldest on the left"),
      element("p", "muted", "Levels group daily counts: one event, two events, three or four events, then five or more."),
    );
  }

  /* ------------------------------------------------------------------ *
   * View: evaluations                                                   *
   * ------------------------------------------------------------------ */

  function evaluationCard(item) {
    const wrapper = card("evaluation");
    const outcome = item.outcome || (item.application_result || {}).status || "recorded";
    const source = item.exercise_id || item.practice_session_id || "trainer evidence";
    add(
      wrapper,
      element("p", "eyebrow", `${item.lesson_id} - ${source}`),
      element("h2", "", item.kind === "maintenance" ? "Retention evaluation" : "Mastery evaluation"),
      pill(humanize(outcome), outcome === "pass" || outcome === "secure" ? "complete" : "developing"),
      element(
        "p",
        "muted",
        `${item.id} | submission ${item.submission_id || "unrecorded"} | mastery epoch ${item.mastery_epoch || 0} | ${formatMoment(item.evaluated_at)}`,
      ),
    );

    if (typeof item.score_percent === "number") {
      add(
        wrapper,
        element(
          "p",
          "",
          `Score ${item.score_percent} percent. Required checks ${item.checks_passed ? "passed" : "did not pass"}.${item.critical_misconception ? " A critical misconception was recorded." : ""}`,
        ),
      );
    }

    if (item.dimension_scores) {
      const grid = element("div", "score-grid");
      for (const [name, score] of Object.entries(item.dimension_scores)) {
        const entry = element("div", "score");
        add(entry, element("strong", "", `${score}/4`), element("span", "", humanize(name)));
        add(grid, entry);
      }
      add(wrapper, grid);
    }

    if ((item.question_results || []).length) {
      const counts = new Map();
      for (const result of item.question_results) {
        const key = humanize(result.result || "unknown");
        counts.set(key, (counts.get(key) || 0) + 1);
      }
      const grid = element("div", "score-grid");
      for (const [key, count] of counts) {
        const entry = element("div", "score");
        add(entry, element("strong", "", String(count)), element("span", "", key));
        add(grid, entry);
      }
      add(wrapper, element("h3", "", "Question results"), grid);
    }

    if ((item.correct_practice_question_ids || []).length) {
      add(
        wrapper,
        element(
          "p",
          "muted",
          `${plural(item.correct_practice_question_ids.length, "practice question", "practice questions")} credited correct in this evaluation.`,
        ),
      );
    }
    if ((item.strengths || []).length) add(wrapper, element("h3", "", "What is secure"), list(item.strengths));
    if ((item.corrections || []).length) add(wrapper, element("h3", "", "Corrections and growth"), list(item.corrections));
    if ((item.evidence || []).length) add(wrapper, element("h3", "", "Evidence"), list(item.evidence));
    if (item.next_action) add(wrapper, callout(`Next action: ${item.next_action}`));
    if (item.completion_event_id) add(wrapper, element("p", "muted", `Applied as completion ${item.completion_event_id}.`));
    return wrapper;
  }

  async function renderEvaluations(model) {
    setHeader("Trainer feedback", "Evaluations");
    const evaluations = [...(model.evaluations || [])].reverse();
    const pending = pendingSubmissions(model);

    const intro = card("flat");
    add(
      intro,
      element("h2", "", "Evidence, not just completion"),
      element(
        "p",
        "muted",
        "Every evaluation scores the graded dimensions separately, records which practice questions were credited correct, and names one next action. Trainer-only notes never reach this interface.",
      ),
    );

    const blocks = [intro];
    if (pending.length) {
      const pendingCard = card("flat", "next-action");
      add(pendingCard, element("h3", "", `${plural(pending.length, "submission is", "submissions are")} awaiting evaluation`));
      for (const submission of pending) {
        add(
          pendingCard,
          element(
            "p",
            "",
            `${submission.id} | ${submission.lesson_id} | ${plural((submission.practice_question_ids || []).length, "question", "questions")} | ${formatMoment(submission.submitted_at)}`,
          ),
        );
      }
      add(pendingCard, element("p", "muted", "Ask the trainer to review the pending dojo submission."));
      blocks.push(pendingCard);
    }

    if (!evaluations.length) {
      blocks.push(
        emptyCard(
          "No evaluations yet",
          "Record a mastery submission from the current lesson. Detailed feedback appears here once the trainer inspects the artifacts and runs the required checks.",
          [buttonLink("Open the current lesson", lessonHref((model.state || {}).current_lesson_id))],
        ),
      );
      app.replaceChildren(...blocks);
      return;
    }

    app.replaceChildren(...blocks, ...evaluations.map(evaluationCard));
  }

  /* ------------------------------------------------------------------ *
   * View: capstone                                                      *
   * ------------------------------------------------------------------ */

  async function renderCapstone(model) {
    const capstone = model.capstone || {};
    const curriculum = model.curriculum || {};
    const state = model.state || {};
    setHeader("Destination", "Capstone architecture");

    const hero = card("hero");
    const copy = element("div");
    add(
      copy,
      element("p", "eyebrow", "Long-term project"),
      element("h2", "", capstone.title || "Capstone"),
      element("p", "", capstone.purpose || "No purpose is recorded for this capstone."),
    );
    add(hero, copy, element("div", "hero-number", String(capstone.dojo_id || "").slice(0, 2).toUpperCase()));

    const context = card("flat");
    add(
      context,
      element("h2", "", "System context"),
      element("p", "", capstone.system_context || "No system context is recorded."),
      element("h3", "", "Handoff"),
      element("p", "muted", capstone.handoff || "No handoff is recorded."),
    );

    const principles = card("flat");
    add(principles, element("h2", "", "Engineering principles"), list(capstone.principles));

    const top = element("div", "grid two");
    add(top, principles, context);

    const architecture = element("div", "architecture");
    for (const subsystem of capstone.subsystems || []) {
      const item = card("flat", "subsystem");
      const detail = element("div");
      add(detail, element("h3", "", subsystem.name || subsystem.id), element("p", "", subsystem.evidence || ""));
      const phase = phaseById(curriculum, subsystem.phase_id);
      const completion = phase ? phaseCompletion(phase, state) : null;
      add(
        item,
        element("div", "subsystem-id", subsystem.phase_id || subsystem.id),
        detail,
        completion
          ? pill(
              `${completion.complete}/${completion.total} lessons`,
              completion.total && completion.complete === completion.total ? "complete" : completion.complete ? "developing" : "locked",
            )
          : pill(subsystem.id || "planned", "locked"),
      );
      add(architecture, item);
    }

    const acceptance = card("flat");
    add(acceptance, element("h2", "", "Acceptance criteria"), list(capstone.acceptance_criteria, false, "check-list"));

    const deferred = card("flat");
    add(
      deferred,
      element("h2", "", "Decisions intentionally deferred"),
      (capstone.deferred_decisions || []).length
        ? list(capstone.deferred_decisions)
        : element("p", "muted", "No decision is currently deferred."),
    );

    const bottom = element("div", "grid two");
    add(bottom, acceptance, deferred);

    app.replaceChildren(
      hero,
      top,
      headingBlock("Subsystem path", "Each phase output becomes an input to the next stage"),
      architecture,
      bottom,
    );
  }

  /* ------------------------------------------------------------------ *
   * Router                                                              *
   * ------------------------------------------------------------------ */

  const views = {
    dashboard: renderDashboard,
    lesson: renderLesson,
    curriculum: renderCurriculum,
    reviews: renderReviews,
    maintenance: renderMaintenance,
    submissions: renderSubmissions,
    progress: renderProgress,
    calendar: renderCalendar,
    evaluations: renderEvaluations,
    capstone: renderCapstone,
  };

  function applyChrome(model) {
    const dojo = (model.curriculum || {}).dojo || {};
    const state = model.state || {};
    const name = dojo.short_title || dojo.title || "Deployment Dojo";
    brandTitle.textContent = name;
    brandSubtitle.textContent = dojo.description || "Evidence before progress";
    brandMark.textContent = name.trim().charAt(0).toUpperCase() || "D";
    brandLink.setAttribute("aria-label", `${dojo.title || name} dashboard`);
    document.title = dojo.title || name;

    const due = (model.due_reviews || []).length;
    reviewBadge.hidden = due === 0;
    reviewBadge.textContent = String(due);
    continueButton.href = lessonHref(state.current_lesson_id);
    if (model.today) todayChip.textContent = formatDate(model.today, "");
  }

  let hasRendered = false;

  function highlightNav(route) {
    for (const link of document.querySelectorAll(".nav a")) {
      link.classList.toggle("active", link.dataset.route === route);
    }
  }

  async function renderRoute() {
    const raw = window.location.hash.slice(1) || "dashboard";
    const separator = raw.indexOf("/");
    const route = separator === -1 ? raw : raw.slice(0, separator);
    let parameter = "";
    if (separator !== -1) {
      try {
        parameter = decodeURIComponent(raw.slice(separator + 1));
      } catch {
        parameter = raw.slice(separator + 1);
      }
    }

    // The skip link targets the main region rather than a route, so move
    // focus there and leave the rendered view in place.
    if (route === "app" && hasRendered) {
      app.focus();
      return;
    }

    if (!Object.prototype.hasOwnProperty.call(views, route)) {
      window.location.hash = "dashboard";
      return;
    }

    highlightNav(route);
    app.replaceChildren(element("p", "muted", "Loading..."));
    try {
      const model = await loadModel();
      applyChrome(model);
      await views[route](model, parameter);
      hasRendered = true;
      app.focus({ preventScroll: true });
      window.scrollTo({ top: 0, behavior: "auto" });
    } catch (error) {
      setHeader("Problem", "This page could not load");
      const failure = card("error-card");
      add(
        failure,
        element("h2", "", "Something went wrong"),
        element("p", "", error.message || "Unable to load dojo state."),
        buttonRow(buttonLink("Back to the dashboard", "#dashboard", true)),
      );
      app.replaceChildren(failure);
    }
  }

  todayChip.textContent = new Intl.DateTimeFormat(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  }).format(new Date());

  window.addEventListener("hashchange", renderRoute);
  renderRoute();
})();
