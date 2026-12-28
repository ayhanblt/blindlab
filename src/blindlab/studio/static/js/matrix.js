// Görev × kol × tekrar. Her kutu bir koşudur, seçilince özeti açılır.
import { h } from "./dom.js";

export const sameRun = (one, two) => one.task === two.task && one.arm === two.arm && one.repeat === two.repeat;

export function matrix({ tasks, arms, runs }, marks, selected, select) {
  const cell = (task, arm) => h("td", {}, h("div", { class: "marks" },
    runs.filter((run) => run.task === task && run.arm === arm).map((run) => box(run, marks, selected, select))));
  const used = Object.keys(marks).filter((name) => runs.some(({ state }) => state === name));
  return [
    h("h2", {}, "Koşular"),
    h("div", { class: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Görev"), arms.map((arm) => h("th", { scope: "col" }, arm)))),
      h("tbody", {}, tasks.map((task) => h("tr", {}, h("th", { scope: "row" }, task), arms.map((arm) => cell(task, arm))))))),
    h("ul", { class: "legend" }, used.map((name) => h("li", {}, badge(name, marks), marks[name].label))),
  ];
}

export function badge(name, marks) {
  const node = h("span", { class: `mark ${name}`, "aria-hidden": "true" });
  node.innerHTML = marks[name].icon; // motorun kendi çizimi (report/marks.py)
  return node;
}

function box(run, marks, selected, select) {
  const label = `${run.task} / ${run.arm} / ${run.repeat}. tekrar: ${marks[run.state].label}`;
  const button = h("button", { type: "button", class: `mark ${run.state}`, title: label, "aria-label": label,
    "aria-pressed": String(Boolean(selected && sameRun(run, selected))), onclick: () => select(run) });
  button.dataset.run = `${run.task}/${run.arm}/${run.repeat}`;
  button.innerHTML = marks[run.state].icon;
  return button;
}
