// Jev'in bir görevde soracağı evet/hayır maddeleri.
import { h, show } from "./dom.js";
import { freeId } from "./fields.js";

// Jev kapanınca maddeler görünmez. Yarım kalan boş madde formun kaydını engellemesin:
// yenisi atılır, dosyadaki madde eski sorusuna döner.
export function dropBlanks({ tasks, edits }) {
  for (const { id, checklist: saved } of tasks) {
    edits[id].checklist = edits[id].checklist
      .filter(({ origin, question }) => origin !== null || question.trim())
      .map((item) => (item.question.trim() ? item : { ...item, question: saved[item.origin].question }));
  }
}

export function checklist(task, items, changed) {
  const list = h("div");
  function update() { render(); changed(); }
  function render() {
    show(list, items.map((item, index) => {
      const question = h("input", { value: item.question, "aria-label": `${task}: ${index + 1}. madde`, placeholder: "Tutarların birimi yazıyor mu?",
        oninput: () => { item.question = question.value; changed(); } });
      return h("div", { class: "variable item" }, question,
        h("button", { type: "button", class: "quiet", onclick: () => { items.splice(index, 1); update(); } }, "Kaldır"));
    }));
  }
  function add() {
    items.push({ origin: null, id: freeId(items, "madde"), question: "" });
    update();
    list.lastElementChild.querySelector("input").focus();
  }
  render();
  return h("div", { class: "field" }, h("span", { class: "label" }, `${task}: sorulacak maddeler`), list,
    h("button", { type: "button", class: "quiet", onclick: add }, "Madde ekle"));
}
