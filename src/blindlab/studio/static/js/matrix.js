// Koşu matrisi: her görevde kol başına bir satır. Her etiket bir koşudur, seçilince özeti açılır.
import { h } from "./dom.js";

export const sameRun = (one, two) => one.task === two.task && one.arm === two.arm && one.repeat === two.repeat;
// Sağlayıcı hatasına (ör. kota) takılan koşu da baştan yapılacak.
export const undone = ({ state }) => ["waiting", "running", "provider"].includes(state);

export function matrix({ tasks, arms, runs }, marks, selected, select) {
  const row = (task, arm) => {
    const own = runs.filter((run) => run.task === task && run.arm === arm);
    const done = own.filter((run) => !undone(run)).length;
    return h("tr", {}, h("th", { scope: "row" }, arm),
      h("td", {}, h("div", { class: "marks" }, own.map((run) => chip(run, marks, selected, select)))),
      h("td", { class: "share-done" }, h("progress", { max: own.length, value: done, "aria-label": `${task} / ${arm}` }), `${done}/${own.length} bitti`));
  };
  return [
    h("div", { class: "board-head" }, h("h2", {}, "Koşu matrisi"), h("p", { class: "hint" }, "Özetini görmek için bir koşu seç.")),
    h("div", { class: "scroll" }, h("table", { class: "matrix" },
      h("thead", {}, h("tr", {}, ["Kol", "Koşular", "Biten"].map((name) => h("th", { scope: "col" }, h("span", { class: "hidden" }, name))))),
      tasks.map((task) => h("tbody", {},
        h("tr", { class: "task" }, h("th", { colSpan: 3, scope: "rowgroup" }, task)), arms.map((arm) => row(task, arm)))))),
  ];
}

export function badge(name, marks) {
  const node = h("span", { class: `mark ${name}`, "aria-hidden": "true" });
  node.innerHTML = marks[name].icon; // motorun kendi çizimi (report/marks.py)
  return node;
}

function chip(run, marks, selected, select) {
  const { label, icon } = marks[run.state];
  const button = h("button", { type: "button", class: `mark chip ${run.state}`, "aria-label": `${run.task} / ${run.arm} / ${run.repeat}. tekrar: ${label}`,
    "aria-pressed": String(Boolean(selected && sameRun(run, selected))), onclick: () => select(run) });
  button.dataset.run = `${run.task}/${run.arm}/${run.repeat}`;
  button.innerHTML = icon; // motorun kendi çizimi (report/marks.py)
  button.append(h("span", {}, `r${String(run.repeat).padStart(2, "0")}`), label);
  return button;
}
