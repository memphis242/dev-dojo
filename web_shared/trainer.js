"use strict";

if (location.pathname.split("/").filter(Boolean).length && location.pathname !== "/index.html") {
  document.body.classList.add("collection");
}

window.attachTrainer = function (intro, lesson, practice) {
  if (!document.body.classList.contains("collection")) return;
  function node(tag, text, className) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (className) item.className = className;
    return item;
  }

  const open = node("button", "Ask the trainer", "button secondary");
  open.type = "button";
  const dialog = node("dialog", "", "trainer-dialog");
  dialog.setAttribute("aria-labelledby", "trainer-title");
  const form = node("form");
  const title = node("h2", "Ask the trainer");
  title.id = "trainer-title";
  const label = node("label", "Question, code or attempt");
  const question = node("textarea");
  question.required = true;
  question.maxLength = 16000;
  question.rows = 7;
  label.append(question);
  const note = node("p", "Sends this message and lesson context to OpenAI using the server key. Leave out secrets. Feedback does not grade your work or run commands.", "muted");
  const context = JSON.stringify({
    id: lesson.id, title: lesson.title, objectives: lesson.objectives,
    teaching: lesson.teaching, exercises: lesson.exercises,
  }, null, 2).slice(0, 40000);
  const details = node("details");
  details.append(node("summary", "Lesson context sent with your message"), node("pre", context));
  const output = node("pre");
  output.hidden = true;
  output.setAttribute("role", "status");
  const actions = node("div", "", "actions");
  const close = node("button", "Close", "button secondary");
  close.type = "button";
  close.onclick = () => dialog.close();
  const draft = node("button", "Copy draft into message", "button secondary");
  draft.type = "button";
  draft.onclick = () => {
    const prompts = new Map((practice?.categories || []).flatMap(category =>
      category.questions.map(item => [item.id, item.prompt])));
    const lines = [question.value];
    for (const field of document.querySelectorAll("textarea[data-practice-question], input[data-practice-question]:checked, textarea[name=explanation], textarea[name=command_results]")) {
      if (!field.value.trim()) continue;
      const prompt = prompts.get(field.dataset.practiceQuestion) || field.name;
      lines.push(field.type === "checkbox" ? prompt : prompt + "\n" + field.value);
    }
    question.value = lines.filter(Boolean).join("\n\n");
    question.focus();
    if (lines.length === 1 || question.value.length > question.maxLength) {
      output.hidden = false;
      output.textContent = lines.length === 1 ? "No draft answers found on this page." : "Shorten your draft to 16,000 characters before sending.";
    }
  };
  const send = node("button", "Send to OpenAI", "button");
  send.type = "submit";
  actions.append(close, draft, send);
  form.append(title, note, details, label, actions, output);
  dialog.append(form);
  intro.append(open, dialog);
  open.onclick = () => dialog.showModal();
  form.onsubmit = async event => {
    event.preventDefault();
    if (send.disabled) return;
    send.disabled = true;
    output.hidden = false;
    output.textContent = "Waiting for feedback...";
    try {
      const response = await fetch("./api/trainer", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: question.value, context }),
      });
      const result = await response.json();
      output.textContent = response.ok ? result.feedback : result.error;
    } catch {
      output.textContent = "Could not reach the trainer. Check the connection and retry.";
    } finally {
      send.disabled = false;
    }
  };
};
