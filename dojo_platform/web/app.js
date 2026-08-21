(() => {
  "use strict";
  const app = document.querySelector("#app");
  const navElement = document.querySelector("#nav");
  let model = null;
  const lessons = () => (model?.curriculum?.phases || []).flatMap((phase) => phase.lessons || []);
  const current = () => model?.current_lesson || lessons().find((item) => item.id === model?.state?.current_lesson_id);
  const el = (tag, content, attrs = {}) => { const node = document.createElement(tag); Object.entries(attrs).forEach(([key, value]) => { if (key === "className") node.className = value; else if (key === "dataset") Object.assign(node.dataset, value); else node.setAttribute(key, value); }); (Array.isArray(content) ? content : [content]).flat(Infinity).forEach((child) => { if (child === null || child === undefined || child === false) return; node.append(child instanceof Node ? child : document.createTextNode(String(child ?? ""))); }); return node; };
  const fragment = (...children) => el("div", children);
  const card = (title, content, className = "") => el("section", [el("h2", title), content], {className: `card ${className}`.trim()});
  const list = (items, render, empty = "Nothing recorded yet.") => items.length ? el("ul", items.map(render)) : el("p", empty, {className: "muted"});
  const formMessage = (form, message, bad = false) => { let node = form.parentElement.querySelector(".form-result"); if (!node) { node = el("p", "", {className: "form-result"}); form.after(node); } node.textContent = message; node.className = `form-result ${bad ? "error" : ""}`; };
  const post = async (url, body) => { const response = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); let data = {}; try { data = await response.json(); } catch (_) {} if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`); return data; };
  const get = async (url) => { const response = await fetch(url, {cache: "no-store"}); if (!response.ok) throw new Error(`Request failed (${response.status})`); return response.json(); };
  const link = (label, route) => el("a", label, {href: `#${route}`, className: "button secondary"});
  const hero = (title, detail) => el("div", [el("p", "Learner workspace", {className: "eyebrow"}), el("h1", title), el("p", detail, {className: "muted"})], {className: "hero"});
  const blocker = () => { const status = model?.state?.current_status; if (["content_preparation_required", "revalidation_preparation_required"].includes(status)) return el("div", "Trainer preparation is required before this lesson can proceed.", {className: "notice warning", role: "status"}); if (model?.pacing && !model.pacing.can_complete_lesson) return el("div", "Lesson completion is pacing-blocked. Practice and reviews remain available.", {className: "notice warning", role: "status"}); if (status === "revalidation_required") return el("div", "Retention rollback requires ordered revalidation.", {className: "notice warning", role: "status"}); return null; };
  function renderNav() { navElement.replaceChildren(...["dashboard", "lesson", "curriculum", "reviews", "maintenance", "submissions", "progress", "calendar", "evaluations", "capstone"].map((route) => el("a", route[0].toUpperCase() + route.slice(1), {href: `#${route}`}))); }
  function dashboard() { const s = model.state || {}; const p = model.pacing || {}; return fragment(hero(current()?.title || "Deployment dojo", s.next_action || "Choose a section to begin."), blocker(), el("div", [card("Current lesson", [el("p", s.current_status || "Unknown status"), link("Open lesson", "lesson")]), card("Due reviews", [el("p", model.due_reviews.length, {className: "metric"}), link("Review recall", "reviews")]), card("Pacing", [el("p", `${p.daily_used || 0} / ${p.daily_limit || 2} today`), el("p", `${p.weekly_used || 0} / ${p.weekly_limit || 5} this week`)]), card("Pending submissions", el("p", model.submissions.filter((item) => item.status === "pending").length, {className: "metric"}))], {className: "grid"})); }
  function teaching(item) { return list(item.teaching || [], (part) => el("li", [el("h3", part.title), el("p", part.body), part.code ? el("pre", el("code", part.code)) : null])); }
  function exerciseInfo(item) {
    return list(item.exercises || [], (exercise) => el("li", [
      el("h3", exercise.title),
      el("p", exercise.brief),
      el("h4", "Steps"),
      list(exercise.steps || [], (step) => el("li", step)),
      el("h4", "Checks"),
      list(exercise.checks || [], (check) => el("li", el("code", check))),
      el("h4", "Submission questions"),
      list(exercise.submission_questions || [], (question) => el("li", question))
    ]));
  }
  function submissionForm(item, bank) { const form = el("form", [], {id: "submission-form"}); const exercise = el("select", (item.exercises || []).map((x) => el("option", x.title, {value: x.id})), {name: "exercise_id", required: ""}); form.append(el("label", ["Exercise", exercise])); (bank.categories || []).forEach((category) => { form.append(el("fieldset", [el("legend", category.title || category.id), ...(category.questions || []).map((question) => { const answer = el("textarea", "", {name: `answer-${question.id}`, required: "", "aria-label": question.prompt}); return el("label", [el("span", question.prompt), answer], {className: "question-answer"}); })])); }); form.append(el("label", ["Artifact path", el("input", "", {name: "path", placeholder: "relative/path", required: ""})]), el("label", ["Command results", el("textarea", "", {name: "command_results", required: ""})]), el("label", ["Explanation", el("textarea", "", {name: "explanation", required: ""})]), el("button", "Submit exact selected practice evidence", {type: "submit"})); form.addEventListener("submit", async (event) => { event.preventDefault(); const data = new FormData(form); const answers = {}; const ids = []; form.querySelectorAll("textarea[name^='answer-']").forEach((field) => { const id = field.name.slice(7); ids.push(id); answers[id] = field.value; }); try { await post("/api/submissions", {lesson_id: item.id, exercise_id: data.get("exercise_id"), practice_question_ids: ids, answers, path: data.get("path"), command_results: data.get("command_results"), explanation: data.get("explanation")}); form.reset(); formMessage(form, "Submission recorded and awaiting trainer evaluation."); } catch (error) { formMessage(form, error.message, true); } }); return form; }
  async function lesson() {
    const item = current();
    if (!item) return el("p", "No current lesson is assigned.");
    const status = model.state.lesson_progress?.[item.id]?.status;
    if (["content_preparation_required", "revalidation_preparation_required"].includes(status)) {
      return fragment(
        hero(item.title, item.capstone_connection || item.objectives?.join(" | ") || ""),
        blocker(),
        el("div", [card("Teaching", teaching(item)), card("Exercises", exerciseInfo(item))], {className: "two-col"}),
        el("div", "Concrete practice fixtures remain hidden until the trainer records a current preparation context.", {className: "notice warning", role: "status"})
      );
    }
    let bank;
    try {
      bank = await get(`/api/practice/${encodeURIComponent(item.id)}`);
    } catch (error) {
      return fragment(hero(item.title, item.capstone_connection || ""), el("div", error.message, {className: "notice error", role: "alert"}));
    }
    const questions = bank.categories.flatMap((category) => category.questions || []);
    const submission = ["available", "revalidation_required"].includes(status)
      ? card("Mastery submission", submissionForm(item, bank))
      : el("div", "Mastery submission is unavailable until this lesson is assigned and prepared.", {className: "notice warning", role: "status"});
    return fragment(
      hero(item.title, item.capstone_connection || item.objectives?.join(" | ") || ""),
      blocker(),
      el("div", [card("Teaching", teaching(item)), card("Exercises", exerciseInfo(item))], {className: "two-col"}),
      card("Required checks", list(item.required_checks || [], (check) => el("li", el("code", check)))),
      card(`Practice questions (${questions.length})`, el("div", bank.categories.map((category) => el("section", [el("h3", category.title || category.id), list(category.questions || [], (question) => el("p", question.prompt, {className: "prompt"}))])))),
      submission
    );
  }
  function curriculum() { return fragment(hero("Curriculum", "The server owns order, prerequisites, and learner status."), list(lessons(), (item) => el("article", [el("div", [el("strong", `${item.id} - ${item.title}`), el("p", (item.objectives || []).join(" | "), {className: "muted"})]), el("span", model.state.lesson_progress?.[item.id]?.status || "locked", {className: "status"})], {className: "row"}))); }
  function ratingForm(attempt) {
    const form = el("form", [
      el("p", "Attempt recorded. The trainer must assess correctness separately from the scheduling rating."),
      el("label", ["Scheduling rating", el("select", ["again", "hard", "good", "easy"].map((x) => el("option", x, {value: x})), {name: "rating"})]),
      el("label", ["Was the response correct?", el("select", [el("option", "Correct", {value: "true"}), el("option", "Incorrect", {value: "false"})], {name: "correct"})]),
      el("button", "Save trainer assessment", {type: "submit"})
    ], {className: "rating-form"});
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        const data = new FormData(form);
        await post(`/api/review-attempts/${encodeURIComponent(attempt.attempt_id)}/rate`, {rating: data.get("rating"), correct: data.get("correct") === "true"});
        form.replaceWith(el("p", "Assessment saved. The next due date is server-controlled.", {className: "muted"}));
      } catch (error) { formMessage(form, error.message, true); }
    });
    return form;
  }
  function reviews() {
    return fragment(
      hero("Reviews", "Recall is attempted when due, then rated by the trainer."),
      list(model.due_reviews || [], (review) => {
        const form = el("form", [
          el("p", review.prompt || review.concept_name || review.concept_id || review.id),
          el("label", ["Your recall", el("textarea", "", {name: "response", required: "", placeholder: "Explain the idea, prediction, or diagnostic."})]),
          el("button", "Record attempt", {type: "submit"})
        ], {className: "review-form"});
        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          try {
            const result = await post("/api/review-attempts", {review_id: review.id, response: new FormData(form).get("response")});
            form.replaceWith(ratingForm(result));
          } catch (error) { formMessage(form, error.message, true); }
        });
        return el("article", [el("h3", review.concept_name || review.id), el("p", `Due ${review.due_on || "unscheduled"} | stage ${review.stage || 0}`), form], {className: "card"});
      }, "No reviews are due today.")
    );
  }
  function maintenanceAnswerForm(session) {
    const questions = (session.categories || []).flatMap((category) => category.questions || []);
    const form = el("form", [
      el("p", "Answer every question in this round. The submission sends exactly these question IDs with operational evidence."),
      ...questions.map((question) => el("label", [question.prompt, el("textarea", "", {name: `answer-${question.id}`, required: ""})])),
      el("label", ["Artifact path (optional)", el("input", "", {name: "path", placeholder: "relative/path"})]),
      el("label", ["Command results", el("textarea", "", {name: "command_results", required: ""})]),
      el("label", ["Explanation", el("textarea", "", {name: "explanation", required: ""})]),
      el("button", "Submit exact round answers", {type: "submit"})
    ]);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = new FormData(form);
      const answers = Object.fromEntries(questions.map((question) => [question.id, data.get(`answer-${question.id}`)]));
      try {
        await post("/api/submissions", {kind: "maintenance", lesson_id: session.lesson_id, practice_session_id: session.id, practice_question_ids: questions.map((question) => question.id), answers, path: data.get("path"), command_results: data.get("command_results"), explanation: data.get("explanation")});
        formMessage(form, "Round submitted for trainer evaluation.");
      } catch (error) { formMessage(form, error.message, true); }
    });
    return form;
  }
  async function maintenance() {
    let data;
    try { data = await get("/api/maintenance"); }
    catch (error) { return fragment(hero("Maintenance gym", "Fresh practice is retention work and never unlocks lessons."), el("div", error.message, {className: "notice error", role: "alert"})); }
    const create = el("form", [el("label", ["Completed lesson", el("select", (data.eligible_lessons || []).map((item) => el("option", item.title, {value: item.id})), {name: "lesson_id", required: ""})]), el("label", ["Questions per category", el("select", [1, 2, 4].map((x) => el("option", x, {value: x})), {name: "questions_per_category"})]), el("button", "Create maintenance round", {type: "submit"})]);
    create.addEventListener("submit", async (event) => { event.preventDefault(); const body = Object.fromEntries(new FormData(create)); body.questions_per_category = Number(body.questions_per_category); try { const session = await post("/api/maintenance", body); create.replaceWith(el("div", `Round ${session.id || "created"} is ready. Refresh to answer its exact questions.`, {className: "notice"})); } catch (error) { formMessage(create, error.message, true); } });
    const sessions = [...(data.active_sessions || []).map((session) => ({session, active: true})), ...(data.sessions || []).map((session) => ({session, active: false}))];
    return fragment(hero("Maintenance gym", "Fresh practice is retention work and never unlocks lessons."), card("Create a round", data.eligible_lessons?.length ? create : el("p", "No completed lesson is eligible yet.")), card(`Active and history (${sessions.length})`, list(sessions, ({session, active}) => el("article", [el("strong", session.id), el("p", `${session.lesson_id} | ${session.status}`), active && (session.categories || []).length ? maintenanceAnswerForm(session) : null], {className: "row"}))), card("Policy", el("p", "Maintenance does not count toward completion quotas or unlock lessons. Incorrect graded work can trigger rollback.")));
  }
  function submissions() {
    return fragment(
      hero("Submissions", "Immutable question snapshots and trainer linkage remain visible without exposing private answers."),
      list(model.submissions || [], (item) => el("article", [
        el("div", [
          el("strong", item.id),
          el("p", `${item.lesson_id} | ${item.kind} | ${item.status}`, {className: "muted"}),
          el("p", `${(item.practice_question_ids || []).length} question snapshots | ${item.submitted_at || "time unavailable"}`, {className: "muted"})
        ]),
        el("span", item.evaluation_id ? `Evaluation ${item.evaluation_id}` : "Awaiting evaluation", {className: "status"})
      ], {className: "row"}))
    );
  }
  function progress() { const activity = model.activity || {}; return fragment(hero("Progress and activity", "Recorded evidence, not a streak target."), el("div", [card("Active days", el("p", activity.active_days || 0, {className: "metric"})), card("Events", el("p", activity.total_events || 0, {className: "metric"})), card("Current streak", el("p", activity.current_streak || 0, {className: "metric"}))], {className: "grid"}), card("Lesson progress", list(lessons(), (item) => el("li", `${item.id} - ${model.state.lesson_progress?.[item.id]?.status || "locked"}`)))); }
  function calendar() {
    const days = model.activity?.days || [];
    return fragment(
      hero("Activity calendar", "A descriptive record of contact and evidence, never a productivity target."),
      card("Past year", el("div", days.map((day) => el("span", "", {
        className: `calendar-day level-${day.level || 0}`,
        title: `${day.date}: ${day.count} recorded event${day.count === 1 ? "" : "s"}`,
        "aria-label": `${day.date}: ${day.count} recorded event${day.count === 1 ? "" : "s"}`
      })), {className: "calendar-grid", role: "img", "aria-label": "Activity by day for the past year"})),
      el("p", "Empty and active days are equally compatible with deliberate learning. Retention evidence controls progression.", {className: "muted"})
    );
  }
  function evaluations() { return fragment(hero("Evaluations", "Public trainer feedback and next actions."), list(model.evaluations || [], (item) => el("article", [el("h3", item.id), el("p", `Outcome: ${item.outcome || "pending"}`), el("p", item.next_action || item.corrections || "No public feedback yet.")], {className: "card"}))); }
  function capstone() {
    const item = model.capstone || {};
    return fragment(
      hero(item.title || "Capstone", item.purpose || item.system_context || ""),
      card("System context", el("p", item.system_context || "No system context recorded.")),
      card("Principles", list(item.principles || [], (principle) => el("li", principle))),
      card("Subsystems", list(item.subsystems || [], (part) => el("li", [el("h3", part.name || part.title || part.id), el("p", part.evidence || part.description || "")]))),
      card("Acceptance criteria", list(item.acceptance_criteria || [], (criterion) => el("li", criterion))),
      card("Deferred decisions", list(item.deferred_decisions || [], (decision) => el("li", decision))),
      card("Handoff", el("p", item.handoff || "No handoff recorded."))
    );
  }
  const views = {dashboard, lesson, curriculum, reviews, maintenance, submissions, progress, calendar, evaluations, capstone};
  async function render() { try { model = await get("/api/bootstrap"); model.due_reviews ||= []; model.submissions ||= []; model.evaluations ||= []; renderNav(); const route = location.hash.slice(1) || "dashboard"; app.replaceChildren(await (views[route] || dashboard)()); } catch (error) { app.replaceChildren(el("div", error.message || "Unable to load dojo state.", {className: "notice error", role: "alert"})); } }
  window.addEventListener("hashchange", render); render();
})();
