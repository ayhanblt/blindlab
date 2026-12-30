// Bir nesnenin alanına bağlı form parçaları. Değer değişince nesneyi günceller ve `changed` çağırır.
import { h } from "./dom.js";

let count = 0;

// Listeye eklenen yeni parçanın kullanılmayan adı, ör. kol-3.
export function freeId(items, prefix) {
  const used = new Set(items.map(({ id }) => id));
  let number = items.length + 1;
  while (used.has(`${prefix}-${number}`)) number += 1;
  return `${prefix}-${number}`;
}

function field(label, hint, input) {
  input.id = `field-${++count}`;
  if (hint) input.setAttribute("aria-describedby", `${input.id}-hint`);
  return h("div", { class: "field" },
    h("label", { htmlFor: input.id }, label), input,
    hint && h("p", { class: "hint", id: `${input.id}-hint` }, hint));
}

export function textField(label, data, name, changed, { hint, list, placeholder } = {}) {
  const input = h("input", { value: data[name], spellcheck: false, placeholder, list,
    oninput: () => { data[name] = input.value; changed(); } });
  return field(label, hint, input);
}

export function numberField(label, data, name, changed, { hint } = {}) {
  const input = h("input", { type: "number", min: 1, step: 1, value: data[name],
    oninput: () => { data[name] = input.value === "" ? null : Number(input.value); changed(); } });
  return field(label, hint, input);
}

export function areaField(label, data, name, changed, { hint, rows = 3 } = {}) {
  const input = h("textarea", { rows, value: data[name],
    oninput: () => { data[name] = input.value; changed(); } });
  return field(label, hint, input);
}

export function choiceField(label, data, name, changed, options, { hint } = {}) {
  // Dosyada yazan ama artık bulunmayan seçenek sessizce değişmesin.
  const known = options.includes(data[name]) ? options : [data[name], ...options];
  const input = h("select", { onchange: () => { data[name] = input.value; changed(); } },
    known.map((value) => h("option", { value, selected: value === data[name] }, value || "Seç")));
  return field(label, hint, input);
}

// Yan yana düğmelerden biri seçilir, seçim `pick` işlevine verilir.
export function pickButtons(label, choices, chosen, pick, text = String) {
  const buttons = choices.map((choice) => h("button", { type: "button", "aria-pressed": String(choice === chosen),
    onclick: () => {
      buttons.forEach((button, index) => button.setAttribute("aria-pressed", String(choices[index] === choice)));
      pick(choice);
    } }, text(choice)));
  return h("div", { class: "options", role: "group", "aria-label": label }, buttons);
}

export function checkField(label, data, name, changed, { hint } = {}) {
  const input = h("input", { type: "checkbox", checked: data[name],
    onchange: () => { data[name] = input.checked; changed(); } });
  return h("div", { class: "field check" }, h("label", {}, input, label), hint && h("p", { class: "hint" }, hint));
}
