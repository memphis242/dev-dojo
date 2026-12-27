"use strict";

const directory = document.querySelector("#directory-list");
const controls = document.querySelector(".order-controls");
const hint = document.querySelector("#order-hint");
const waveHint = hint.textContent;
const waves = Array.from(directory.children);
const links = waves.flatMap(wave => Array.from(wave.querySelectorAll("a"), link => link.cloneNode(true)));
const alphabetical = links.slice().sort((left, right) =>
  left.querySelector("strong").textContent.localeCompare(right.querySelector("strong").textContent, "en")
);

function displayOrder(order) {
  const byName = order === "alpha";
  directory.classList.toggle("alphabetical", byName);
  directory.replaceChildren(...(byName ? alphabetical : waves));
  hint.textContent = byName ? "Every dojo is open. Pick a subject to start training." : waveHint;
  for (const button of controls.children) {
    button.setAttribute("aria-pressed", String(button.dataset.order === order));
  }
}

for (const button of controls.children) {
  button.addEventListener("click", () => {
    const url = new URL(location.href);
    url.hash = button.dataset.order === "alpha" ? "alpha" : "";
    history.replaceState(null, "", url);
    displayOrder(button.dataset.order);
  });
}
displayOrder(location.hash === "#alpha" ? "alpha" : "waves");
controls.hidden = false;
