"use strict";

(() => {
  const shell = document.querySelector(".shell");
  const toggle = document.querySelector(".toggle-nav");
  const storageKey = "dev-dojo:nav-closed";
  const paths = {
    dashboard: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    lesson: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
    curriculum: "M7 3h13v18H7a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3Zm-3 15a3 3 0 0 1 3-3h13M9 8h6",
    reviews: "M4 10a8 8 0 1 1 1 7M4 4v6h6M12 8v5l3 2",
    maintenance: "M3 7v10m4-13v16M7 12h10m0-8v16m4-13v10",
    submissions: "M4 14v6h16v-6M12 15V3m-5 5 5-5 5 5",
    evaluations: "M9 5H5v16h14V5h-4M9 3h6v4H9zm-1 11 3 3 5-6",
    progress: "M3 3v18h18M8 16v-5m5 5V8m5 8V4",
    calendar: "M3 5h18v16H3zm0 5h18M8 3v4m8-4v4",
    capstone: "M5 21V3q4-2 8 0t7 0v11q-3 2-7 0t-8 0",
  };

  function addIcon(link, pathData) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const path = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    path.setAttribute("d", pathData);
    svg.append(path);
    link.prepend(svg);
  }

  for (const link of document.querySelectorAll(".nav a")) {
    const route = link.dataset.route;
    const path = route === "practice" ? paths.maintenance : paths[route];
    if (path) addIcon(link, path);
  }
  addIcon(document.querySelector(".all-dojos"), "M20 12H4m7-7-7 7 7 7");

  function setClosed(closed) {
    shell.classList.toggle("nav-closed", closed);
    toggle.setAttribute("aria-expanded", String(!closed));
    toggle.title = closed ? "Show navigation" : "Hide navigation";
    toggle.setAttribute("aria-label", toggle.title);
  }

  try {
    setClosed(localStorage.getItem(storageKey) === "true");
  } catch {
    setClosed(false);
  }
  toggle.hidden = false;
  toggle.addEventListener("click", () => {
    const closed = !shell.classList.contains("nav-closed");
    setClosed(closed);
    try {
      localStorage.setItem(storageKey, String(closed));
    } catch {
      // Navigation remains available when the browser disables storage.
    }
    if (!closed && matchMedia("(max-width: 760px)").matches) window.scrollTo(0, 0);
  });

  document.addEventListener("pointerdown", event => {
    const field = document.activeElement;
    if (field?.matches("input, textarea") && !field.contains(event.target)) field.blur();
  });
})();
